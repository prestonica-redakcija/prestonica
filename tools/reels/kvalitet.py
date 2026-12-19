#!/usr/bin/env python3
"""Zakon 4 (Daniel, 19.12.2026): nijedna slika ni snimak lošeg kvaliteta, nigde (portal, Instagram, YouTube, X, Facebook, TV).
"nijednu sliku, a da nije dobar kvalitet ... da se vidi jasno, a ne da bude blurry ili amaterski ... za dalje nijedan."

Upotreba:  python3 kvalitet.py <fajl> [<fajl> ...]     -> "OK ..." ili "LOŠE ..." po fajlu, izlaz 4 ako je bar jedan loš
Iz koda:   from kvalitet import proveri; proveri(putanja) -> {"ok", "razlog", ...}

Pravila (ista kao portal, engine/kvalitet.py):
  - fotografija: duža stranica bar 900 px, a za rils/stori preko celog ekrana bar 1080 px (--ceo-ekran)
  - oštrina: treće najoštrije od 16 polja (Laplasova varijansa na 800 px) bar 25; mutna, razvučena ili
    ponovo uvećana mala slika pada (dobre 36-4700, razvučena iz 320 px 6-22, iz 160 px 2-7)
  - snimak: kraća stranica bar 480 px i oštrina srednjeg frejma bar 25
Ne prolazi: traži veću verziju (Commons 1280px/1920px, original sa sajta institucije), drugi snimak ili drugu sliku.
Nikad ne "popravljaj" malu sliku uvećanjem.
"""
import json
import os
import subprocess
import sys
import tempfile

MIN_STRANA, MIN_CEO, MIN_OSTRINA, MIN_VIDEO = 900, 1080, 25.0, 480


def _ostrina(im):
    import numpy as np
    import cv2
    g = im.convert("L")
    if g.width > 800:
        g = g.resize((800, max(1, int(800 * g.height / g.width))))
    a = np.asarray(g, dtype=np.uint8)
    H, W = a.shape
    v = sorted(cv2.Laplacian(a[i * H // 4:(i + 1) * H // 4, j * W // 4:(j + 1) * W // 4], cv2.CV_64F).var()
               for i in range(4) for j in range(4))
    return float(v[-3])


def proveri(put, ceo_ekran=False):
    from PIL import Image
    ext = os.path.splitext(put)[1].lower()
    if ext in (".mp4", ".mov", ".webm", ".mkv", ".m4v"):
        p = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                       "stream=width,height:format=duration", "-of", "json", put],
                                      capture_output=True, text=True).stdout or "{}")
        s = (p.get("streams") or [{}])[0]
        W, H = int(s.get("width", 0)), int(s.get("height", 0))
        d = float((p.get("format") or {}).get("duration", 0) or 0)
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, "f.jpg")
            subprocess.run(["ffmpeg", "-v", "error", "-ss", str(d / 2), "-i", put, "-frames:v", "1", "-y", f])
            o = _ostrina(Image.open(f)) if os.path.exists(f) else 0.0
        razlog = (f"mala rezolucija snimka {W}x{H}" if min(W, H) < MIN_VIDEO else
                  f"mutan snimak (oštrina {o:.0f})" if o < MIN_OSTRINA else "")
    else:
        im = Image.open(put).convert("RGB")
        W, H = im.size
        o = _ostrina(im)
        prag = MIN_CEO if ceo_ekran else MIN_STRANA
        razlog = (f"mala rezolucija {W}x{H} (treba bar {prag} px)" if max(W, H) < prag else
                  f"mutna (oštrina {o:.0f})" if o < MIN_OSTRINA else "")
    return {"ok": not razlog, "w": W, "h": H, "ostrina": round(o, 1), "razlog": razlog}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    ceo = "--ceo-ekran" in sys.argv
    los = False
    for a in args:
        q = proveri(a, ceo)
        los |= not q["ok"]
        print(("OK   " if q["ok"] else "LOŠE ") + a + f"  {q['w']}x{q['h']} oštrina {q['ostrina']}" + (f"  -> {q['razlog']}" if q["razlog"] else ""))
    sys.exit(4 if los else 0)
