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
        out.append(o)
    return out


def pronadji(tekst: str, putanja: str | None = None) -> list[dict]:
    """Oznake čije se ime pominje u tekstu, redom kojim se prvi put pojavljuju."""
    t = normalizuj(tekst)
    nadjeno = []
    for o in _spisak(putanja):
        m = o["_re"].search(t)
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


def za_instagram(tekst: str, najvise: int = 5, putanja: str | None = None) -> dict:
    """{"pominjanja": "@a @b", "hestagovi": ["#A", ...]} za opis rilsa ili karusela."""
    nadjeno = pronadji(tekst, putanja)
    pom = []
    for o in nadjeno:
        if o.get("instagram") and "@" + o["instagram"] not in pom:
            pom.append("@" + o["instagram"])
    hs = []
    for o in nadjeno:
        h = hestag(o)
        if h and h not in hs:
            hs.append(h)
    return {"pominjanja": " ".join(pom[:najvise]), "hestagovi": hs[:4]}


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
    ig -> red "Označeni: @a @b" (prazno ako nema proverenih naloga) i predlog heštagova
    yt -> isto za YouTube (@kanali), x -> red oznaka kao u objavama na X-u."""
    import argparse
    import json
    ap = argparse.ArgumentParser()
    ap.add_argument("mreza", choices=["ig", "yt", "x"])
    ap.add_argument("tekst")
    ap.add_argument("--spisak", default=None)
    a = ap.parse_args(argv)
    put = a.spisak
    if put is None:
        lokalni = Path(__file__).with_name("oznake.json")
        put = str(lokalni) if lokalni.exists() else None
    if a.mreza == "x":
        print(za_x(a.tekst, putanja=put))
        return
    r = za_instagram(a.tekst, putanja=put) if a.mreza == "ig" else za_youtube(a.tekst, putanja=put)
    r["red"] = ("Označeni: " + r["pominjanja"]) if r["pominjanja"] else ""
    print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
