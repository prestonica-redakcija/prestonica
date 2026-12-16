#!/usr/bin/env python3
"""Kartica za YouTube objavu u zajednici (Posts) kanala @prestonica, 1080x1080.

Upotreba: python3 kartica.py spec.json izlaz.jpg  (ili iz koda: kartica.napravi(spec, izlaz))
spec.json:
{
  "kicker": "BARIČ · DAN 5",            # crvena traka iznad naslova, velika slova
  "naslov": "Požar ugašen, uzrok i dalje nepoznat",
  "brojevi": [["14", "poginulih"], ["1.700+", "povređenih"], ["352 mil.", "dinara pomoći"]],  # 0-3 stavke, opciono
  "foto": "/putanja/do/fotografije.jpg",  # OBAVEZNO prava fotografija (PRAVILA-VIZUAL.md), nikad samo tekst
  "fokus": [0.5, 0.5],                     # opciono: tačka fotografije koja mora ostati u kadru (0-1)
  "kredit": "Foto: Autor / Wikimedia Commons, CC BY-SA 4.0",
  "datum": "17. decembar 2026."            # opciono, inače današnji
}
Izgled: fotografija preko celog gornjeg dela (bez zamućenog okvira), tamnoplavi panel dole,
crveni akcenat i tačka kao u logotipu, isti fontovi kao Instagram kartice (Inter / Inter Display).
"""
import json, sys, datetime as dt
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W = H = 1080
NAVY = (13, 23, 48); INK = (6, 11, 26); WHITE = (255, 255, 255)
STEEL = (150, 168, 206); MUTED = (120, 136, 172); LINE = (40, 58, 102); RED = (214, 38, 56)
import os as _os
FI = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "fonts") + "/"   # Inter (SIL OFL), uz kod
FD = "/usr/share/fonts/truetype/dejavu/"
MESECI = ["januar", "februar", "mart", "april", "maj", "jun", "jul", "avgust", "septembar", "oktobar", "novembar", "decembar"]
MX = 72
FOTO_H = 660


def F(name, s):
    # na serveru (Debian paket fonts-inter) nema Inter Display: tada obični Inter iste debljine
    import os
    for kand in (name, name.replace("InterDisplay-", "Inter-"), FD + "DejaVuSans-Bold.ttf"):
        if os.path.exists(kand):
            return ImageFont.truetype(kand, s)
    return ImageFont.load_default()


DISPX = lambda s: F(FI + "InterDisplay-ExtraBold.otf", s)
DISP = lambda s: F(FI + "InterDisplay-Bold.otf", s)
SEMI = lambda s: F(FI + "Inter-SemiBold.otf", s)
MED = lambda s: F(FI + "Inter-Medium.otf", s)
REG = lambda s: F(FI + "Inter-Regular.otf", s)
WORDM = lambda s: F(FD + "DejaVuSerif-Bold.ttf", s)


def tracked(d, xy, text, font, fill, track=0.0):
    x, y = xy
    for c in text:
        d.text((x, y), c, font=font, fill=fill)
        x += d.textlength(c, font=font) + track
    return x


def tracked_w(d, text, font, track):
    return sum(d.textlength(c, font=font) for c in text) + track * max(0, len(text) - 1)


def wrap(d, text, font, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= maxw:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def cover(img, w, h, fokus=(0.5, 0.42)):
    iw, ih = img.size
    s = max(w / iw, h / ih)
    img = img.resize((max(w, round(iw * s)), max(h, round(ih * s))), Image.LANCZOS)
    iw, ih = img.size
    x = min(max(0, round(fokus[0] * iw - w / 2)), iw - w)
    y = min(max(0, round(fokus[1] * ih - h / 2)), ih - h)
    return img.crop((x, y, x + w, y + h))


def main():
    napravi(json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2])


def napravi(spec: dict, out: str) -> str:
    if not spec.get("foto"):
        raise ValueError("VIZUAL OBAVEZAN: kartica mora imati pravu fotografiju (foto)")
    img = Image.new("RGB", (W, H), NAVY)

    foto = Image.open(spec["foto"]).convert("RGB")
    ph = cover(foto, W, FOTO_H + 120, tuple(spec.get("fokus") or (0.5, 0.42)))
    img.paste(ph, (0, 0))
    # prelaz fotografije u panel i blago zatamnjenje vrha za logotip
    grad = Image.new("L", (1, FOTO_H + 120))
    for y in range(FOTO_H + 120):
        a = 0
        if y < 150:
            a = int(120 * (1 - y / 150))
        if y > FOTO_H - 220:
            a = max(a, int(255 * min(1, (y - (FOTO_H - 220)) / 300) ** 1.4))
        grad.putpixel((0, y), a)
    grad = grad.resize((W, FOTO_H + 120))
    img.paste(Image.new("RGB", (W, FOTO_H + 120), NAVY), (0, 0), grad)
    d = ImageDraw.Draw(img)

    # logotip gore levo
    wf = WORDM(40)
    x = tracked(d, (MX, 52), "PRESTONICA", wf, WHITE, 1.5)
    d.ellipse((x + 4, 52 + 30, x + 16, 52 + 42), fill=RED)

    # kredit fotografije, sitno, uz desnu ivicu fotografije
    if spec.get("kredit"):
        kf = REG(17)
        kw = d.textlength(spec["kredit"], font=kf)
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(ov).rounded_rectangle((W - MX - kw - 12, FOTO_H - 136, W - MX + 12, FOTO_H - 106), 6, fill=(6, 11, 26, 150))
        img.paste(ov, (0, 0), ov)
        d = ImageDraw.Draw(img)
        d.text((W - MX - kw, FOTO_H - 132), spec["kredit"], font=kf, fill=(215, 222, 240))

    # panel
    y = FOTO_H - 58
    kick = (spec.get("kicker") or "").upper()
    if kick:
        kfont = SEMI(24)
        kw = tracked_w(d, kick, kfont, 3)
        d.rectangle((MX, y, MX + kw + 28, y + 40), fill=RED)
        tracked(d, (MX + 14, y + 7), kick, kfont, WHITE, 3)
        y += 62

    naslov = spec["naslov"].strip()
    for size in (60, 56, 52, 48, 44):
        nf = DISPX(size)
        lines = wrap(d, naslov, nf, W - 2 * MX)
        if len(lines) <= 3:
            break
    lh = int(size * 1.12)
    for ln in lines[:3]:
        d.text((MX, y), ln, font=nf, fill=WHITE)
        y += lh
    y += 18

    brojevi = (spec.get("brojevi") or [])[:3]
    if brojevi:
        d.line((MX, y, W - MX, y), fill=LINE, width=2)
        y += 26
        colw = (W - 2 * MX) / len(brojevi)
        bf = DISP(54 if len(brojevi) == 3 else 60)
        lf = MED(22)
        for i, (br, opis) in enumerate(brojevi):
            cx = MX + i * colw
            if i:
                d.line((cx - 18, y + 6, cx - 18, y + 96), fill=LINE, width=2)
            d.text((cx, y), br, font=bf, fill=WHITE)
            d.text((cx, y + 70), opis, font=lf, fill=STEEL)
        y += 112

    # podnožje
    fy = H - 58
    d.line((MX, fy - 22, W - MX, fy - 22), fill=LINE, width=1)
    ff = SEMI(22)
    d.text((MX, fy - 6), "prestonica.rs", font=ff, fill=WHITE)
    now = dt.datetime.now(ZoneInfo("Europe/Belgrade"))
    datum = spec.get("datum") or f"{now.day}. {MESECI[now.month - 1]} {now.year}."
    dw = d.textlength(datum, font=REG(22))
    d.text((W - MX - dw, fy - 6), datum, font=REG(22), fill=MUTED)
    if y > fy - 34:
        print(f"UPOZORENJE: sadržaj prelazi u podnožje (y={y}); skrati naslov ili brojeve", file=sys.stderr)
    img.save(out, quality=90)
    return out


if __name__ == "__main__":
    main()
