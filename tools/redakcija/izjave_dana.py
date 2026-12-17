"""IZJAVE DANA / NAJBOLJE IZ SKUPŠTINE: dnevni video od pravih isečaka (Daniel 16.12.2026).

Jedan spec -> dva fajla istog dizajna:
  izjave-9x16.mp4   1080x1920  Instagram rils + YouTube Short (+ stori sa linkom)
  izjave-16x9.mp4   1920x1080  YouTube video, X (Grok Bot), portal

Pravila ugrađena u šablon:
- Snimak se NIKAD ne seče: ceo kadar (16:9 preko cele širine, uspravan preko cele visine) stoji na
  "širokoj pozadini" = isti snimak zamućen i zatamnjen preko celog ekrana (Daniel: "da mu da široko pozadinu").
- Brend iz brend.py (boje, Inter, logotip, MX 150 / SAFE_RIGHT 870 u 9:16, safe zone IG i YouTube).
- Titl dva reda (PRAVILA-VIZUAL 3), ime i funkcija govornika, "IZVOR: <zvaničan nalog>" u kadru.
- Zvuk: original govornika, svaki isečak izjednačen pa ceo video loudnorm -14 LUFS (IG/YT standard).

Upotreba: python3 izjave_dana.py spec.json
spec = {
  "rubrika": "IZJAVE DANA",                 # ili "NAJBOLJE IZ SKUPŠTINE", "SRBIJA DANAS"
  "datum": "SREDA, 16. DECEMBAR 2026.",
  "uvod": "Pet izjava koje su obeležile dan",
  "kraj": {"poziv": "Ceo pregled dana", "url": "prestonica.rs"},
  "izlaz": "/putanja/folder",
  "formati": ["9x16", "16x9"],             # opciono
  "stil": "reels",                         # 9:16: reels | zamucen | teget | traka (Daniel bira 17.12.)
  "bez_uvoda": false,                      # true za jednu živu izjavu (bez kartice uvoda)
  "isecci": [
    {"video": "a.mp4", "od": 12.0, "do": 34.5,             # sekunde u fajlu
     "ime": "Aleksandar Čupić", "funkcija": "predsednik Narodne skupštine",
     "tema": "BUDŽET 2027", "izvor": "Narodna skupština / YouTube",
     "titl": [{"a": 12.0, "b": 18.2, "t": "..."}, ...]}   # vremena u fajlu; ili "tekst": "..." (raspodela po rečima)
  ]
}
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brend as B  # noqa: E402

FPS = B.VIDEO["fps"]
TAMNO = 150  # alfa teget sloja preko zamućene pozadine (0..255)


# ---------- raspored po formatu ----------
STILOVI = ("reels", "zamucen", "teget", "traka")  # 17.12. Daniel bira; "traka" = prvi izgled (snimak u traci po sredini)
VID_TOP = 260  # 9:16 stilovi do vrha: oštar snimak od ove visine, iznad njega isti kadar zamućen ili teget


def raspored(fmt, stil="traka"):
    if fmt == "9x16":
        F = B.FORMATI["reel"]
        return dict(F, kod="9x16", stil=stil, vid_dno=1240 if stil == "reels" else 1110, logo=62, vid_y=478, vid_h_max=1000, ime_y=1140, titl_y=1282,
                    titl_f=44, titl_lh=58, titl_w=F["SAFE_RIGHT"] - F["MX"], ime_f=44, fun_f=28,
                    tema_y=F["SAFE_TOP"] + 132, kredit_y=None)
    F = B.FORMATI["siroko"]
    return dict(F, kod="16x9", stil=stil, logo=40, vid_y=0, vid_h_max=1080, ime_y=752, titl_y=884,
                titl_f=46, titl_lh=60, titl_w=1920 - 2 * F["MX"], ime_f=40, fun_f=26,
                tema_y=F["SAFE_TOP"] + 4, kredit_y=None)


def probe(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height:stream_side_data=rotation", "-of", "json", path])
    s = json.loads(out)["streams"][0]
    w, h = s["width"], s["height"]
    rot = 0
    for sd in s.get("side_data_list", []) or []:
        rot = abs(int(sd.get("rotation", 0) or 0))
    return (h, w) if rot in (90, 270) else (w, h)


# ---------- slojevi (PNG) ----------
def glass(img, box, alpha=170, radius=18):
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(ov).rounded_rectangle(box, radius, fill=B.INK + (alpha,))
    img.alpha_composite(ov)


def sloj_ui(R, sp, isecak, i, n):
    """Zaglavlje, tema, ime i funkcija, izvor, podnožje sa brojačem. Providan PNG preko videa."""
    W, H, MX = R["W"], R["H"], R["MX"]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    vert = R["kod"] == "9x16"
    if not vert:  # 16:9: blago zatamnjenje gore i dole da se tekst čita preko punog kadra
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        for y in range(0, 300):
            od.line([(0, y), (W, y)], fill=B.INK + (int(200 * (1 - y / 300) ** 1.2),))
        for y in range(640, H):
            od.line([(0, y), (W, y)], fill=B.INK + (int(215 * ((y - 640) / (H - 640)) ** 1.1),))
        img.alpha_composite(ov)
        d = ImageDraw.Draw(img)
    gore = vert and R["stil"] != "traka"
    if gore:  # snimak do vrha: zatamnjenje iza zaglavlja i prelaz snimka u donji deo
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        dno = R["vid_dno"]
        if R["stil"] == "teget":
            for y in range(VID_TOP, VID_TOP + 160):
                od.line([(0, y), (W, y)], fill=B.NAVY + (int(255 * (1 - (y - VID_TOP) / 160) ** 1.2),))
        else:
            for y in range(0, VID_TOP + 80):
                od.line([(0, y), (W, y)], fill=B.INK + (int(150 * (1 - y / (VID_TOP + 80))),))
        if R["stil"] == "reels":
            for y in range(940, dno):
                od.line([(0, y), (W, y)], fill=B.INK + (int(240 * (y - 940) / (dno - 940)),))
            for y in range(dno, dno + 50):
                od.line([(0, y), (W, y)], fill=B.INK + (int(240 + 15 * (y - dno) / 50),))
        else:
            for y in range(900, dno):
                od.line([(0, y), (W, y)], fill=B.NAVY + (int(255 * (y - 900) / (dno - 900)),))
        img.alpha_composite(ov)
        d = ImageDraw.Draw(img)
    y0 = R["SAFE_TOP"]
    B.logotip(d, MX, y0, R["logo"])
    B.tracked(d, (MX + int(R["logo"] * 0.42), y0 + int(R["logo"] * 1.22)), sp["datum"], B.SEMI(24 if vert else 20), B.WHITE if gore else B.STEEL, 1.6)
    # rubrika + brojač desno gore
    rub = sp.get("rubrika", "IZJAVE DANA") + (f"  {i}/{n}" if n > 1 else "")
    f = B.SEMI(26 if vert else 22)
    lw = B.tracked_w(d, rub, f, 2.4)
    x1 = W - MX
    B.tracked(d, (x1 - lw, y0 + 14), rub, f, B.WHITE, 2.4)
    # tema (nadnaslov) kao crveni čip
    tema = (isecak.get("tema") or "").upper()
    if tema:
        f2 = B.SEMI(26 if vert else 22)
        tw = B.tracked_w(d, tema, f2, 2.0)
        ty = (1080 if gore else R["tema_y"]) if vert else y0 + int(R["logo"] * 1.22) + 40
        d.rectangle([MX, ty, MX + tw + 32, ty + 42], fill=B.RED)
        B.tracked(d, (MX + 16, ty + 7), tema, f2, B.WHITE, 2.0)
    # ime i funkcija
    yb = R["ime_y"]
    maxw = (R["SAFE_RIGHT"] - MX - 40) if vert else 1100
    fi, ff = B.DISP(R["ime_f"]), B.MED(R["fun_f"])
    ime, fun = isecak["ime"], isecak.get("funkcija", "")
    while d.textlength(fun, font=ff) > maxw and ff.size > 20:
        ff = B.MED(ff.size - 1)
    while d.textlength(ime, font=fi) > maxw and fi.size > 28:
        fi = B.DISP(fi.size - 1)
    sirina = max(d.textlength(ime, font=fi), d.textlength(fun, font=ff)) + 60
    glass(img, (MX - 12, yb, (W - MX + 12) if vert else MX + sirina + 24, yb + 112), alpha=165)
    d = ImageDraw.Draw(img)
    d.rectangle([MX + 8, yb + 22, MX + 14, yb + 90], fill=B.RED)
    d.text((MX + 34, yb + 12), ime, font=fi, fill=B.WHITE)
    d.text((MX + 34, yb + 66), fun, font=ff, fill=B.STEEL)
    # izvor (zvaničan nalog) iznad trake sa imenom, desno poravnato
    if isecak.get("izvor"):
        s = ("IZVOR: " + isecak["izvor"]).upper()
        fk = B.MED(21)
        kw = B.tracked_w(d, s, fk, 1.2)
        if gore:  # u redu sa čipom teme, desno; smanji ako ne staje
            x_min = (MX + B.tracked_w(d, tema, B.SEMI(26), 2.0) + 32 + 24) if tema else MX
            fk = B.MED(21)
            while B.tracked_w(d, s, fk, 1.2) > R["SAFE_RIGHT"] - x_min and fk.size > 15:
                fk = B.MED(fk.size - 1)
            if B.tracked_w(d, s, fk, 1.2) > R["SAFE_RIGHT"] - x_min:
                s = s.split(" / ")[0]
            kw = B.tracked_w(d, s, fk, 1.2)
            B.tracked(d, (R["SAFE_RIGHT"] - kw, 1080 + (42 - fk.size) // 2), s, fk, B.KREDIT, 1.2)
        elif vert:
            B.tracked(d, (R["SAFE_RIGHT"] - kw, yb - 30), s, fk, B.KREDIT, 1.2)
        else:  # 16:9: ispod rubrike gore desno, na tamnom prelazu
            B.tracked(d, (W - MX - kw, y0 + 56), s, fk, B.KREDIT, 1.2)
    # podnožje (samo 9:16): linija napretka + adresa
    if vert:
        y = R["SAFE_BOT"]
        d.line([(MX, y), (W - MX, y)], fill=B.LINE, width=3)
        d.rectangle([MX, y - 1, MX + int((W - 2 * MX) * i / n), y + 2], fill=B.WHITE)
        d.text((MX, y + 20), "prestonica.rs", font=B.MED(28), fill=B.STEEL)
    return img


def titl_png(R, tekst):
    W, H = R["W"], R["H"]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = B.SEMI(R["titl_f"])
    redovi = B.wrap(d, tekst, f, R["titl_w"])[: B.TITL_REDOVA]
    y = R["titl_y"]
    vert = R["kod"] == "9x16"
    sen = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sen)
    for j, r in enumerate(redovi):
        x = R["MX"] if vert else (W - d.textlength(r, font=f)) / 2
        sd.text((x + 2, y + j * R["titl_lh"] + 3), r, font=f, fill=(0, 0, 0, 190))
    img.alpha_composite(sen.filter(ImageFilter.GaussianBlur(4)))
    d = ImageDraw.Draw(img)
    for j, r in enumerate(redovi):
        x = R["MX"] if vert else (W - d.textlength(r, font=f)) / 2
        d.text((x, y + j * R["titl_lh"]), r, font=f, fill=B.WHITE)
    return img


def delovi_titla(R, isecak):
    """[(a, b, tekst)] u vremenu isečka (0 = početak), svaki komad najviše dva reda."""
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    f = B.SEMI(R["titl_f"])
    t0, t1 = isecak["od"], isecak["do"]
    seg = isecak.get("titl") or [{"a": t0, "b": t1, "t": isecak.get("tekst", "")}]
    out = []
    for s in seg:
        a, b = max(t0, s["a"]), min(t1, s["b"])
        if b <= a or not s["t"].strip():
            continue
        redovi = B.wrap(d, s["t"].strip(), f, R["titl_w"])
        komadi = [" ".join(redovi[k:k + 2]) for k in range(0, len(redovi), 2)]
        if len(komadi) > 1:  # podeli po rečima ravnomerno, da nijedan komad ne bude jedna-dve reči
            sve = s["t"].strip().split()
            m = len(komadi)
            vel = -(-len(sve) // m)
            komadi = [" ".join(sve[k:k + vel]) for k in range(0, len(sve), vel)]
        reci = [len(k.split()) for k in komadi]
        uk = sum(reci)
        x = a
        for k, r in zip(komadi, reci):
            dx = (b - a) * r / uk
            out.append((x - t0, x - t0 + dx, k))
            x += dx
    return out


def sloj_tint(R):
    img = Image.new("RGBA", (R["W"], R["H"]), B.NAVY + (TAMNO,))
    if R["kod"] == "9x16" and R["stil"] in ("reels", "zamucen"):  # gore se vidi isti kadar zamućen, bez teget sloja
        ImageDraw.Draw(img).rectangle([0, 0, R["W"], R["vid_dno"]], fill=(0, 0, 0, 0))
    elif R["kod"] == "9x16" and R["stil"] == "teget":
        img = Image.new("RGBA", (R["W"], R["H"]), B.NAVY + (255,))
    return img


def maska_vrha(w, h, top=90):
    m = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(m)
    for y in range(top):
        d.line([(0, y), (w, y)], fill=int(255 * (y / top) ** 1.3))
    return m


# ---------- kartice uvoda i kraja ----------
def kartica_uvod(R, sp, n):
    W, H, MX = R["W"], R["H"], R["MX"]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    vert = R["kod"] == "9x16"
    y0 = R["SAFE_TOP"]
    B.logotip(d, MX, y0, R["logo"])
    B.tracked(d, (MX + int(R["logo"] * 0.42), y0 + int(R["logo"] * 1.22)), sp["datum"], B.SEMI(24 if vert else 20), B.STEEL, 1.6)
    rub = sp.get("rubrika", "IZJAVE DANA")
    f = B.DISPX(112 if vert else 120)
    maxw = (W - 2 * MX)
    redovi = B.wrap(d, rub, f, maxw)
    while len(redovi) > 2 and f.size > 60:
        f = B.DISPX(f.size - 6)
        redovi = B.wrap(d, rub, f, maxw)
    yc = 760 if vert else 360
    d.rectangle([MX, yc - 60, MX + 120, yc - 50], fill=B.RED)
    for j, r in enumerate(redovi):
        d.text((MX, yc + j * int(f.size * 1.05)), r, font=f, fill=B.WHITE)
    yy = yc + len(redovi) * int(f.size * 1.05) + 30
    pod = sp.get("uvod") or f"{n} izjava koje su obeležile dan"
    fp = B.MED(40 if vert else 40)
    for j, r in enumerate(B.wrap(d, pod, fp, (R["SAFE_RIGHT"] - MX) if vert else 1300)):
        d.text((MX, yy + j * 52), r, font=fp, fill=B.STEEL)
    return img


def kartica_kraj(R, sp):
    W, H, MX = R["W"], R["H"], R["MX"]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    vert = R["kod"] == "9x16"
    y0 = R["SAFE_TOP"]
    B.logotip(d, MX, y0, R["logo"])
    k = sp.get("kraj", {})
    yc = 800 if vert else 380
    f1 = B.SEMI(30 if vert else 28)
    B.tracked(d, (MX, yc), (k.get("poziv") or "Ceo pregled dana").upper(), f1, B.STEEL, 2.4)
    fu = B.DISPX(96 if vert else 110)
    url = k.get("url") or "prestonica.rs"
    while d.textlength(url, font=fu) > (W - 2 * MX) and fu.size > 40:
        fu = B.DISPX(fu.size - 4)
    d.text((MX, yc + 56), url, font=fu, fill=B.WHITE)
    yb = yc + 56 + int(fu.size * 1.3)
    bw = 520 if vert else 560
    d.rounded_rectangle([MX, yb, MX + bw, yb + 96], 48, fill=B.RED)
    t = k.get("dugme") or "Pročitaj na portalu"
    fb = B.SEMI(36)
    d.text((MX + (bw - d.textlength(t, font=fb)) / 2, yb + 26), t, font=fb, fill=B.WHITE)
    d.text((MX, yb + 140), k.get("prati") or "Prati Prestonicu: Instagram, YouTube, X", font=B.MED(30), fill=B.STEEL)
    return img


# ---------- ffmpeg ----------
def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.stderr.write(r.stderr[-3000:])
        raise SystemExit(f"ffmpeg greška: {' '.join(cmd[:6])}...")


def kodek(dur=None):
    V = B.VIDEO
    a = ["-c:v", V["vcodec"], "-preset", V["preset"], "-crf", str(V["crf"]), "-profile:v", V["profil"],
         "-pix_fmt", V["pix_fmt"], "-r", str(FPS), "-c:a", V["acodec"], "-ar", str(V["ar"]), "-ac", "2", "-b:a", V["ab"]]
    return a + (["-t", f"{dur:.3f}"] if dur else [])


def bg_filter(R):
    W, H = R["W"], R["H"]
    q = 4  # zamućenje na četvrtini veličine (brzo), pa nazad
    return (f"scale={W // q}:{H // q}:force_original_aspect_ratio=increase,crop={W // q}:{H // q},"
            f"boxblur=10:2,scale={W}:{H},setsar=1")


def filtri_pozadine(R, sw, sh, fx=0.5):
    W, H = R["W"], R["H"]
    bg = f"[0:v]fps={FPS},split=2[a][b];[a]{bg_filter(R)}[bg];"
    if R["kod"] == "9x16" and R["stil"] != "traka":
        fh = R["vid_dno"] - VID_TOP
        if sw / sh >= W / fh:  # širi: popuni visinu, kadriraj po govorniku (fx)
            fg = (f"[b]scale=-2:{fh},crop={W}:{fh}:'max(0,min(iw-{W},iw*{fx:.3f}-{W // 2}))':0,setsar=1,"
                  f"format=rgba[fgc];[fgc][mask]alphamerge[fg];")
        else:  # uspravan: popuni širinu, gornji deo kadra (lice)
            fg = (f"[b]scale={W}:-2,crop={W}:{fh}:0:'(ih-{fh})*0.3',setsar=1,format=rgba[fgc];[fgc][mask]alphamerge[fg];")
        return bg + fg, VID_TOP
    if sw / sh >= W / H:  # širi od izlaza: cela širina, ništa se ne seče
        fh = int(round(W * sh / sw / 2) * 2)
        fg = f"[b]scale={W}:{fh},setsar=1[fg];"
    else:  # uži (uspravan): cela visina dostupne zone
        fh = R["vid_h_max"]
        fg = f"[b]scale=-2:{fh},setsar=1[fg];"
    if R["kod"] == "9x16":
        y = R["vid_y"] if fh <= 640 else max(R["SAFE_TOP"] - 40, (H - fh) // 2 - 120)
    else:
        y = (H - fh) // 2
    return bg + fg, y


def render_isecak(R, sp, isecak, i, n, tmp, out):
    sw, sh = probe(isecak["video"])
    t0, t1 = float(isecak["od"]), float(isecak["do"])
    dur = t1 - t0
    ui = os.path.join(tmp, f"ui_{R['kod']}_{i}.png"); sloj_ui(R, sp, isecak, i, n).save(ui)
    ti = os.path.join(tmp, f"tint_{R['kod']}.png"); sloj_tint(R).save(ti)
    delovi = delovi_titla(R, isecak)
    ulazi = ["-ss", f"{t0:.3f}", "-t", f"{dur:.3f}", "-i", isecak["video"], "-i", ti, "-i", ui]
    for k, (_, _, tx) in enumerate(delovi):
        p = os.path.join(tmp, f"t_{R['kod']}_{i}_{k}.png"); titl_png(R, tx).save(p)
        ulazi += ["-i", p]
    pre, vy = filtri_pozadine(R, sw, sh, float(isecak.get("fx", 0.5)))
    if "[mask]" in pre:
        mp = os.path.join(tmp, f"maska_{R['stil']}.png")
        maska_vrha(R["W"], R["vid_dno"] - VID_TOP, 160 if R["stil"] == "teget" else 90).save(mp)
        ulazi += ["-loop", "1", "-t", f"{dur:.3f}", "-i", mp]
        pre = pre.replace("[mask]", f"[{sum(1 for a in ulazi if a == '-i') - 1}:v]")
    fc = pre + "[bg][1:v]overlay=0:0[s1];[s1][fg]overlay=(W-w)/2:" + str(vy) + "[s2];[s2][2:v]overlay=0:0[s3]"
    last = "s3"
    for k, (a, b, _) in enumerate(delovi):
        fc += f";[{last}][{k + 3}:v]overlay=0:0:enable='between(t,{a:.2f},{b:.2f})'[u{k}]"
        last = f"u{k}"
    nb = "0x0d1730"
    fc += f";[{last}]fade=t=in:st=0:d=0.25:color={nb},fade=t=out:st={max(0, dur - 0.25):.2f}:d=0.25:color={nb},format=yuv420p[v]"
    fc += f";[0:a]aresample=48000,afade=t=in:d=0.15,afade=t=out:st={max(0, dur - 0.3):.2f}:d=0.3,loudnorm=I=-16:TP=-2:LRA=9[au]"
    run(["ffmpeg", "-loglevel", "error", "-y"] + ulazi + ["-filter_complex", fc, "-map", "[v]", "-map", "[au]"] + kodek(dur) + [out])


def render_kartica(R, png_karta, izvor, t, dur, tmp, out, zvuk="whoosh"):
    """Kartica preko zamućenog kadra iz izvora (isti izgled kao isečci)."""
    ti = os.path.join(tmp, f"tint_{R['kod']}.png")
    if not os.path.exists(ti):
        sloj_tint(R).save(ti)
    fc = (f"[0:v]fps={FPS},{bg_filter(R)}[bg];[bg][1:v]overlay=0:0[s1];[s1][2:v]overlay=0:0,"
          f"fade=t=in:st=0:d=0.3:color=0x0d1730,fade=t=out:st={dur - 0.3:.2f}:d=0.3:color=0x0d1730,format=yuv420p[v]")
    # zvuk: kratak "whoosh" (filtriran šum) pa tišina; bez muzike (autorska prava)
    if zvuk == "whoosh":
        fa = (f"anoisesrc=d={dur:.2f}:c=pink:a=0.35:r=48000,highpass=f=300,lowpass=f=3200,"
              f"afade=t=in:d=0.25,afade=t=out:st=0.35:d=0.5,volume=0.5,aformat=channel_layouts=stereo[au]")
    else:
        fa = f"anullsrc=r=48000:cl=stereo,atrim=0:{dur:.2f}[au]"
    run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t:.3f}", "-t", f"{dur:.3f}", "-i", izvor, "-i", ti, "-i", png_karta,
         "-filter_complex", fc + ";" + fa, "-map", "[v]", "-map", "[au]"] + kodek(dur) + [out])


def spoji(delovi, out, tmp):
    lst = os.path.join(tmp, os.path.basename(out) + ".txt")
    with open(lst, "w") as f:
        for p in delovi:
            f.write(f"file '{p}'\n")
    run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-af", B.VIDEO["loudnorm"]]
        + kodek() + ["-movflags", "+faststart", out])


def main(spec_path):
    sp = json.load(open(spec_path))
    izl = sp.get("izlaz") or os.path.dirname(os.path.abspath(spec_path))
    os.makedirs(izl, exist_ok=True)
    isecci = sp["isecci"]
    n = len(isecci)
    for x in isecci:
        if not x.get("izvor"):
            raise SystemExit("Svaki isečak mora imati 'izvor' (zvaničan nalog). Snimci TV kuća su zabranjeni.")
        if x["do"] - x["od"] > 60:
            raise SystemExit(f"Isečak {x['ime']} je duži od 60 s; izjava dana ide 12-35 s.")
    tmp = tempfile.mkdtemp(prefix="izjave_")
    rezultat = {}
    for fmt in sp.get("formati", ["9x16", "16x9"]):
        R = raspored(fmt, sp.get("stil", "traka"))
        delovi = []
        if not sp.get("bez_uvoda"):  # živa izjava: odmah govornik (prvi kadar je hook)
            p = os.path.join(tmp, f"uvod_{fmt}.png"); kartica_uvod(R, sp, n).save(p)
            o = os.path.join(tmp, f"0_uvod_{fmt}.mp4")
            render_kartica(R, p, isecci[0]["video"], isecci[0]["od"], 2.4, tmp, o); delovi.append(o)
        for i, x in enumerate(isecci, 1):
            o = os.path.join(tmp, f"{i}_{fmt}.mp4")
            render_isecak(R, sp, x, i, n, tmp, o); delovi.append(o)
            print(f"{fmt} isečak {i}/{n} gotov", flush=True)
        p = os.path.join(tmp, f"kraj_{fmt}.png"); kartica_kraj(R, sp).save(p)
        o = os.path.join(tmp, f"9_kraj_{fmt}.mp4")
        render_kartica(R, p, isecci[-1]["video"], isecci[-1]["od"], 3.2, tmp, o, zvuk="tisina"); delovi.append(o)
        out = os.path.join(izl, f"izjave-{fmt}.mp4")
        spoji(delovi, out, tmp)
        rezultat[fmt] = out
        print(out, flush=True)
    json.dump(rezultat, open(os.path.join(izl, "rezultat.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
