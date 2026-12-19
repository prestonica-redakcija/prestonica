"""Glava se nikad ne seče, ni na sajtu (Daniel, 19.12.2026): gde su lica na fotografiji vesti.

izmeri(img, root, kes) -> [fx, fy] (0..1, sredina glavnih lica, malo iznad zbog glave) ili None kad lica nema.
Šabloni od toga prave object-position, pa slika u svakom formatu (široka naslovna, kvadratna sličica, uspravna
kartica na telefonu) ostaje sa celim licem u kadru. Lica traži isti YuNet kao TV i rilsovi (engine/lica.py).
Rezultat se pamti po adresi slike (state foto_cache), pa se svaka slika meri jednom.
"""
from __future__ import annotations

import io
import logging
import time
from pathlib import Path

import requests

from .lica import lica

log = logging.getLogger("prestonica")
UA = {"User-Agent": "PrestonicaBot/1.0 (+https://prestonica.rs/o-nama.html)"}


def _otvori(img: dict, root: Path):
    from PIL import Image
    src = img.get("src", "")
    if img.get("local"):
        p = Path(root) / "uploads" / "foto" / src.split("/", 1)[-1]
        return Image.open(p) if p.exists() else None
    url = src
    # Commons original zna da bude više MB: dovoljna je umanjena verzija
    if "upload.wikimedia.org/wikipedia/commons/" in url and "/thumb/" not in url:
        parts = url.split("?")[0].split("/commons/", 1)[1].split("/")
        if len(parts) == 3 and not parts[2].lower().endswith((".svg", ".tif", ".tiff", ".gif")):
            url = f"https://upload.wikimedia.org/wikipedia/commons/thumb/{parts[0]}/{parts[1]}/{parts[2]}/800px-{parts[2]}"
    r = requests.get(url, headers=UA, timeout=12)
    if r.status_code != 200 or len(r.content) < 2000:
        r = requests.get(src, headers=UA, timeout=12)
    r.raise_for_status()
    return Image.open(io.BytesIO(r.content))


def izmeri(img: dict, root: Path, kes: dict | None = None) -> list[float] | None:
    src = (img or {}).get("src", "")
    if not src or _ilustracija_arhive(img):
        return None
    k = "fokus:" + src
    if kes is not None and k in kes:
        return kes[k].get("f")
    f = None
    try:
        im = _otvori(img, root)
        if im is not None:
            im = im.convert("RGB")
            W, H = im.size
            lc = lica(im)
            if lc:
                najv = lc[0][2] * lc[0][3]
                gl = [r for r in lc if r[2] * r[3] >= 0.35 * najv]
                x0 = min(r[0] for r in gl); x1 = max(r[0] + r[2] for r in gl)
                y0 = min(r[1] for r in gl); y1 = max(r[1] + r[3] for r in gl)
                vrh = max(0.0, y0 - 0.35 * (y1 - y0))          # teme glave sa malo vazduha
                f = [round(min(1, max(0, (x0 + x1) / 2 / W)), 3), round(min(1, max(0, (vrh + y1) / 2 / H)), 3)]
    except Exception as e:
        log.info("Fokus slike nije izmeren (%s): %s", src[:80], e)
        return None
    if kes is not None:
        kes[k] = {"t": time.time(), "f": f}
    return f


def _ilustracija_arhive(img: dict) -> bool:
    """Ilustracija iz arhive (zgrade, zastave, grad): bez ljudi, a detektor u šarama zastava nađe "lica"
    i pomeri kadar u ugao. Takva slika ostaje centrirana kao pre."""
    return bool((img or {}).get("local") and (img or {}).get("ilustracija", True))


def stil(a: dict) -> str:
    """Inline stil za <img>: object-position na lica (CSS object-position u procentima uvek drži tu tačku u kadru)."""
    img = (a.get("image") or {}) if isinstance(a, dict) else {}
    f = None if _ilustracija_arhive(img) else img.get("fokus")
    if not (isinstance(f, (list, tuple)) and len(f) == 2):
        return ""
    return f' style="object-position:{f[0] * 100:.0f}% {f[1] * 100:.0f}%"'
