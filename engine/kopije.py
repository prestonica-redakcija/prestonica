"""Izvori i duple vesti (Daniel, 21.12.2026, predlozi P7 i P5).

P7: vest ima najviše limiti.max_izvora_po_vesti izvora, a glavnu vest koju urednik zakači motor više ne prepisuje.
P5: motor sam spaja duple vesti, a link na sakrivenu kopiju vodi na pravu vest.

Polja u članku:
  zakljucano   true: naslov, uvod i tekst drži urednik, motor ih ne prepisuje (ostaje i kad oznaka istekne)
  spojeno_u    id prave vesti na koju vodi link sakrivene kopije; urednik može da ga upiše i sam
  spojeno_t    kad je motor spojio vest (nema ga kad je kopiju sakrio urednik)
Vest sa poljem spojeno_u koju urednik ponovo prikaže (hidden: false) motor više ne spaja.
"""
from __future__ import annotations

import json
import logging
import math
import re
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import timedelta
from pathlib import Path

from .config import ROOT
from .util import age_hours, now_utc, parse_iso, stems

log = logging.getLogger("prestonica")
VISAK = ROOT / "data" / "izvori_visak"      # skinuti izvori se čuvaju, ništa se ne briše bez arhive
MAX_IZVORA = 60


# ---------------------------------------------------------------- P7: izvori i glavna vest

def max_izvora(cfg) -> int:
    return int(cfg.limiti.get("max_izvora_po_vesti", MAX_IZVORA))


def dodaj_izvore(a: dict, novi: list[dict], najvise: int) -> int:
    """Dodaje izvore kojih nema, do granice. Vraća koliko ih je dodato."""
    ima = {s.get("url") for s in a["sources"]}
    n = 0
    for s in novi:
        if len(a["sources"]) >= najvise:
            break
        if s.get("url") in ima:
            continue
        ima.add(s.get("url"))
        a["sources"].append(s)
        a.setdefault("source_titles", []).append(s.get("title", ""))
        n += 1
    return n


def upisi_koriscene(a: dict, korisceni: list[dict], najvise: int) -> None:
    """Izvori iz kojih je tekst upravo dopunjen moraju da budu navedeni i kad je vest na granici:
    tada zamenjuju poslednje dodate, a prvi izvori ostaju."""
    ima = {s.get("url") for s in a["sources"]}
    fale = [s for s in korisceni if s.get("url") not in ima]
    if not fale:
        return
    a["sources"] = a["sources"][:max(0, najvise - len(fale))] + fale
    a["source_titles"] = [s.get("title", "") for s in a["sources"]]


def skrati_izvore(a: dict, najvise: int, visak: Path | None = None) -> int:
    """Vest preko granice zadržava prve izvore (iz njih je napisana); ostali idu u data/izvori_visak/."""
    svi = a.get("sources") or []
    if len(svi) <= najvise:
        return 0
    url, jedinstveni = set(), []
    for s in svi:
        if s.get("url") not in url:
            url.add(s.get("url"))
            jedinstveni.append(s)
    ostaju, skinuti = jedinstveni[:najvise], jedinstveni[najvise:]
    if skinuti:
        d = visak or VISAK
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"{a['id']}.json"
        stari = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
        vec = {s.get("url") for s in stari}
        f.write_text(json.dumps(stari + [s for s in skinuti if s.get("url") not in vec], ensure_ascii=False, indent=1), encoding="utf-8")
    a["sources"] = ostaju
    a["source_titles"] = [s.get("title", "") for s in ostaju]
    return len(svi) - len(ostaju)


def zakljucaj_glavne(state: dict, articles: list[dict], cuvaj) -> int:
    pins, n = state.get("pins") or {}, 0
    for a in articles:
        if a["id"] in pins and "zakljucano" not in a:      # urednik može da upiše false i tako vrati dopune
            a["zakljucano"] = True
            cuvaj(a)
            n += 1
    return n


# ---------------------------------------------------------------- P5: prepoznavanje kopija

_REZ = re.compile(r"(?<!\d)(\d{1,3}):(\d{1,3})(?!\d)")


def rezultati(naslov: str) -> set:
    """Rezultati iz naslova (117:113 i 113:117 su isti)."""
    return {tuple(sorted((int(x), int(y)))) for x, y in _REZ.findall(naslov or "")}


class Slicnost:
    """Poklapanje dve vesti po naslovu, naslovu sa uvodom i telu; ređe reči nose više."""

    def __init__(self, articles: list[dict]):
        vesti = [a for a in articles if a.get("kind") == "vest"]
        self._k: dict[tuple, set] = {}
        df: Counter = Counter()
        for a in vesti:
            df.update(self._st(a, "l"))
        n = len(vesti)
        self._w0 = math.log(n + 1)
        self._w = {s: math.log((n + 1) / (c + 1)) for s, c in df.items()}

    def _st(self, a: dict, deo: str) -> set:
        k = (a["id"], deo)
        if k not in self._k:
            t = a["headline"] if deo == "h" else a["headline"] + " " + a.get("lead", "") if deo == "l" else " ".join(map(str, a.get("body") or []))
            self._k[k] = stems(t)
        return self._k[k]

    def _j(self, a: dict, b: dict, deo: str) -> float:
        x, y = self._st(a, deo), self._st(b, deo)
        w = lambda s: sum(self._w.get(r, self._w0) for r in s)  # noqa: E731
        u = w(x | y)
        return w(x & y) / u if u else 0.0

    def ocena(self, a: dict, b: dict) -> tuple[float, float, float]:
        """(ukupno, naslov, naslov sa uvodom)"""
        if len(self._st(a, "h") & self._st(b, "h")) < 2:
            return 0.0, 0.0, 0.0
        h, l = self._j(a, b, "h"), self._j(a, b, "l")
        if h < 0.15 and l < 0.15:
            return 0.0, h, l
        return (h + l + self._j(a, b, "b")) / 3, h, l


def _razmak(a: dict, b: dict) -> float:
    return abs((parse_iso(a["published"]) - parse_iso(b["published"])).total_seconds()) / 3600


def ista_vest(sl: Slicnost, a: dict, b: dict, prag: float = 0.42) -> float:
    """Ocena poklapanja ako je ovo ista vest, inače 0. Pragovi su izmereni na 4.277 vesti iz decembra 2026:
    kad nismo sigurni, vesti ostaju razdvojene, jer se izgubljena vest teže primeti od kopije."""
    ra, rb = rezultati(a["headline"]), rezultati(b["headline"])
    if ra and rb and not ra & rb:
        return 0.0                                  # dva različita rezultata su dva događaja
    if bool(ra) != bool(rb) and "sport" in (a.get("section"), b.get("section")):
        return 0.0                                  # najava i izveštaj sa iste utakmice
    s, h, l = sl.ocena(a, b)
    dt = _razmak(a, b)
    if ra & rb and (dt <= 12 and h >= 0.40 and l >= 0.25 or dt <= 6 and h >= 0.25 and l >= 0.20):
        return max(s, prag)                         # isti rezultat u oba naslova: ista utakmica
    return s if s >= (prag if dt <= 12 else prag + 0.08) else 0.0


def _spojiva(a: dict) -> bool:
    return a.get("kind") == "vest" and not a.get("hidden") and not a.get("spojeno_u") \
        and not a.get("explainer_of") and not a.get("media_of") and not a.get("prati")


def _prednost(a: dict, pins: dict) -> tuple:
    """Koja vest ostaje: zakačena, pa ona koju drži urednik, pa sa više izvora, pa starija (njen link je već podeljen)."""
    return (a["id"] in pins, bool(a.get("zakljucano")), len(a.get("sources") or []), -parse_iso(a["published"]).timestamp())


def spoji(articles: list[dict], state: dict, cfg, cuvaj) -> int:
    """Spaja duple vesti iz poslednja 24 sata: prava vest preuzima izvore i snimke, kopija se sakriva."""
    sp = cfg.portal.get("spajanje") or {}
    if not sp.get("ukljuceno", True):
        return 0
    prag, sati = float(sp.get("prag", 0.42)), float(sp.get("sati", 24))
    pins = state.get("pins") or {}
    red = [a for a in articles if _spojiva(a) and age_hours(a["published"]) <= sati]
    if len(red) < 2:
        return 0
    sl = Slicnost(articles)
    red.sort(key=lambda a: _prednost(a, pins), reverse=True)
    ostaju: list[dict] = []
    t, n = now_utc().isoformat(), 0
    for a in red:
        prava, ocena = None, 0.0
        if a["id"] not in pins and not a.get("zakljucano"):
            for b in ostaju:
                s = ista_vest(sl, a, b, prag)
                if s > ocena:
                    prava, ocena = b, s
        if prava is None:
            ostaju.append(a)
            continue
        dodaj_izvore(prava, a.get("sources") or [], max_izvora(cfg))
        for polje in ("video_id", "mediji"):
            if a.get(polje) and not prava.get(polje):
                prava[polje] = a[polje]
        prava["updated"] = t
        a.update({"hidden": True, "spojeno_u": prava["id"], "spojeno_t": t})
        _prenesi(state, a["id"], prava["id"])
        cuvaj(prava)
        cuvaj(a)
        n += 1
        log.info("Spojeno (%.2f): %s -> %s", ocena, a["slug"], prava["slug"])
    return n


def _prenesi(state: dict, kopija: str, prava: str) -> None:
    """Objave sa X-a pokazuju na pravu vest, a priča koja je već objavljena na X-u ne ide ponovo."""
    for p in (state.get("x") or {}).get("posts") or []:
        if p.get("vest") == kopija:
            p["vest"] = prava
    ob = (state.get("x_objave") or {}).get("objavljeno")
    if ob and kopija in ob and prava not in ob:
        ob.append(prava)


def odrediste(a: dict, by_id: dict) -> dict | None:
    """Vidljiva vest na koju vodi link sakrivene kopije (i kad je i prva prava vest kasnije spojena)."""
    vidjeno = set()
    while a is not None and a.get("hidden"):
        if a["id"] in vidjeno:
            return None
        vidjeno.add(a["id"])
        a = by_id.get(a.get("spojeno_u") or "")
    return a


def povezi_sakrivene(articles: list[dict], cuvaj, najvise: int = 1500) -> int:
    """Kopijama koje je sakrio urednik nalazi pravu vest. Ako je nema ni 36 sati posle objave, više se ne traži
    (spojeno_trazeno). Ako je prava vest u međuvremenu i sama sakrivena, traži se nova."""
    by_id = {a["id"]: a for a in articles}
    red = [a for a in articles if a.get("hidden") and a.get("kind") == "vest" and not a.get("spojeno_trazeno")
           and odrediste(a, by_id) is None][:najvise]
    if not red:
        return 0
    sl = Slicnost(articles)
    vidljive = sorted((a for a in articles if a.get("kind") == "vest" and not a.get("hidden") and not a.get("explainer_of")),
                      key=lambda a: parse_iso(a["published"]))
    vremena = [parse_iso(b["published"]) for b in vidljive]
    prozor = timedelta(hours=36)
    n = 0
    for a in red:
        naj, ocena = None, 0.0
        t = parse_iso(a["published"])
        for b in vidljive[bisect_left(vremena, t - prozor):bisect_right(vremena, t + prozor)]:
            s, h, _ = sl.ocena(a, b)
            if s > ocena and (s >= 0.27 or h >= 0.5):
                naj, ocena = b, s
        if naj is not None:
            a["spojeno_u"] = naj["id"]
            n += 1
        elif age_hours(a["published"]) > 36:
            a["spojeno_trazeno"] = True            # ni sledeći put je neće biti
        else:
            continue
        cuvaj(a)
    return n
