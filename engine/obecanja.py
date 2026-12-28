"""Stranica „Obećanja pod lupom“: podaci iz config/obecanja.yaml, provereni pre prikaza.

Red bez izvora ili sa nepoznatim statusom se ne prikazuje (upisuje se upozorenje), da greška u jednom redu
ne obori izgradnju sajta i da na stranu ne izađe tvrdnja bez izvora."""
from __future__ import annotations

import logging
from pathlib import Path

import yaml

log = logging.getLogger("prestonica")

ROOT = Path(__file__).resolve().parent.parent
FOTO = "obecanja-novi-dvor.jpg"
OD, DO = 2023, 2031     # osa godina za projekte

# ključ: (naziv, klasa boje, popunjen krug, objašnjenje)
STATUSI = {
    "zakletva": ("Čeka zakletvu", "", False, "Obećanje važi od početka mandata, a mandat još nije počeo."),
    "vlada": ("Čeka novu Vladu", "", False, "Odlučuju Vlada, Skupština ili pravosuđe, pa se meri od izbora Vlade."),
    "tok": ("U toku", "plava", True, "Rok teče ili je prvi korak napravljen i može da se proveri."),
    "ispunjeno": ("Ispunjeno", "zelena", True, "Urađeno, uz dokaz i datum."),
    "kasni": ("Kasni", "oranz", True, "Rok je prošao, a posao nije završen."),
    "prekrseno": ("Prekršeno", "crvena", True, "Urađeno je suprotno od obećanog."),
}


def _link(v) -> bool:
    return str(v or "").startswith(("https://", "http://"))


def _x(god) -> float:
    return round(min(100.0, max(0.0, (float(god) - OD) / (DO - OD) * 100)), 2)


def pripremi(d: dict) -> dict | None:
    """Podaci spremni za šablon ili None ako nema nijednog ispravnog obećanja."""
    obecanja = []
    for o in d.get("obecanja") or []:
        if (all(o.get(k) for k in ("naslov", "citat", "izvor", "rok", "ko", "merilo")) and _link(o.get("link"))
                and o.get("status") in STATUSI and o.get("odlucuje") in ("sam", "drugi")):
            obecanja.append({**o, "tok": o.get("tok") or []})
        else:
            log.warning("obecanja.yaml: preskočen red bez izvora ili sa pogrešnim statusom: %s", o.get("naslov"))
    projekti = []
    for p in d.get("projekti") or []:
        try:
            a, b = _x(p["obecano_god"]), _x(p["danas_god"])
            izvori = [i for i in p["izvori"] if _link(i.get("link"))]
            if not izvori or len(p["rok"]) != 2 or len(p["cena"]) != 2:
                raise ValueError("nema izvora, roka ili cene")
            projekti.append({**p, "izvori": izvori, "a": a, "b": b, "sirina": round(max(0.0, b - a), 2)})
        except (KeyError, TypeError, ValueError) as e:
            log.warning("obecanja.yaml: preskočen projekat %s: %s", p.get("naziv"), e)
    if not obecanja:
        return None
    n = {k: sum(o["status"] == k for o in obecanja) for k in STATUSI}
    brojke = [(len(obecanja), "obećanja i očekivanja"), (n["tok"], "u toku"), (n["ispunjeno"], "ispunjeno"), (n["prekrseno"], "prekršeno")]
    if n["kasni"]:
        brojke.insert(2, (n["kasni"], "kasni"))
    return {"azurirano": d.get("azurirano", ""), "mandat": d.get("mandat") or {}, "obecanja": obecanja, "projekti": projekti,
            "statusi": STATUSI, "brojke": brojke, "godine": [(g, _x(g)) for g in range(OD, DO + 1, 2)]}


def ucitaj(putanja: Path | None = None) -> dict | None:
    try:
        return pripremi(yaml.safe_load((putanja or ROOT / "config" / "obecanja.yaml").read_text(encoding="utf-8")) or {})
    except Exception as e:      # stranica nikad ne sme da obori izgradnju
        log.warning("obecanja.yaml nije učitan: %s", e)
        return None
