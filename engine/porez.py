"""Kalkulator „Gde ide tvoj porez“ (porez.html): brojke iz config/porez.yaml, račun u static/porez.js."""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import yaml

STRANA = "porez.html"


def ucitaj(root: Path) -> dict:
    """Podaci za stranicu; greška ako stavke ne daju ukupan iznos, da pogrešna suma nikad ne izađe."""
    p = yaml.safe_load((root / "config" / "porez.yaml").read_text(encoding="utf-8"))
    p["pravila"] = {str(g): v for g, v in p["pravila"].items()}
    p["stavke"].sort(key=lambda s: -s["mil"])
    zbir = sum(s["mil"] for s in p["stavke"])
    if abs(zbir - p["budzet"]["ukupno_mil"]) > len(p["stavke"]):     # dozvoljeno je samo zaokruživanje
        raise ValueError(f"porez.yaml: zbir stavki {zbir} nije {p['budzet']['ukupno_mil']}")
    return p


def napravi(render, out: Path, root: Path) -> bool:
    p = ucitaj(root)
    put = {}
    for ext in ("css", "js"):
        t = (root / "static" / f"porez.{ext}").read_bytes()
        put[ext] = f"static/porez.{hashlib.md5(t).hexdigest()[:10]}.{ext}"
        (out / "static").mkdir(parents=True, exist_ok=True)
        (out / put[ext]).write_bytes(t)
    (out / "og").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / "static" / "brand" / "porez-og.jpg", out / "og" / "porez.jpg")
    podaci = {k: p[k] for k in ("pravila", "zarade", "pdv_deo_10", "stavke")}
    render("porez.html", STRANA, active="porez", title="Gde ide tvoj porez", b=p["budzet"], podaci=podaci,
           porez_css=put["css"], porez_js=put["js"])
    return True
