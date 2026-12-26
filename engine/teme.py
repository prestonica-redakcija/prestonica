"""Stalne strane po temama (Daniel, 26.12.2026): jedan trajan link po temi umesto desetina kratkotrajnih vesti.

Teme su u portal.yaml, stalne_teme. Tekst ulazi u temu ako naslov odgovara izrazu; strana se puni sama, bez poziva modela.
"""
from __future__ import annotations

import re

from . import tisina
from .util import latin, parse_iso


def ucitaj(cfg) -> list[dict]:
    out = []
    for kljuc, t in (cfg.portal.get("stalne_teme") or {}).items():
        out.append({**t, "kljuc": kljuc, "url": f"tema-{kljuc}.html", "_re": re.compile(t["izraz"]), "_bez": set(t.get("bez_rubrika") or [])})
    return out


def pripada(tema: dict, a: dict) -> bool:
    return a.get("section") not in tema["_bez"] and bool(tema["_re"].search(latin(a.get("headline", ""))))


def sklonjeno_u_tisini(a: dict) -> bool:
    """U izbornoj tišini strana ne izvlači ni ranije stranačke izjave: bez rubrike Politika i svega što tišina zabranjuje.
    I uvod se gleda kao naslov (npr. poslanica jedne liste). Vraća se samo kad tišina prođe."""
    return tisina.aktivna() and (a.get("section") == "politika" or tisina.zabranjeno(a)
                                 or tisina.zabranjeno({"headline": f"{a.get('headline', '')}. {a.get('lead', '')}", "section": a.get("section")}))


def hronologija(items: list[dict], tz, na_dan: int = 3, dana: int = 30) -> list[tuple]:
    """Najvažnije vesti po danima, najnoviji dan prvi; u danu redom kako su izlazile, od poslednje ka prvoj."""
    dani: dict = {}
    for a in items:
        dani.setdefault(parse_iso(a["published"]).astimezone(tz).date(), []).append(a)
    out = []
    for d in sorted(dani, reverse=True)[:dana]:
        najbolje = sorted(dani[d], key=lambda a: (-(a.get("importance") or 5), -(a.get("score_at_pub") or 0)))[:na_dan]
        out.append((d, sorted(najbolje, key=lambda a: a["published"], reverse=True)))
    return out
