"""Automatske oznake u objavama na mrežama (Daniel, 16.12.2026).

Ko se pominje u vesti dobija oznaku: heštag na X-u, @pominjanje u opisu na Instagramu, @kanal na YouTubeu.
Spisak i pravila: config/oznake.yaml. Upisuju se samo zvanični, provereni nalozi; bez naloga ide samo heštag.
Isti kod radi i kao alat za rutine (Instagram, ogledalo): tools/oznake_izvoz.py pravi JSON kopiju spiska,
a /mnt/project-files/redakcija-alati/oznake.py je čita.
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_KOLABORACIJA = 3   # Instagram prima najviše 3 poziva po objavi

_ZAMENE = str.maketrans({"đ": "dj", "Đ": "dj", "ž": "z", "Ž": "z", "č": "c", "Č": "c", "ć": "c", "Ć": "c",
                         "š": "s", "Š": "s"})


def normalizuj(tekst: str) -> str:
    """Mala slova, bez kvačica (đ -> dj), ćirilica nije podržana (portal piše latinicom)."""
    s = str(tekst or "").translate(_ZAMENE).lower()
    s = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def _obrazac(koren: str) -> str:
    reci = normalizuj(koren).replace("-", " ").split()
    # jedna kratka reč (sns, eu, mup) mora biti cela reč; u višečlanom korenu svaka reč prima nastavak
    delovi = [re.escape(r) + (r"\w{0,3}" if (len(r) >= 4 or len(reci) > 1) else "") for r in reci]
    return r"(?<!\w)" + r"[\s-]+".join(delovi) + r"(?!\w)"


# Lična imena (koreni) po kojima se prepoznaje imenjak: "Nikola Vučević" nije Miloš Vučević.
_IMENA = tuple("""aleks aleksandar aleksandr an andrej andrij bilj biljan bogdan bogoljub bojan boris bosk branisl brank
danijel danil danic dejan dobric drag dragan dragosl drask dusan djordj filip goran igor ilij ivan ivic jelen jovan
jug katarin laz lazar luk marij marin marinik mark mart mihail mil milan milen milenk milic milivoj milorad milos milosav milosl
miodrag mir miroslav mitar mladen nad nemanj nebojs nenad nevenk nikol novak ognjen pavl petar petr predrag rad
radomir ratk sand sanj sas sav sinis slav slavk slobodan snezan sof srdjan stefan strahinj tamar tanj teodor
tij uros vanj vasilij velimir vesn viktor vladan vladimir vlad vojislav vuk zdravk zeljk zoran zorn zvonk""".split())
_NASTAVAK = r"(?:a|e|i|o|u|om|em|in|ov|ev|j|ja|je|ji|ju)?"
_IME_RE = re.compile(r"(?:" + "|".join(sorted(set(_IMENA), key=len, reverse=True)) + r")" + _NASTAVAK)


def _imenjak(o: dict, t: str, m: re.Match) -> bool:
    """Prezime je nađeno, ali ispred njega stoji lično ime neke druge osobe."""
    if o.get("vrsta") or " " in m.group(0):
        return False
    ispred = re.search(r"(\w+) $", t[:m.start()])
    if not ispred or not _IME_RE.fullmatch(ispred.group(1)):
        return False
    svoje = normalizuj(o.get("ime")).split()[0]
    return ispred.group(1)[:max(3, len(svoje) - 1)] != svoje[:max(3, len(svoje) - 1)]


@lru_cache(maxsize=4)
def _spisak(putanja: str | None = None) -> list[dict]:
    p = Path(putanja) if putanja else ROOT / "config" / "oznake.yaml"
    if not p.exists():
        return []
    if p.suffix == ".json":
        import json
        data = json.loads(p.read_text(encoding="utf-8"))
    else:
        import yaml
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    out = []
    for o in data.get("oznake") or []:
        kljucne = [k for k in (o.get("kljucne") or []) if str(k).strip()]
        if not kljucne:
            continue
        o = dict(o)
        o["_re"] = re.compile("|".join(_obrazac(k) for k in kljucne))
        for polje in ("ne", "kolaboracija_kad"):
            o["_" + polje] = re.compile("|".join(_obrazac(k) for k in o[polje])) if o.get(polje) else None
        out.append(o)
    return out


def pronadji(tekst: str, putanja: str | None = None) -> list[dict]:
    """Oznake čije se ime pominje u tekstu, redom kojim se prvi put pojavljuju."""
    t = normalizuj(tekst)
    nadjeno = []
    for o in _spisak(putanja):
        cist = o["_ne"].sub(lambda x: "#" * len(x.group(0)), t) if o["_ne"] else t
        m = next((x for x in o["_re"].finditer(cist) if not _imenjak(o, cist, x)), None)
        if m:
            nadjeno.append((m.start(), o))
    nadjeno.sort(key=lambda x: x[0])
    return [o for _, o in nadjeno]


def hestag(o: dict) -> str | None:
    h = re.sub(r"[^\w]", "", str(o.get("hes") or ""))
    return "#" + h if h else None


def za_x(tekst: str, hes: int = 2, pominjanja: int = 0, putanja: str | None = None) -> str:
    """Red sa oznakama za X: do `hes` heštagova (Grok Bot: X kažnjava više od 1-2) i do `pominjanja` @naloga.
    Heštag se preskače ako ista reč već stoji u objavi kao heštag."""
    nadjeno = pronadji(tekst, putanja)
    delovi: list[str] = []
    if pominjanja:
        delovi += ["@" + o["x"] for o in nadjeno if o.get("x")][:pominjanja]
    vec = {w.lower() for w in re.findall(r"#\w+", tekst)}
    hs = []
    for o in nadjeno:
        h = hestag(o)
        if h and h.lower() not in vec and h not in hs:
            hs.append(h)
    delovi += hs[:hes]
    return " ".join(delovi)


def _uz_stranke(nadjeno: list[dict], putanja: str | None) -> list[dict]:
    """Posle svake osobe dodaje njenu stranku (polje stranka), i kad se stranka u tekstu ne pominje."""
    po_imenu = {o["ime"]: o for o in _spisak(putanja)}
    out: list[dict] = []
    for o in nadjeno:
        for x in (o, po_imenu.get(o.get("stranka") or "")):
            if x and all(x["ime"] != y["ime"] for y in out):
                out.append(x)
    return out


# Uz ovakve vesti alat upozorava: osumnjičeni, žrtve i maloletnici ne dobijaju poziv na kolaboraciju.
_OSETLJIVO = re.compile(r"(?<!\w)(uhaps|uhics|hapsen|pritvor|osumnjic|optuzen|optuznic|ubi[ojs]|ubistv|poginu|preminu|"
                        r"silovan|nasilj|krivicn\w* prijav|maloletn)")


def za_instagram(tekst: str, najvise: int = 5, putanja: str | None = None, glavni: list[str] | None = None,
                 bez: list[str] | None = None, dve_strane: bool = False) -> dict:
    """{"pominjanja": "@a @b", "hestagovi": ["#A", ...], "kolaboracije": ["a", "b"], "upozorenje": ""} za rils ili karusel.

    glavni: o kome je objava ili ko govori; oni i njihove stranke idu prvi, a poziv na kolaboraciju dobijaju samo oni.
    bez: kome se poziv ne šalje (osumnjičeni, žrtva); oznaka u opisu ostaje.
    dve_strane: pozivaju se samo ljudi, bez stranaka, da nijedna strana ne dobije više; ako strane nemaju
    svi nalog, ne poziva se niko."""
    def ist(o: dict, imena: list[str]) -> bool:
        return any(normalizuj(o["ime"]) == normalizuj(i) for i in imena)

    nadjeno = pronadji(tekst, putanja)
    glavni, bez = ([i.strip() for i in x or [] if i.strip()] for x in (glavni, bez))
    prvi = [o for g in glavni for o in _spisak(putanja) if ist(o, [g])]
    nepoznati = [g for g in glavni if not any(ist(o, [g]) for o in prvi)]
    svi = prvi + [o for o in nadjeno if not any(o["ime"] == p["ime"] for p in prvi)]

    pom: list[str] = []
    for o in _uz_stranke(svi, putanja):
        if o.get("instagram") and "@" + o["instagram"] not in pom:
            pom.append("@" + o["instagram"])
    hs = []
    for o in svi:
        h = hestag(o)
        if h and h not in hs:
            hs.append(h)

    t = normalizuj(tekst)
    kandidati = [o for o in (prvi if glavni else nadjeno)
                 if not ist(o, bez) and (not o["_kolaboracija_kad"] or o["_kolaboracija_kad"].search(t) or ist(o, glavni))]
    if dve_strane:
        lica = [o for o in kandidati if not o.get("vrsta")]
        red = lica if len(lica) > 1 and not nepoznati and all(o.get("instagram") for o in lica) else []
    else:
        red = _uz_stranke([o for o in kandidati if not o.get("vrsta")], putanja)
        red += [o for o in kandidati if o.get("vrsta")]
    kol = list(dict.fromkeys(o["instagram"] for o in red if o.get("instagram")))[:MAX_KOLABORACIJA]

    upoz = []
    if nepoznati:
        upoz.append("nema u spisku: " + ", ".join(nepoznati) + " (ne pogađaj nalog, predloži ga u izveštaju)")
    if kol and _OSETLJIVO.search(t):
        upoz.append("osetljiva vest: osumnjičenom, žrtvi i maloletniku se ne šalje poziv; pokreni ponovo sa --bez \"Ime Prezime\"")
    return {"pominjanja": " ".join(pom[:najvise]), "hestagovi": hs[:4], "kolaboracije": kol, "upozorenje": "; ".join(upoz)}


def za_youtube(tekst: str, najvise: int = 3, putanja: str | None = None) -> dict:
    nadjeno = pronadji(tekst, putanja)
    pom = []
    for o in nadjeno:
        if o.get("youtube") and "@" + o["youtube"] not in pom:
            pom.append("@" + o["youtube"])
    hs = []
    for o in nadjeno:
        h = hestag(o)
        if h and h not in hs:
            hs.append(h)
    return {"pominjanja": " ".join(pom[:najvise]), "hestagovi": hs[:3]}


def main(argv: list[str] | None = None) -> None:
    """Alat za rutine: python3 oznake.py ig|yt|x "naslov i tekst vesti" [--spisak oznake.json]
    ig -> red "Označeni: @a @b" (prazno ako nema proverenih naloga), predlog heštagova i "kolaboracije":
          korisnička imena za polje collaborators u reel_post / reel_schedule (Daniel, 21.12.2026)
    yt -> isto za YouTube (@kanali), x -> red oznaka kao u objavama na X-u."""
    import argparse
    import json
    ap = argparse.ArgumentParser()
    ap.add_argument("mreza", choices=["ig", "yt", "x"])
    ap.add_argument("tekst")
    ap.add_argument("--spisak", default=None)
    ap.add_argument("--glavni", default="", help='ig: o kome je objava ili ko govori, "Ime Prezime; Ime Prezime"')
    ap.add_argument("--bez", default="", help='ig: kome se ne šalje poziv, "Ime Prezime; Ime Prezime"')
    ap.add_argument("--dve-strane", action="store_true", help="ig: sučeljene strane, poziv svima ili nikome")
    a = ap.parse_args(argv)
    put = a.spisak
    if put is None:
        lokalni = Path(__file__).with_name("oznake.json")
        put = str(lokalni) if lokalni.exists() else None
    if a.mreza == "x":
        print(za_x(a.tekst, putanja=put))
        return
    if a.mreza == "ig":
        r = za_instagram(a.tekst, putanja=put, glavni=a.glavni.split(";"), bez=a.bez.split(";"), dve_strane=a.dve_strane)
    else:
        r = za_youtube(a.tekst, putanja=put)
    r["red"] = ("Označeni: " + r["pominjanja"]) if r["pominjanja"] else ""
    print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
