"""Zakon 4 (Daniel, 19.12.2026): nijedna slika lošeg kvaliteta, nigde. Ni na portalu ni na mrežama.

"nijednu sliku, a da nije dobar kvalitet ... da se vidi jasno, a ne da bude blurry ili amaterski ... za dalje nijedan."

proceni(img, root, kes) -> {"ok", "w", "h", "ostrina", "razlog"}
  - rezolucija: duža stranica bar MIN_STRANA piksela u verziji koju sajt prikazuje (Commons sličica od 500 px
    se prvo pokušava zameniti verzijom od 1280 px, pa tek onda proverava)
  - oštrina: Laplasova varijansa po 16 polja slike umanjene na 800 px širine; meri se TREĆE najoštrije polje,
    pa fotografija sa namerno mekom pozadinom (dim, vatra, portret sa zamućenom pozadinom) prolazi, a mutna,
    razvučena ili ponovo uvećana mala slika pada. Merenje na slikama sa portala 19.12.: dobre 36 do 4700,
    ista slika razvučena iz 320 px 6 do 22, iz 160 px 2 do 7.
Rezultat se pamti po adresi (foto_cache), pa se svaka slika meri jednom.
"""
from __future__ import annotations

import io
import logging
import re
import time
from pathlib import Path

import requests

log = logging.getLogger("prestonica")
UA = {"User-Agent": "PrestonicaBot/1.0 (+https://prestonica.rs/o-nama.html)"}
MIN_STRANA = 900
MIN_OSTRINA = 25.0


def ostrina(im) -> float:
    import numpy as np
    try:
        import cv2
    except Exception:
        return 999.0                      # bez OpenCV-a ne odbijamo
    g = im.convert("L")
    if g.width > 800:
        g = g.resize((800, max(1, int(800 * g.height / g.width))))
    a = np.asarray(g, dtype=np.uint8)
    H, W = a.shape
    v = sorted(cv2.Laplacian(a[i * H // 4:(i + 1) * H // 4, j * W // 4:(j + 1) * W // 4], cv2.CV_64F).var()
               for i in range(4) for j in range(4))
    return float(v[-3])


def proveri_sliku(im) -> dict:
    """Za rutine i alate: PIL slika -> ocena."""
    W, H = im.size
    o = ostrina(im)
    razlog = ""
    if max(W, H) < MIN_STRANA:
        razlog = f"mala rezolucija {W}x{H}"
    elif o < MIN_OSTRINA:
        razlog = f"mutna (oštrina {o:.0f})"
    return {"ok": not razlog, "w": W, "h": H, "ostrina": round(o, 1), "razlog": razlog}


def _preuzmi(url: str):
    from PIL import Image
    r = requests.get(url, headers=UA, timeout=15)
    if r.status_code != 200 or len(r.content) < 2000:
        return None
    return Image.open(io.BytesIO(r.content))


def _veca_commons(src: str) -> str:
    m = re.match(r"(https://(?:thumb|upload)\.wikimedia\.org/wikipedia/commons/thumb/.+?/)(\d+)px-([^?]+)", src)
    if m and int(m.group(2)) < 1280:
        return f"{m.group(1)}1280px-{m.group(3)}"
    return ""


def proceni(img: dict, root: Path, kes: dict | None = None) -> dict | None:
    """None kad slika ne može da se preuzme (mreža): tada se ne sudi."""
    src = (img or {}).get("src", "")
    if not src:
        return None
    k = "kvalitet:" + src
    if kes is not None and k in kes:
        return kes[k].get("q")
    from PIL import Image
    from .build import _img_url
    try:
        if img.get("local"):
            p = Path(root) / "uploads" / "foto" / src.split("/", 1)[-1]
            im = Image.open(p) if p.exists() else None
        else:
            veca = _veca_commons(src)
            im = _preuzmi(veca) if veca else None
            if im is not None and max(im.size) >= MIN_STRANA:
                img["src"] = veca                 # sajt odsad prikazuje veću verziju
            else:
                im = _preuzmi(_img_url({"image": img}, "", "l"))
                if im is None and "upload.wikimedia.org/" in src:   # original uži od 1280 px nema tu verziju: meri se on sam, inače sitna slika prolazi
                    im = _preuzmi(src.split("?", 1)[0])
        if im is None:
            return None
        q = proveri_sliku(im.convert("RGB"))
    except Exception as e:
        log.info("Kvalitet slike nije izmeren (%s): %s", src[:80], e)
        return None
    if kes is not None:
        kes[k] = {"t": time.time(), "q": q}
        if img.get("src") != src:
            kes["kvalitet:" + img["src"]] = {"t": time.time(), "q": q}
    if not q["ok"]:
        log.info("Slika odbijena (%s): %s", q["razlog"], src[:90])
    return q
