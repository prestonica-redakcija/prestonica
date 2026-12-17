"""Glava se nikad ne seče (Daniel, 17.12.2026): gde da se iseče fotografija za karticu (X, Telegram, OG).

pomak(img, w, h) -> (l, t) u pikselima: isečak w x h iz već skalirane slike (cover) tako da lica ostanu u kadru,
sa malo prostora iznad glave. Lica traži OpenCV YuNet (tv/modeli/yunet.onnx) kad je OpenCV instaliran; bez njega
uspravna slika se seče od gornjeg dela (glave su gore), a položena sa težištem u gornjoj trećini.
"""
from __future__ import annotations

from pathlib import Path

MODEL = Path(__file__).resolve().parent.parent / "tv" / "modeli" / "yunet.onnx"
_det = None


def _detektor():
    global _det
    if _det is None:
        try:
            import cv2
            _det = cv2.FaceDetectorYN.create(str(MODEL), "", (320, 320), 0.72, 0.3, 50) if MODEL.exists() else False
        except Exception:
            _det = False
    return _det


def lica(img) -> list[tuple[float, float, float, float]]:
    det = _detektor()
    if not det:
        return []
    try:
        import numpy as np
        k = min(1.0, 960 / max(img.size))
        sm = img if k == 1 else img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))))
        a = np.asarray(sm.convert("RGB"))[:, :, ::-1].copy()
        det.setInputSize((a.shape[1], a.shape[0]))
        _, f = det.detect(a)
    except Exception:
        return []
    if f is None:
        return []
    out = [(float(x) / k, float(y) / k, float(w) / k, float(h) / k) for x, y, w, h in (r[:4] for r in f) if w > 12 and h > 12]
    return sorted(out, key=lambda r: -r[2] * r[3])


def pomak(img, w: int, h: int) -> tuple[int, int]:
    """img je već skalirana tako da pokriva w x h (cover). Vraća levi i gornji pomak isečka."""
    W, H = img.size
    lc = lica(img)
    if lc:
        najv = lc[0][2] * lc[0][3]
        gl = [r for r in lc if r[2] * r[3] >= 0.35 * najv]
        x0 = min(r[0] for r in gl); x1 = max(r[0] + r[2] for r in gl)
        y0 = min(r[1] for r in gl); y1 = max(r[1] + r[3] for r in gl)
        cx = (x0 + x1) / 2
        t = y0 - 0.35 * (y1 - y0) - 0.08 * h          # prostor iznad glave
        if y1 - t > h:                                   # lica viša od kadra: centriraj ih
            t = (y0 + y1) / 2 - h / 2
        l = cx - w / 2
    else:
        l = (W - w) / 2
        t = (H - h) * (0.08 if H / W > 1.05 else 0.33)
    return int(min(max(0, l), W - w)), int(min(max(0, t), H - h))
