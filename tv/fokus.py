"""Glava se nikad ne seče (Daniel, 17.12.2026): za svaku fotografiju koju TV pušta izračuna gde su lica.

fokus(url) -> {"fx", "fy", "ar"}: vodoravni i uspravni centar glavnih lica (0..1) i odnos širine i visine slike.
Program (tv.js) od toga pravi background-position tako da lica ostanu u kadru i kad slika ide preko celog ekrana,
a uspravne slike (ar < 0.9) prikazuje cele, preko zamućene iste fotografije. Bez lica: fy 0.3 (glave su obično gore).
Rezultati se pamte u /data/fokus.json, pa se svaka slika meri samo jednom.
"""
from __future__ import annotations

import io
import json
import logging
import os
from pathlib import Path

import requests

log = logging.getLogger("fokus")
MODEL = Path(__file__).with_name("modeli") / "yunet.onnx"
KES = Path(os.environ.get("PODACI", "/data")) / "fokus.json"
UA = {"User-Agent": "PrestonicaTV/1.0 (https://prestonica.rs)"}
_det = None
_kes: dict | None = None


def _detektor():
    global _det
    if _det is None:
        try:
            import cv2
            _det = cv2.FaceDetectorYN.create(str(MODEL), "", (320, 320), 0.72, 0.3, 50)
        except Exception as e:  # bez OpenCV-a ili modela: samo odnos stranica i podrazumevani fokus
            log.info("Detektor lica nije dostupan: %s", e)
            _det = False
    return _det


def lica(img) -> list[tuple[float, float, float, float]]:
    det = _detektor()
    if not det:
        return []
    import numpy as np
    k = min(1.0, 960 / max(img.size))
    sm = img if k == 1 else img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))))
    a = np.asarray(sm.convert("RGB"))[:, :, ::-1].copy()
    det.setInputSize((a.shape[1], a.shape[0]))
    _, f = det.detect(a)
    if f is None:
        return []
    out = [(float(x) / k, float(y) / k, float(w) / k, float(h) / k) for x, y, w, h in (r[:4] for r in f) if w > 12 and h > 12]
    return sorted(out, key=lambda r: -r[2] * r[3])


def izmeri(img) -> dict:
    W, H = img.size
    lc = lica(img)
    ar = round(W / max(1, H), 3)
    if not lc:
        return {"fx": 0.5, "fy": 0.3, "ar": ar, "w": W, "h": H}
    najv = lc[0][2] * lc[0][3]
    gl = [r for r in lc if r[2] * r[3] >= 0.35 * najv]  # sitna lica u pozadini se ne računaju
    x0 = min(r[0] for r in gl); x1 = max(r[0] + r[2] for r in gl)
    y0 = min(r[1] for r in gl); y1 = max(r[1] + r[3] for r in gl)
    return {"fx": round((x0 + x1) / 2 / W, 3), "fy": round((y0 + y1) / 2 / H, 3),
            "ft": round(max(0, y0 - 0.25 * (y1 - y0)) / H, 3), "ar": ar, "w": W, "h": H}


def fokus(url: str) -> dict | None:
    """Fokus za sliku na URL-u (ili lokalnoj putanji). None kad slika ne može da se učita."""
    global _kes
    if not url or url.startswith("data:"):
        return None
    if _kes is None:
        try:
            _kes = json.loads(KES.read_text())
        except Exception:
            _kes = {}
    k = url.split("?")[0] if "wikimedia" in url else url
    if k in _kes and "w" in _kes[k]:              # stari zapisi bez dimenzija se mere ponovo
        return _kes[k]
    try:
        from PIL import Image
        if url.startswith("http"):
            r = requests.get(url, headers=UA, timeout=20)
            r.raise_for_status()
            img = Image.open(io.BytesIO(r.content))
        else:
            img = Image.open(url)
        img.load()
        rez = izmeri(img)
    except Exception as e:
        log.info("Fokus %s: %s", url[:90], e)
        return None
    _kes[k] = rez
    try:
        KES.parent.mkdir(parents=True, exist_ok=True)
        tmp = KES.with_suffix(".tmp")
        tmp.write_text(json.dumps(_kes, ensure_ascii=False))
        tmp.replace(KES)
    except Exception as e:
        log.info("Fokus keš: %s", e)
    return rez


if __name__ == "__main__":
    import sys
    for u in sys.argv[1:]:
        print(u[:80], fokus(u))
