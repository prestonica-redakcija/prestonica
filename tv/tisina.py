"""Izborna tišina na Prestonica TV (Daniel, 23.12.2026): isti period kao portal, iz /config/portal.yaml (izborna_tisina).

Dok traje: nema prenosa stranačkih kanala, kanala sa terena ni konferencija poslanika, nema snimaka ranijih sednica,
ne pušta se dnevnik napravljen pre tišine i videoteka ne objavljuje snimke. Na programu ostaju vesti sa portala
(koje su već prečišćene, engine/tisina.py), dnevnik iz njih i zvanične sednice Skupštine ako ih ima.
Ako fajl sa periodom ne može da se pročita, tišina se smatra neaktivnom i to se upisuje u dnevnik rada.
"""
from __future__ import annotations

import logging
import os
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

log = logging.getLogger("tv")
TZ = ZoneInfo("Europe/Belgrade")
FAJL = Path(os.environ.get("PORTAL_YAML", "/config/portal.yaml"))
# kanali koji smeju na program u tišini (kratko ime iz KANALI u rezija.py): institucije, ne stranke ni političari
DOZVOLJENI = {"Narodna skupština", "Grad Beograd", "Evropski parlament"}
PRAVILO = """- IZBORNA TIŠINA JE NA SNAZI: ne koristi vesti o kandidatima, strankama, izbornoj kampanji, anketama i procenama rezultata, ni izjave
  političara. O izborima samo zvanični podaci RIK-a o proceduri i izlaznosti. Ako zbog toga ostane manje priča, neka ih bude manje.
"""
_kes: dict = {"t": 0.0, "p": None}


def period() -> tuple[datetime, datetime] | None:
    if time.time() - _kes["t"] < 300:
        return _kes["p"]
    _kes["t"] = time.time()
    try:
        import yaml
        d = (yaml.safe_load(FAJL.read_text(encoding="utf-8")) or {}).get("izborna_tisina") or {}
        od, do = (datetime.fromisoformat(str(d[k])).replace(tzinfo=TZ) for k in ("od", "do"))
        _kes["p"] = (od, do)
    except Exception as e:
        log.warning("Izborna tišina: period nije pročitan (%s)", e)
    return _kes["p"]


def aktivna(t: datetime | None = None) -> bool:
    p = period()
    return bool(p and p[0] <= (t or datetime.now(TZ)) < p[1])


def pre_tisine(t: datetime | None) -> bool:
    """Sadržaj napravljen pre početka tišine, dok ona traje."""
    p = period()
    return bool(t and aktivna() and t < p[0])
