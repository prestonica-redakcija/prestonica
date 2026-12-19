"""BROJ DANA (Daniel 19.12.2026): jedan broj koji se tiče novčanika, preko celog ekrana od prve sličice.

Zamenjuje rils "Prestonica uživo" od 12:45. 15-25 s, samo 9:16 (IG rils + YouTube Short preko ogledala).
Glas: samo "Prestonica anker B" (jedan-glas pravilo), svaka scena svoj mp3 + reči sa vremenima (ElevenLabs words).

Upotreba: python3 broj_dana.py spec.json
spec = {
  "rubrika": "BROJ DANA",
  "izvor": "Euronews Srbija, 4zida",              # uvek u kadru
  "izlaz": "/putanja/folder",                      # -> broj-dana.mp4 + naslovna.jpg
  "scene": [
    {"tip": "broj", "nad": "PROSEČAN KVADRAT", "broj": "3.269", "znak": "€",
     "opis": "Novi Beograd, stan", "traka": "opciono crvena traka",
     "zvuk": "s1.mp3", "reci": [{"text","start","end"}...], "titl": "3.269 evra. Toliko je ..."},
    {"tip": "poredjenje", "nad": "CENA KVADRATA PO BLOKU", "jedinica": "€/m²",
     "stavke": [{"ime": "Blok 65", "vrednost": 4968, "istakni": "crvena", "od_reci": 7}, ...], ...},
    {"tip": "racunica", "nad": "STAN OD 50 m²", "red": "4.968 − 2.450 = 2.518 €/m²",
     "broj": 125900, "znak": "€", "opis": "razlike, Blok 65 naspram Ledina", "od_reci": 9, ...},
    {"tip": "kraj", "duh": "3.269", "poruka": "Pošalji nekome ko traži stan.", "sutra": "Sutra u 12:45, novi broj.", ...}
  ]
}
"od_reci" = indeks izgovorene reči (u "reci" te scene) kada element ulazi / brojač kreće.
Titl je živ, reč po reč (isti kao Izjave dana): prikazani tekst sme da ima cifre, izgovor ide slovima;
poravnaj() spaja ono što se poklapa, a cifre dobijaju vreme između suseda.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brend as B  # noqa: E402
import izjave_dana as I  # noqa: E402

FPS = B.VIDEO["fps"]
F = B.FORMATI["reel"]
W, H = F["W"], F["H"]
CX = W // 2
REP = 0.35          # tišina posle svake scene
XF = 6              # kadrova pretapanja između scena
GHOST = (58, 79, 133)
R = I.raspored("9x16", "reels")


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def fmt_broj(v):
    return f"{int(round(v)):,}".replace(",", ".")


def fit(d, tekst, fontfn, maxw, start, minimum=40):
    s = start
    while s > minimum and d.textlength(tekst, font=fontfn(s)) > maxw:
        s -= 4
    return fontfn(s)


# ---------- stalni slojevi ----------
def pozadina():
    """Teget sa blagim svetlijim sjajem iza broja (crta se jednom, zamućenje na četvrtini veličine)."""
    q = 4
    sjaj = Image.new("L", (W // q, H // q), 0)
    ImageDraw.Draw(sjaj).ellipse([W // q * 0.1, H // q * 0.2, W // q * 0.9, H // q * 0.55], fill=70)
    sjaj = sjaj.filter(ImageFilter.GaussianBlur(45)).resize((W, H))
    img = Image.new("RGB", (W, H), B.NAVY)
    img.paste(Image.new("RGB", (W, H), (32, 50, 100)), (0, 0), sjaj)
    return img.convert("RGBA")


def zaglavlje(sp):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    y = F["SAFE_TOP"] - 20
    B.logotip(d, F["MX"], y, vel=44)
    f = B.SEMI(26)
    t = sp.get("rubrika", "BROJ DANA")
    tw = B.tracked_w(d, t, f, 3)
    x = F["SAFE_RIGHT"] - tw - 36
    d.rounded_rectangle([x, y - 2, F["SAFE_RIGHT"], y + 46], 23, fill=B.RED)
    B.tracked(d, (x + 18, y + 7), t, f, B.WHITE, 3)
    fi = B.MED(24)
    izv = "IZVOR: " + sp["izvor"]
    B.tracked(d, (F["MX"], R["titl_y"] + 2 * R["titl_lh"] + 64), izv.upper(), fi, B.MUTED, 1.5)
    return img


def napredak(d, p):
    y = F["SAFE_TOP"] + 52
    d.rectangle([F["MX"], y, F["SAFE_RIGHT"], y + 3], fill=B.LINE)
    d.rectangle([F["MX"], y, F["MX"] + int((F["SAFE_RIGHT"] - F["MX"]) * p), y + 3], fill=B.RED)


def centar_tekst(d, y, tekst, f, fill, track=0.0):
    tw = B.tracked_w(d, tekst, f, track) if track else d.textlength(tekst, font=f)
    if track:
        B.tracked(d, (CX - tw / 2, y), tekst, f, fill, track)
    else:
        d.text((CX - tw / 2, y), tekst, font=f, fill=fill)
    return tw


def alfa(img, a):
    if a >= 0.999:
        return img
    r = img.copy()
    r.putalpha(r.getchannel("A").point(lambda v: int(v * max(0.0, a))))
    return r


# ---------- scene: vraćaju RGBA sloj za vreme t (sekunde od početka scene) ----------
class Scena:
    def __init__(self, s, folder):
        self.s = s
        self.reci = s.get("reci", [])
        self.zvuk = os.path.join(folder, s["zvuk"]) if s.get("zvuk") and not os.path.isabs(s["zvuk"]) else s.get("zvuk")
        kraj_govora = self.reci[-1]["end"] if self.reci else 2.5
        self.dur = max(float(s.get("min", 0)), kraj_govora + REP)
        self.kes = {}

    def t_reci(self, k, default=0.0):
        if k is None or not self.reci:
            return default
        k = max(0, min(len(self.reci) - 1, int(k)))
        return self.reci[k]["start"]


def sloj_broj(sc, t):
    s = sc.s
    if "baza" not in sc.kes:
        img = Image.new("RGBA", (W, 900), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        f = fit(d, s["broj"] + " " + s.get("znak", ""), B.DISPX, 860, 360)
        fz = B.DISPX(int(f.size * 0.42))
        bw = d.textlength(s["broj"], font=f)
        zw = d.textlength(" " + s.get("znak", ""), font=fz) if s.get("znak") else 0
        x = CX - (bw + zw) / 2
        bb = d.textbbox((0, 0), s["broj"], font=f)
        y = 300 - bb[1]
        d.text((x, y), s["broj"], font=f, fill=B.WHITE)
        if zw:
            zb = d.textbbox((0, 0), s["znak"], font=fz)
            d.text((x + bw + 14, y + bb[3] - zb[3]), s["znak"], font=fz, fill=B.RED)
        sc.kes["baza"] = img
        sc.kes["dno"] = y + bb[3]
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    y0 = 460  # vrh sloja na ekranu
    # nad-naslov
    centar_tekst(d, y0 + 120, s.get("nad", ""), B.SEMI(30), B.STEEL, 4)
    # broj: vidljiv od kadra 0, lagano se smiruje 1.06 -> 1.0
    sk = 1.035 - 0.035 * ease(t / 0.6)
    b = sc.kes["baza"]
    bw, bh = int(W * sk), int(b.height * sk)
    bs = b.resize((bw, bh), Image.LANCZOS) if sk > 1.0005 else b
    lay.alpha_composite(bs, (int(CX - bw / 2), int(y0 - (bh - b.height) * 0.45)))
    yo = y0 + sc.kes["dno"] + 46
    a = ease((t - 0.25) / 0.4)
    sloj = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ds = ImageDraw.Draw(sloj)
    centar_tekst(ds, yo, s.get("opis", ""), B.DISP(48), B.WHITE)
    if s.get("traka"):
        f = B.SEMI(32)
        tw = ds.textlength(s["traka"], font=f)
        ds.rounded_rectangle([CX - tw / 2 - 26, yo + 84, CX + tw / 2 + 26, yo + 140], 28, fill=B.RED)
        ds.text((CX - tw / 2, yo + 92), s["traka"], font=f, fill=B.WHITE)
    lay.alpha_composite(alfa(sloj, a), (0, int(14 * (1 - a))))
    return lay


def sloj_poredjenje(sc, t):
    s = sc.s
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    centar_tekst(d, 440, s.get("nad", ""), B.SEMI(30), B.STEEL, 4)
    if s.get("naslov"):
        centar_tekst(d, 490, s["naslov"], B.DISPX(72), B.WHITE)
    st = s["stavke"]
    vmax = max(x["vrednost"] for x in st)
    x0, x1 = F["MX"], W - 98 - 20
    top, korak = 650, 128
    fi, fv = B.SEMI(34), B.DISPX(44)
    for k, it in enumerate(st):
        tk = sc.t_reci(it.get("od_reci"), 0.15 + 0.18 * k)
        p = ease((t - tk) / 0.7)
        if t < tk - 0.05:
            continue
        y = top + k * korak
        boja = {"crvena": B.RED, "bela": B.WHITE}.get(it.get("istakni"), (70, 92, 150))
        tekst = B.WHITE if it.get("istakni") else B.STEEL
        a = ease((t - tk) / 0.3)
        sl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ds = ImageDraw.Draw(sl)
        ds.text((x0, y), it["ime"], font=fi, fill=tekst)
        v = fmt_broj(it["vrednost"] * p)
        vw = ds.textlength(v, font=fv)
        ds.text((x1 - vw, y - 8), v, font=fv, fill=tekst)
        bw = (x1 - x0) * it["vrednost"] / vmax * p
        ds.rounded_rectangle([x0, y + 54, x1, y + 70], 8, fill=(26, 40, 80))
        if bw > 16:
            ds.rounded_rectangle([x0, y + 54, x0 + bw, y + 70], 8, fill=boja)
        lay.alpha_composite(alfa(sl, a))
    if s.get("jedinica"):
        d.text((x0, top + len(st) * korak + 6), s["jedinica"], font=B.MED(26), fill=B.MUTED)
    return lay


def sloj_racunica(sc, t):
    s = sc.s
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    centar_tekst(d, 520, s.get("nad", ""), B.SEMI(30), B.STEEL, 4)
    if s.get("red"):
        a = ease((t - 0.1) / 0.4)
        sl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        centar_tekst(ImageDraw.Draw(sl), 580, s["red"], B.DISP(44), B.WHITE)
        lay.alpha_composite(alfa(sl, a))
    d.rectangle([CX - 40, 680, CX + 40, 684], fill=B.RED)
    t0 = sc.t_reci(s.get("od_reci"), 0.4)
    t1 = sc.reci[-1]["start"] if sc.reci else t0 + 1.5
    t1 = max(t1, t0 + 1.0)
    p = ease((t - t0) / (t1 - t0))
    v = fmt_broj(s["broj"] * p)
    fin = fmt_broj(s["broj"])
    f = fit(d, fin + " " + s.get("znak", ""), B.DISPX, 860, 230)
    fz = B.DISPX(int(f.size * 0.5))
    bb = d.textbbox((0, 0), fin, font=f)
    vw = d.textlength(fin, font=f)
    zw = d.textlength(" " + s.get("znak", ""), font=fz)
    x = CX - (vw + zw) / 2
    y = 760 - bb[1]
    d.text((x + vw - d.textlength(v, font=f), y), v, font=f, fill=B.WHITE)  # desno poravnat brojač, bez skakanja
    zb = d.textbbox((0, 0), s.get("znak", "") or "x", font=fz)
    d.text((x + vw + 14, y + bb[3] - zb[3]), s.get("znak", ""), font=fz, fill=B.RED)
    if s.get("opis"):
        a = ease((t - t1) / 0.4)
        sl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        centar_tekst(ImageDraw.Draw(sl), 760 + bb[3] - bb[1] + 50, s["opis"], B.DISP(44), B.WHITE)
        lay.alpha_composite(alfa(sl, a))
    return lay


def sloj_kraj(sc, t):
    s = sc.s
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    if s.get("duh"):
        f = fit(d, s["duh"], B.DISPX, 700, 240)
        centar_tekst(d, 450, s["duh"], f, GHOST)
    fp = B.DISPX(70)
    sir = d.textlength(s["poruka"], font=fp)
    redovi = B.wrap(d, s["poruka"], fp, min(760, sir / 2 + 120) if sir > 760 else 760)
    y = 780
    for r in redovi:
        centar_tekst(d, y, r, B.DISPX(70), B.WHITE)
        y += 86
    d.rectangle([CX - 40, y + 30, CX + 40, y + 34], fill=B.RED)
    a = ease((t - sc.t_reci(s.get("od_reci"), 1.6)) / 0.35)
    sl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ds = ImageDraw.Draw(sl)
    centar_tekst(ds, y + 70, s.get("sutra", ""), B.SEMI(38), B.STEEL)
    centar_tekst(ds, y + 130, "prestonica.rs", B.MED(30), B.MUTED)
    lay.alpha_composite(alfa(sl, a))
    return lay


SLOJ = {"broj": sloj_broj, "poredjenje": sloj_poredjenje, "racunica": sloj_racunica, "kraj": sloj_kraj}


# ---------- titl ----------
def delovi(sc, t_off):
    """[(tekst, [(a,b) po reči])] u globalnom vremenu; tekst seče na delove od najviše 2 reda."""
    tekst = sc.s.get("titl", "")
    if not tekst:
        return []
    reci = tekst.split()
    izg = [(w["text"], w["start"], w["end"]) for w in sc.reci]
    vr = I.poravnaj(reci, izg, 0.0, sc.dur - REP)
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    f = B.SEMI(R["titl_f"])
    staje = lambda g: len(B.wrap(d, " ".join(reci[j] for j in g), f, R["titl_w"] - 54)) <= B.TITL_REDOVA

    def podeli(g):  # predugačku rečenicu seci na zarezu najbližem sredini, inače na sredini
        if staje(g) or len(g) < 2:
            return [g]
        mesta = [i for i in range(1, len(g)) if reci[g[i - 1]].endswith((",", ":", ";"))] or list(range(1, len(g)))
        i = min(mesta, key=lambda m: abs(m - len(g) / 2))
        return podeli(g[:i]) + podeli(g[i:])
    out, cur = [], []
    for k, w in enumerate(reci):  # prvo po rečenicama
        cur.append(k)
        if w.endswith((".", "?", "!")) or k == len(reci) - 1:
            out += podeli(cur)
            cur = []
    return [(" ".join(reci[j] for j in g), [(vr[j][0] + t_off, vr[j][1] + t_off) for j in g]) for g in out]


def titl_u(svi, t, kes):
    for i, (tekst, v) in enumerate(svi):
        kraj = svi[i + 1][1][0][0] if i + 1 < len(svi) else v[-1][1] + 0.6
        if v[0][0] - 0.05 <= t < kraj:
            tek = sum(1 for a, b in v if a <= t) - 1
            if t > v[-1][1] + 0.05:
                tek = len(v)
            key = (i, tek)
            if key not in kes:
                kes[key] = I.titl_traka(R, tekst, tek)
            return kes[key]
    return None


# ---------- zvuk ----------
def zvuk(scene, tmp, ukupno):
    ulazi, fc, mix = [], [], []
    t = 0.0
    n = 0
    for k, sc in enumerate(scene):
        if sc.zvuk:
            ulazi += ["-i", sc.zvuk]
            fc.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={int(t * 1000)}|{int(t * 1000)}[g{n}]")
            mix.append(f"[g{n}]")
            n += 1
        if k > 0:  # kratak prelaz (filtrirani šum), bez muzike
            ulazi += ["-f", "lavfi", "-t", "0.6", "-i", "anoisesrc=d=0.6:c=pink:a=0.25:r=48000"]
            fc.append(f"[{n}:a]highpass=f=400,lowpass=f=3000,afade=t=in:d=0.2,afade=t=out:st=0.2:d=0.4,volume=0.35,"
                      f"aformat=channel_layouts=stereo,adelay={int(max(0, t - 0.25) * 1000)}|{int(max(0, t - 0.25) * 1000)}[g{n}]")
            mix.append(f"[g{n}]")
            n += 1
        t += sc.dur
    fc.append("".join(mix) + f"amix=inputs={len(mix)}:normalize=0,apad,atrim=0:{ukupno:.3f},{B.VIDEO['loudnorm']}[au]")
    out = os.path.join(tmp, "zvuk.wav")
    I.run(["ffmpeg", "-loglevel", "error", "-y"] + ulazi + ["-filter_complex", ";".join(fc), "-map", "[au]", out])
    return out


def main(spec_path):
    sp = json.load(open(spec_path))
    folder = os.path.dirname(os.path.abspath(spec_path))
    izlaz = sp.get("izlaz", folder)
    os.makedirs(izlaz, exist_ok=True)
    scene = [Scena(s, folder) for s in sp["scene"]]
    ukupno = sum(sc.dur for sc in scene)
    poc, t = [], 0.0
    for sc in scene:
        poc.append(t)
        t += sc.dur
    svi = [x for sc, p in zip(scene, poc) for x in delovi(sc, p)]
    bg = pozadina()
    zg = zaglavlje(sp)
    tmp = tempfile.mkdtemp(prefix="broj_")
    au = zvuk(scene, tmp, ukupno)
    out = os.path.join(izlaz, "broj-dana.mp4")
    V = B.VIDEO
    p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-i", au, "-map", "0:v", "-map", "1:a",
                          "-c:v", V["vcodec"], "-preset", V["preset"], "-crf", str(V["crf"]), "-profile:v", V["profil"],
                          "-pix_fmt", V["pix_fmt"], "-c:a", V["acodec"], "-ar", str(V["ar"]), "-b:a", V["ab"],
                          "-shortest", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    n = int(round(ukupno * FPS))
    kes_t = {}
    naslovna = None
    for fr in range(n):
        tg = fr / FPS
        k = max(i for i in range(len(scene)) if poc[i] <= tg + 1e-6)
        sc = scene[k]
        lay = SLOJ[sc.s["tip"]](sc, tg - poc[k])
        # pretapanje u sledeću scenu: poslednjih XF kadrova
        if k + 1 < len(scene) and tg > poc[k + 1] - XF / FPS:
            a = (tg - (poc[k + 1] - XF / FPS)) / (XF / FPS)
            sl = scene[k + 1]
            lay = Image.blend(lay, SLOJ[sl.s["tip"]](sl, 0.0), max(0.0, min(1.0, a)))
        fr_img = bg.copy()
        fr_img.alpha_composite(lay)
        fr_img.alpha_composite(zg)
        napredak(ImageDraw.Draw(fr_img), tg / ukupno)
        ti = titl_u(svi, tg, kes_t)
        if ti:
            fr_img.alpha_composite(ti[0], (0, R["titl_y"] - ti[1]))
        rgb = fr_img.convert("RGB")
        if fr == int(0.8 * FPS):
            naslovna = rgb
        p.stdin.write(rgb.tobytes())
    p.stdin.close()
    if p.wait():
        raise SystemExit("ffmpeg greška pri kodiranju")
    if naslovna is not None:
        naslovna.save(os.path.join(izlaz, "naslovna.jpg"), quality=92)
    print(json.dumps({"video": out, "trajanje": round(ukupno, 2), "kadrova": n}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
