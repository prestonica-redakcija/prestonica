"""Kvota po rubrici: koliko vesti iz jedne rubrike sme da izađe u kliznom prozoru (Daniel, 25.12.2026).

Povod: rubrika Svet je bila 18% tekstova, a donosila 4% poseta sa Google-a. Podešavanje: portal.yaml, kvota_rubrika.
Vest preko kvote se ne označava kao viđena, pa čeka sledeće osvežavanje: kad se mesto otvori, ide najjača koja čeka.
"""
from __future__ import annotations

from .config import Config
from .util import age_hours


def _pravilo(cfg: Config, rubrika: str) -> dict:
    return (cfg.portal.get("kvota_rubrika") or {}).get(rubrika) or {}


def slobodno(cfg: Config, articles: list[dict], rubrika: str) -> int | None:
    """Koliko mesta je ostalo u prozoru; None = rubrika nema kvotu."""
    p = _pravilo(cfg, rubrika)
    if not p:
        return None
    sati = float(p.get("sati", 6))
    n = sum(1 for a in articles if a.get("section") == rubrika and a.get("kind") == "vest" and not a.get("hidden") and age_hours(a["published"]) < sati)
    return max(0, int(p["najvise"]) - n)


def rubrika_klastera(c: dict) -> str:
    """Rubrika pre pisanja: procena iz ranga, a /svet/ u putanji linka važi i za /ekonomija/svet/ i /svet/politika/."""
    linkovi = [it.get("link", "") for it in c["items"]]
    if linkovi and 2 * sum("/svet/" in u for u in linkovi) >= len(linkovi):
        return "svet"
    return c.get("section_hint", "")


def prosejaj(cfg: Config, articles: list[dict], kandidati: list[tuple[float, dict]]) -> list[tuple[float, dict]]:
    """Iz poređanih kandidata izbacuje one preko kvote. Veoma jaka priča (uvek_od_skora) prolazi uvek."""
    ostalo: dict[str, int | None] = {}
    out = []
    for score, c in kandidati:
        r = rubrika_klastera(c)
        if r not in ostalo:
            ostalo[r] = slobodno(cfg, articles, r)
        if ostalo[r] is not None and score < float(_pravilo(cfg, r).get("uvek_od_skora", 999)):
            if ostalo[r] <= 0:
                continue
            ostalo[r] -= 1
        out.append((score, c))
    return out


def preko(cfg: Config, articles: list[dict], a: dict, score: float) -> bool:
    """Posle pisanja: pisac je vest svrstao u rubriku čija je kvota puna (izvor je nije tako označio)."""
    p = _pravilo(cfg, a.get("section", ""))
    if not p or score >= float(p.get("uvek_od_skora", 999)) or int(a.get("importance", 5)) >= int(p.get("uvek_od_vaznosti", 99)):
        return False
    return slobodno(cfg, articles, a["section"]) == 0
