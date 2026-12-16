"""PRESTONICA jedinstveni brend (Daniel 16.12.2026: "sve pod istom šablonom ... ni po šablonu, ni po simetriji,
ni po fontu, ni po ničemu ne sme da se vidi razlika").

Jedan izvor za boje, fontove, margine, safe zone i formate. Svaki novi šablon uvozi ovaj fajl; postojeći
(prestonica_v4.py, v4video.py, prestonica_kartice.py, yt_kartica.py, rils v2, TV) imaju iste vrednosti
upisane i proverava ih tools/redakcija/provera_brenda.py. Pravila sa obrazloženjem: docs/BREND.md.
"""
from __future__ import annotations

import os
from PIL import ImageFont

# ---- boje (RGB) ----
NAVY = (13, 23, 48)        # #0D1730 osnovna pozadina
INK = (6, 11, 26)          # najtamnija (prelaz, ploče)
WHITE = (255, 255, 255)
STEEL = (150, 168, 206)    # datum, funkcija, sekundarni tekst
MUTED = (120, 136, 172)    # tercijarni tekst
LINE = (40, 58, 102)       # linije, okviri
RED = (214, 38, 56)        # #D62638 akcenat: tačka u logotipu, nadnaslov, traka uz ime
HRONIKA = (56, 78, 134)    # akcenat za hroniku (umesto crvene)
KREDIT = (196, 204, 224)

# ---- fontovi: samo Inter / Inter Display + serifni logotip ----
FI = "/usr/share/fonts/opentype/inter/"
FD = "/usr/share/fonts/truetype/dejavu/"


def _f(putevi, s):
    for p in putevi:
        if os.path.exists(p):
            return ImageFont.truetype(p, s)
    return ImageFont.load_default()


DISPX = lambda s: _f([FI + "InterDisplay-ExtraBold.otf", FI + "Inter-ExtraBold.otf", FD + "DejaVuSans-Bold.ttf"], s)
DISP = lambda s: _f([FI + "InterDisplay-Bold.otf", FI + "Inter-Bold.otf", FD + "DejaVuSans-Bold.ttf"], s)
SEMI = lambda s: _f([FI + "Inter-SemiBold.otf", FD + "DejaVuSans-Bold.ttf"], s)
MED = lambda s: _f([FI + "Inter-Medium.otf", FD + "DejaVuSans.ttf"], s)
REG = lambda s: _f([FI + "Inter-Regular.otf", FD + "DejaVuSans.ttf"], s)
FONTOVI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")


def WORDM(s, tezina=b"ExtraBold"):
    """Logotip PRESTONICA: Playfair Display ExtraBold, isti kao TV i rils v2 (u PIL-u preko woff2)."""
    for d in (FONTOVI, "/mnt/project-files/redakcija-alati/fonts"):
        p = os.path.join(d, "PlayfairDisplay-latin.woff2")
        if os.path.exists(p):
            try:
                f = ImageFont.truetype(p, s)
                f.set_variation_by_name(tezina)
                return f
            except Exception:
                pass
    return _f([FD + "DejaVuSerif-Bold.ttf"], s)

# ---- formati: (širina, visina) i zone. Sve mere u px izlaza. ----
# reel/story/short: Instagram i YouTube prekrivaju gore ~220 px, dole ~420 px, desno ikone ispod y 1120;
# iPhone odseca ~98 px sa strane (Daniel 9.12.). Mreža profila prikazuje sredinu 3:4 (y 240..1680).
FORMATI = {
    "reel":    dict(W=1080, H=1920, MX=150, SAFE_TOP=262, SAFE_BOT=1480, SAFE_RIGHT=870, IKONE_Y=1120),
    "story":   dict(W=1080, H=1920, MX=150, SAFE_TOP=262, SAFE_BOT=1480, SAFE_RIGHT=870, IKONE_Y=1920),
    "feed45":  dict(W=1080, H=1350, MX=96, SAFE_TOP=72, SAFE_BOT=1278, SAFE_RIGHT=984, IKONE_Y=1350),
    "kvadrat": dict(W=1080, H=1080, MX=72, SAFE_TOP=52, SAFE_BOT=1028, SAFE_RIGHT=1008, IKONE_Y=1080),
    "siroko":  dict(W=1920, H=1080, MX=120, SAFE_TOP=72, SAFE_BOT=1008, SAFE_RIGHT=1800, IKONE_Y=1080),
    "og":      dict(W=1200, H=630, MX=64, SAFE_TOP=48, SAFE_BOT=582, SAFE_RIGHT=1136, IKONE_Y=630),
}

# Video: jedno podešavanje za sve mreže (IG Reels, YouTube Shorts, X, portal)
VIDEO = dict(fps=30, vcodec="libx264", crf=18, preset="medium", profil="high", pix_fmt="yuv420p",
             acodec="aac", ar=48000, ab="192k", loudnorm="loudnorm=I=-14:TP=-1.5:LRA=11")
# Titl: uvek dva reda, prvi ostaje dok se čita drugi (PRAVILA-VIZUAL 3)
TITL_REDOVA = 2


def tracked(d, xy, text, font, fill, track=0.0):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + track
    return x


def tracked_w(d, text, font, track):
    return sum(d.textlength(c, font=font) for c in text) + track * max(0, len(text) - 1)


def wrap(d, text, font, maxw):
    out, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= maxw:
            cur = t
        else:
            if cur:
                out.append(cur)
            cur = w
    if cur:
        out.append(cur)
    return out


def logotip(d, x, y, vel=62, boja=WHITE, akcenat=RED, traka=True):
    """PRESTONICA + crvena tačka (+ crvena traka levo), isto u svakom formatu. Vraća desnu ivicu."""
    f = WORDM(vel)
    if traka:
        d.rectangle([x, y + int(vel * 0.1), x + max(4, vel // 9), y + int(vel * 1.03)], fill=akcenat)
        x += int(vel * 0.39)
    d.text((x, y - int(vel * 0.1)), "PRESTONICA", font=f, fill=boja)
    tw = d.textlength("PRESTONICA", font=f)
    r = max(5, vel // 8)
    cx = x + tw + int(vel * 0.1) + r
    cy = y + int(vel * 0.77)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=akcenat)
    return cx + r
