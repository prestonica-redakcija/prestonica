"""NASLOVNA SA ADOBE POZADINOM (Daniel 29.12.2026: "Uvedi gde pomaže"). Samo naslovna slika, nikad pokretni snimak.

1) python3 naslovna_adobe.py pripremi kadar.png rad/ --x0 555 --x1 1755 --glava 116
   kadar = čist kadar 1920x1080 sa snimka; x0-x1 = isečak po širini; glava = y temena govornika u kadru.
   Daje rad/priprema.png i ispisuje koliko piksela Adobe treba da doda gore i tačnu veličinu fajla.
2) Adobe konektor: image_generative_expand, expandPixels {"top": <broj>} -> sačuvaj kao rad/adobe.png
3) python3 naslovna_adobe.py spoji rad/ spec.json naslovna.jpg
   vraća izvorne piksele preko Adobeovih (lice ostaje netaknuto) i crta naslovnu šablonom izjave_dana.py iz istog spec-a.
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image

W, H, TEME, SAV = 1080, 1240, 480, 24  # teme glave ide na y 480, ispod zaglavlja; šav se stapa u 24 px


def pripremi(a):
    im = Image.open(a.kadar).convert("RGB")
    if not (0 <= a.x0 < a.x1 <= im.width and 0 <= a.glava < im.height):
        sys.exit("x0, x1 ili glava su van kadra")
    s = W / (a.x1 - a.x0)
    gore = round(TEME - a.glava * s)
    if s > 1.75:
        sys.exit(f"uvećanje {s:.2f}x je previše, uzmi širi isečak")
    if gore < 40:
        sys.exit("Adobe nije potreban: glava je već ispod zaglavlja, uradi običnu naslovnu")
    if gore > 420:
        sys.exit(f"trebalo bi izmisliti {gore} px, previše: uzmi drugi kadar ili običnu naslovnu")
    im = im.crop((a.x0, 0, a.x1, im.height)).resize((W, round(im.height * s)), Image.LANCZOS)
    if im.height + gore < H:
        sys.exit("isečak je prenizak, uzmi uži x0-x1")
    im = im.crop((0, 0, W, H - gore))
    os.makedirs(a.rad, exist_ok=True)
    p = os.path.join(a.rad, "priprema.png")
    im.save(p)
    print(json.dumps({"fajl": p, "file_size": os.path.getsize(p), "expandPixels": {"top": gore}, "uvecanje": round(s, 2)}))


def spoji(a):
    s = np.asarray(Image.open(os.path.join(a.rad, "priprema.png")).convert("RGB"), float)
    e = np.asarray(Image.open(os.path.join(a.rad, "adobe.png")).convert("RGB"), float)
    if e.shape != (H, W, 3):
        sys.exit(f"adobe.png je {e.shape[1]}x{e.shape[0]}, a treba {W}x{H}")
    g = H - s.shape[0]
    if np.abs(e[g + SAV:] - s[SAV:]).mean() > 8:
        sys.exit("Adobe je pomerio ili promenio izvorni deo slike, ne koristi ovu sliku")
    m = np.clip(np.arange(s.shape[0]) / SAV, 0, 1)[:, None, None]
    e[g:] = m * s + (1 - m) * e[g:]
    rad = os.path.abspath(a.rad)
    slika, video = os.path.join(rad, "spojeno.png"), os.path.join(rad, "mirna.mp4")
    Image.fromarray(e.round().astype(np.uint8)).save(slika)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", "25", "-i", slika, "-f", "lavfi", "-i",
                    "anoisesrc=r=48000:a=0.05", "-t", "4", "-c:v", "libx264", "-crf", "8", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", video], check=True)
    spec = json.load(open(a.spec))
    i = dict(spec["isecci"][0])
    i.update(video=video, od=0.05, do=3.0, dno=H, fokus=[0.5, 0.5], ocisti_zvuk=False,
             titl=[{"a": 0.3, "b": 2.95, "t": i["titl"][0]["t"]}])
    izlaz = os.path.join(rad, "render")
    n = os.path.join(rad, "spec-naslovna.json")
    json.dump({**spec, "formati": ["9x16"], "bez_uvoda": True, "izlaz": izlaz, "isecci": [i]}, open(n, "w"), ensure_ascii=False)
    ovde = os.path.dirname(os.path.abspath(__file__))
    subprocess.run([sys.executable, os.path.join(ovde, "izjave_dana.py"), n], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "0.9", "-i", os.path.join(izlaz, "izjave-9x16.mp4"),
                    "-frames:v", "1", "-q:v", "2", a.izlaz], check=True)
    print(a.izlaz)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    q = p.add_subparsers(dest="r", required=True)
    x = q.add_parser("pripremi"); x.add_argument("kadar"); x.add_argument("rad")
    for n in ("x0", "x1", "glava"):
        x.add_argument("--" + n, type=int, required=True)
    y = q.add_parser("spoji"); y.add_argument("rad"); y.add_argument("spec"); y.add_argument("izlaz")
    a = p.parse_args()
    {"pripremi": pripremi, "spoji": spoji}[a.r](a)
