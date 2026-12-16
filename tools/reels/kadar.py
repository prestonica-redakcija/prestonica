"""Pametan kadar (Daniel, 16.12.2026): svaka slika ide preko celog medijskog sloja, bez ružnog seckanja lica.

  "Svuda uvijek cijelu sliku, ne samo delić ... ali optimalizovano, ne da je iseckano."

uokviri(slika, w, h) vraća PIL sliku tačno w x h:
  1. nađe lica (OpenCV YuNet, model u modeli/yunet.onnx; bez OpenCV-a radi kao stari cover),
  2. skalira tako da slika POKRIJE ceo kadar, a lice bude prirodne veličine (oko 24 % visine kadra):
     malo lice (Ursula na širokoj fotografiji) se uveća, ogromno lice (tesan portret) se umanji,
  3. postavi lice vodoravno u sredinu i uspravno na fokus_y (ispod zaglavlja, iznad naslova),
  4. samo kad slika posle toga ne pokriva ceo kadar (tesan portret, mala slika), prazninu popuni
     ista fotografija, uvećana, zamućena i potamnjena, sa mekim prelazom: nikad prazno teget polje
     i nikad mala sličica u sredini.
video_fokus_x(snimak) daje vodoravni položaj lica (0..1) za isecanje snimka u uspravan kadar.
"""
import os, sys, subprocess
from PIL import Image, ImageFilter, ImageOps

_OVDE = os.path.dirname(os.path.abspath(__file__))
MODELI = [os.path.join(_OVDE, "modeli", "yunet.onnx"),
          "/mnt/project-files/redakcija-alati/modeli/yunet.onnx"]
_DET = None; _CV = None

def _cv2():
    global _CV
    if _CV is None:
        try:
            import cv2
        except ImportError:
            try:
                subprocess.run([sys.executable, "-m", "pip", "install", "-q", "opencv-python-headless"],
                               check=True, timeout=180, capture_output=True)
                import cv2
            except Exception:
                cv2 = False
        _CV = cv2
    return _CV

def _detektor():
    global _DET
    if _DET is None:
        cv2 = _cv2(); m = next((p for p in MODELI if os.path.exists(p)), None)
        _DET = cv2.FaceDetectorYN.create(m, "", (320, 320), 0.72, 0.3, 50) if (cv2 and m and hasattr(cv2, "FaceDetectorYN")) else False
    return _DET

def lica(img):
    """Lista lica [(x, y, w, h)] u pikselima slike, najveće prvo. Prazna lista kad nema lica ili OpenCV-a."""
    det = _detektor()
    if not det: return []
    import numpy as np
    k = min(1.0, 960 / max(img.size)); sm = img if k == 1 else img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))))
    a = np.asarray(sm.convert("RGB"))[:, :, ::-1].copy()
    det.setInputSize((a.shape[1], a.shape[0]))
    _, f = det.detect(a)
    if f is None: return []
    out = [(x / k, y / k, w / k, h / k) for x, y, w, h in (r[:4] for r in f) if w > 12 and h > 12]
    return sorted(out, key=lambda r: -r[2] * r[3])

def _glavna(lc):
    """Okvir oko glavnih lica (ignoriše sitna lica u pozadini)."""
    if not lc: return None
    hmax = lc[0][3]; gl = [r for r in lc if r[3] >= 0.45 * hmax][:4]
    x0 = min(r[0] for r in gl); y0 = min(r[1] for r in gl)
    x1 = max(r[0] + r[2] for r in gl); y1 = max(r[1] + r[3] for r in gl)
    return x0, y0, x1, y1, hmax

def _popuna(img, w, h, s, ox, oy):
    """Ista fotografija preko celog kadra, u istoj razmeri kao oštra slika ali veća, jako zamućena:
    na studijskom portretu (jednobojna pozadina) prelaz se ne vidi, kadar izgleda pun."""
    iw, ih = img.size; sf = max(w / iw, h / ih) * 1.06
    q = 4; m = img.resize((max(1, int(iw * sf / q)), max(1, int(ih * sf / q))), Image.BILINEAR)
    # poravnaj sa oštrom slikom: ista tačka slike (sredina oštrog dela) u istoj tački kadra
    cxs, cys = (ox + w / 2) / s, (oy + h / 2) / s            # tačka izvora u sredini kadra
    x = int(cxs * sf / q - w / q / 2); y = int(cys * sf / q - h / q / 2)
    x = min(max(x, 0), m.width - w // q); y = min(max(y, 0), m.height - h // q)
    m = m.crop((x, y, x + w // q, y + h // q)).filter(ImageFilter.GaussianBlur(6))
    m = Image.blend(m, Image.new("RGB", m.size, (8, 14, 32)), 0.12)
    return m.resize((w, h), Image.BILINEAR)

def uokviri(img, w, h, fokus_y=0.42, lice_h=0.24, ytop=1 / 3, max_uvecanje=3.2, fokus=None, info=None):
    """img: PIL slika; w, h: veličina kadra; fokus_y: gde (0..1 visine) stoji sredina lica;
    lice_h: željena visina lica kao deo visine kadra; ytop: uspravni položaj kad nema lica (kao stari cover);
    fokus: (x, y) 0..1 u slici, ručno, kad treba baš određena osoba (preskače traženje lica)."""
    img = ImageOps.exif_transpose(img).convert("RGB"); iw, ih = img.size
    s_cov = max(w / iw, h / ih); s = s_cov; rezim = "cover"
    lc = [] if fokus else lica(img); g = _glavna(lc)
    if g and (g[2] - g[0]) * s_cov > 0.92 * w:              # glavna lica ne staju zajedno: najveće lice
        iw2 = iw / 2; kand = [r for r in lc if r[3] >= 0.85 * lc[0][3]]   # od podjednako velikih lica: najbliže sredini slike
        x, y, fw, fh_ = min(kand, key=lambda r: abs(r[0] + r[2] / 2 - iw2)); g = (x, y, x + fw, y + fh_, fh_)
    if fokus:
        fcx, fcy = fokus[0] * iw, fokus[1] * ih; rezim = "rucno"
    if g:
        x0, y0, x1, y1, fh = g; fcx, fcy = (x0 + x1) / 2, (y0 + y1) / 2
        s_lice = lice_h * h / fh; s_sirina = 0.92 * w / max(1, x1 - x0)
        if s_cov * fh > 0.30 * h:                          # tesan portret: malo umanji, ivice popuni zamućena ista slika
            s = max(0.27 * h / fh, 0.75 * s_cov); rezim = "lice-umanjeno"
        elif s_cov * fh < 0.2 * h:                         # sitno lice: uvećaj koliko rezolucija dozvoljava
            s = max(s_cov, min(s_lice, s_sirina, max_uvecanje, 2.4 * s_cov)); rezim = "lice-uvecano"
        else:
            rezim = "lice"
    elif not fokus and s_cov > max_uvecanje * 1.1:          # premala slika bez lica: oštra slika na zamućenoj podlozi
        s = max_uvecanje * 1.1; rezim = "mala"
    sw, sh = max(1, int(iw * s + .5)), max(1, int(ih * s + .5))
    big = img.resize((sw, sh), Image.LANCZOS)
    if s > 1.7: big = big.filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=2))
    imaf = bool(g) or bool(fokus)
    cx, cy = (fcx * s, fcy * s) if imaf else (sw / 2, None)
    # vodoravno: lice u sredinu; uspravno: lice na fokus_y; bez lica kao stari cover (ytop)
    ox = cx - w / 2
    oy = (cy - fokus_y * h) if cy is not None else (sh - h) * ytop
    ox = min(max(ox, 0), sw - w) if sw >= w else (sw - w) / 2
    oy = min(max(oy, 0), sh - h) if sh >= h else (min(max(cy - fokus_y * h, sh - h), 0) if cy is not None else (sh - h) / 2)
    ox, oy = int(round(ox)), int(round(oy))
    if sw >= w and sh >= h:
        out = big.crop((ox, oy, ox + w, oy + h))
    else:
        out = _popuna(img, w, h, s, ox, oy)
        f = max(10, int(w * 0.07))                           # širok mek prelaz
        from PIL import ImageDraw
        mask = Image.new("L", (sw, sh), 0)
        ImageDraw.Draw(mask).rectangle([f if -ox > 0 else -f * 2, f if -oy > 0 else -f * 2,
                                        sw - 1 - (f if -ox + sw < w else -f * 2), sh - 1 - (f if -oy + sh < h else -f * 2)], fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(f / 2))
        out.paste(big, (-ox, -oy), mask)
    if info is not None: info.update(rezim=rezim, lica=len(lc), uvecanje=round(float(s), 2))
    return out

def video_fokus_x(path, ss=0.0, trajanje=4.0):
    """Vodoravni položaj (0..1) glavnog lica u snimku, iz tri kadra; None kad lica nema."""
    xs = []
    for t in (0.2, 0.5, 0.8):
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{ss + trajanje * t:.2f}", "-i", path, "-frames:v", "1",
                            "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
        if not r.stdout: continue
        import io
        im = Image.open(io.BytesIO(r.stdout)); g = _glavna(lica(im))
        if g: xs.append((g[0] + g[2]) / 2 / im.width)
    return sorted(xs)[len(xs) // 2] if xs else None

def ffmpeg_isecak(w, h, fx=None):
    """ffmpeg filter: pokrij w x h, iseci oko fx (0..1) umesto oko sredine."""
    x = "(iw-ow)/2" if fx is None else f"min(max(iw*{fx:.4f}-ow/2\\,0)\\,iw-ow)"
    return f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}:{x}:(ih-oh)/2"

if __name__ == "__main__":
    # python3 kadar.py ulaz.jpg izlaz.jpg [w h fokus_y]
    a = sys.argv[1:]; w, h = (int(a[2]), int(a[3])) if len(a) > 3 else (1080, 1920)
    inf = {}; uokviri(Image.open(a[0]), w, h, float(a[4]) if len(a) > 4 else 0.42, info=inf).save(a[1], quality=92); print(inf)
