"""IZJAVE DANA / NAJBOLJE IZ SKUPŠTINE: dnevni video od pravih isečaka (Daniel 16.12.2026).

Jedan spec -> dva fajla istog dizajna:
  izjave-9x16.mp4   1080x1920  Instagram rils + YouTube Short (+ stori sa linkom)
  izjave-16x9.mp4   1920x1080  YouTube video, X (Grok Bot), portal

Pravila ugrađena u šablon:
- Snimak se NIKAD ne seče: ceo kadar (16:9 preko cele širine, uspravan preko cele visine) stoji na
  "širokoj pozadini" = isti snimak zamućen i zatamnjen preko celog ekrana (Daniel: "da mu da široko pozadinu").
- Brend iz brend.py (boje, Inter, logotip, MX 150 / SAFE_RIGHT 870 u 9:16, safe zone IG i YouTube).
- Titl dva reda (PRAVILA-VIZUAL 3), ime i funkcija govornika, "IZVOR: <zvaničan nalog>" u kadru.
- Zvuk: original govornika sa stišanim šumom (zvuk.py, 29.12.2026; reči se ne menjaju), svaki isečak izjednačen pa ceo video loudnorm -14 LUFS (IG/YT standard).

Upotreba: python3 izjave_dana.py spec.json
spec = {
  "rubrika": "IZJAVE DANA",                 # ili "NAJBOLJE IZ SKUPŠTINE", "SRBIJA DANAS"
  "datum": "SREDA, 16. DECEMBAR 2026.",
  "uvod": "Pet izjava koje su obeležile dan",
  "kraj": {"poziv": "Ceo pregled dana", "url": "prestonica.rs"},
  "izlaz": "/putanja/folder",
  "formati": ["9x16", "16x9"],             # opciono
  "stil": "vest",                          # 21.12. Daniel: 9:16 je UVEK "vest" (format vesti); stil se ne bira
  "bez_uvoda": false,                      # true za jednu živu izjavu (bez kartice uvoda)
  "dva_ugla": {"tema": "SNS POSLE PORAZA",  # DVA UGLA (Daniel 19.12.2026): tačno 2 isečka, ista tema, dve strane.
               "pitanje": "Ko je u pravu?",  # Umesto kartice uvoda: 2,2 s podeljen ekran (oba lica živo + tema),
               "poziv": "Napiši u komentaru.",  # umesto kraja: oba lica, citati i pitanje. Isečak dobija "citat"
               "sutra": "Sutra u 19:00, nova tema."},  # (do 32 znaka, reči govornika) za karticu kraja.
  "isecci": [
    {"video": "a.mp4", "od": 12.0, "do": 34.5,             # sekunde u fajlu
     "ime": "Aleksandar Čupić", "funkcija": "predsednik Narodne skupštine",
     "tema": "BUDŽET 2027", "izvor": "Narodna skupština / YouTube",
     "titl": [{"a": 12.0, "b": 18.2, "t": "..."}, ...],   # vremena u fajlu; ili "tekst": "..." (raspodela po rečima)
     "naslov": "Gde je otišlo 379 miliona?",   # 9:16 vest: kratak citat govornika kao naslov (njegove reči)
     "kratko": "NPS",                         # 9:16 vest: stranka/funkcija kratko uz ime (inače funkcija)
     "video_lice": "a-lice.mp4",              # opciono, DVA UGLA: čist isečak lica za uvodnu i završnu karticu; ISTA vremena kao "video"
     "ocisti_zvuk": true,                     # opciono: false kad su skandiranje, aplauz ili buka deo vesti
     "dno": 765, "fokus": [0.65, 0.29]}       # opciono: traka kanala od y px u izvoru; ručno lice (0..1)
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
TAMNO = 215  # alfa teget sloja preko zamućene pozadine (0..255); 17.12. bilo 150, boja snimka probijala (Daniel: mora tamnoplavo)


# ---------- raspored po formatu ----------
STILOVI = ("vest", "reels", "zamucen", "teget", "traka")  # 21.12.: samo "vest" u upotrebi (ostali ostaju radi arhive)
VEST_IMG_H = 1240  # visina oštrog snimka u 9:16 "vest" (isto kao IMG_H u prestonica_v4.py)  # 17.12. Daniel bira; "traka" = prvi izgled (snimak u traci po sredini)
VID_TOP = 260  # 9:16 stilovi do vrha: oštar snimak od ove visine, iznad njega isti kadar zamućen ili teget


def raspored(fmt, stil="vest"):
    if fmt == "9x16":
        stil = "vest"  # 21.12.2026 Daniel: sve žive izjave i Video dana u 9:16 ISTI format kao vesti; stari stilovi se ne koriste
        F = B.FORMATI["reel"]
        return dict(F, kod="9x16", stil=stil, vid_dno=1240 if stil == "reels" else 1110, logo=62, vid_y=478, vid_h_max=1000, ime_y=1140, titl_y=1282,
                    titl_f=44, titl_lh=58, titl_w=F["SAFE_RIGHT"] - F["MX"], ime_f=44, fun_f=28,
                    tema_y=F["SAFE_TOP"] + 132, kredit_y=None) if stil != "vest" else dict(
                    F, kod="9x16", stil="vest", vid_dno=VEST_IMG_H, logo=62, vid_y=0, vid_h_max=VEST_IMG_H, ime_y=870,
                    titl_y=1290, titl_f=42, titl_lh=56, titl_w=F["SAFE_RIGHT"] - F["MX"], ime_f=44, fun_f=28,
                    tema_y=F["SAFE_TOP"] + 132, kredit_y=800)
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
            for y in range(dno, dno + 50):  # prelaz u pun teget donji deo (sloj_tint)
                od.line([(0, y), (W, y)], fill=B.INK + (int(240 * (1 - (y - dno) / 50)),))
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
                s = s.split(" / ")[0].split(", ")[0]
            if B.tracked_w(d, s, fk, 1.2) > R["SAFE_RIGHT"] - x_min:  # i dalje ne staje: ispod čipa
                fk = B.MED(19)
                kw = B.tracked_w(d, s, fk, 1.2)
                B.tracked(d, (MX, 1080 + 52), s, fk, B.KREDIT, 1.2)
                s = None
            if s:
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


TAMNA_REC = (255, 255, 255, 105)  # reč koja još nije izgovorena (živi titl)


ZUTA = (255, 209, 102)  # tekuća reč (ista kao rils v2): žuta podloga, teget slova


def titl_traka(R, tekst, tekuca):
    """Živi titl reč po reč (Daniel 17.12.): izgovorene reči bele, TEKUĆA reč na žutoj podlozi, buduće prigušene.
    tekuca = indeks reči koja se upravo izgovara (-1 pre prve, len posle poslednje)."""
    W = R["W"]
    PAD = 20
    h = R["titl_lh"] * B.TITL_REDOVA + 2 * PAD
    img = Image.new("RGBA", (W, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = B.SEMI(R["titl_f"])
    RAZ = 6  # dodatni razmak između reči da žuta podloga ne dodiruje susede
    redovi = B.wrap(d, tekst, f, R["titl_w"] - 9 * RAZ)[: B.TITL_REDOVA]
    vert = R["kod"] == "9x16"
    sen = Image.new("RGBA", (W, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sen)
    mesta = []  # (rec, x, y) sa istim razmakom za senku i tekst
    for j, r in enumerate(redovi):
        reci = r.split()
        sir = sum(d.textlength(w + " ", font=f) + RAZ for w in reci) - d.textlength(" ", font=f) - RAZ
        x = R["MX"] if vert else (W - sir) / 2
        y = PAD + j * R["titl_lh"]
        for w in reci:
            mesta.append((w, x, y))
            sd.text((x + 2, y + 3), w, font=f, fill=(0, 0, 0, 190))
            x += d.textlength(w + " ", font=f) + RAZ
    img.alpha_composite(sen.filter(ImageFilter.GaussianBlur(4)))
    d = ImageDraw.Draw(img)
    for k, (w, x, y) in enumerate(mesta):
        if k == tekuca:
            ww = d.textlength(w, font=f)
            bb = d.textbbox((x, y), w, font=f)
            d.rounded_rectangle([x - 6, bb[1] - 7, x + ww + 6, bb[3] + 8], 9, fill=ZUTA)
            d.text((x, y), w, font=f, fill=B.NAVY)
        else:
            d.text((x, y), w, font=f, fill=B.WHITE if k < tekuca else TAMNA_REC)
    return img, PAD


def sekvenca_titla(R, delovi, dur, folder):
    """PNG niz (30 fps) živog titla za ceo isečak; isti kadrovi se ne crtaju ponovo (hardlink)."""
    os.makedirs(folder, exist_ok=True)
    keš, prazan, pad = {}, None, 20
    n = int(round(dur * FPS))
    for fr in range(n):
        t = fr / FPS
        stanje = None
        for ci, (a, b, tx, rr) in enumerate(delovi):
            if a - 0.15 <= t < b:
                tek = -1 if rr else 10 ** 6  # bez vremena reči (prevod): ceo komad belo, bez žute reči
                for q, (_, wa, wb) in enumerate(rr):
                    if t >= wa - 0.04:
                        tek = q
                if rr and t > rr[-1][2] + 0.15:
                    tek = len(rr)  # sve izgovoreno: sve belo
                stanje = (ci, tek)
                break
        cilj = os.path.join(folder, f"{fr:05d}.png")
        if stanje is None:
            if prazan is None:
                prazan = os.path.join(folder, "prazan.png")
                Image.new("RGBA", (R["W"], R["titl_lh"] * B.TITL_REDOVA + 2 * pad), (0, 0, 0, 0)).save(prazan)
            os.link(prazan, cilj)
            continue
        if stanje not in keš:
            img, pad = titl_traka(R, delovi[stanje[0]][2], stanje[1])
            keš[stanje] = os.path.join(folder, f"s{stanje[0]}_{stanje[1] + 1}.png")
            img.save(keš[stanje])
        os.link(keš[stanje], cilj)
    return os.path.join(folder, "%05d.png"), pad


_MODEL = None


def _norm(w):
    import unicodedata
    w = unicodedata.normalize("NFKD", w.lower())
    return "".join(c for c in w if c.isalnum())


def vremena_iz_zvuka(video, t0, t1):
    """Reči sa tačnim vremenom iz zvuka (faster-whisper, word_timestamps), u vremenu isečka. [] ako nema modela."""
    global _MODEL
    try:
        from faster_whisper import WhisperModel
    except Exception:
        sys.stderr.write("UPOZORENJE: faster-whisper nije instaliran (pip install faster-whisper), titl ide po slovima\n")
        return []
    if _MODEL is None:
        _MODEL = WhisperModel(os.environ.get("TITL_MODEL", "small"), device="cpu", compute_type="int8")
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i", video,
                          "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], check=True, capture_output=True).stdout
    audio = np.frombuffer(raw, dtype=np.float32)  # niz umesto fajla: ne zavisi od verzije PyAV
    segs, _ = _MODEL.transcribe(audio, language="sr", word_timestamps=True, vad_filter=False, beam_size=1)
    return [(w.word.strip(), w.start, w.end) for sg in segs for w in (sg.words or []) if w.word.strip()]


def poravnaj(reci, izgovor, a, b):
    """Svakoj reči titla da (početak, kraj): iz izgovora kad se poklope, inače između suseda / srazmerno slovima."""
    import difflib
    n = len(reci)
    t = [None] * n
    if izgovor:
        A = [_norm(w) for w in reci]
        Bz = [_norm(w[0]) for w in izgovor]
        sm = difflib.SequenceMatcher(None, A, Bz, autojunk=False)
        for blk in sm.get_matching_blocks():
            for k in range(blk.size):
                t[blk.a + k] = (izgovor[blk.b + k][1], izgovor[blk.b + k][2])
        for i in range(n):  # približno: reč koja se razlikuje u jednom slovu
            if t[i] is None:
                best = None
                for z in izgovor:
                    r = difflib.SequenceMatcher(None, A[i], _norm(z[0])).ratio()
                    if r > 0.75 and (best is None or r > best[0]):
                        best = (r, z)
                if best and (i == 0 or t[i - 1] is None or best[1][1] >= t[i - 1][0]):
                    t[i] = (best[1][1], best[1][2])
    # popuni rupe linearno između poznatih (ili a..b)
    duz = [len(w) + 2 for w in reci]
    i = 0
    while i < n:
        if t[i] is not None:
            i += 1
            continue
        j = i
        while j < n and t[j] is None:
            j += 1
        lo = t[i - 1][1] if i > 0 else a
        hi = t[j][0] if j < n else b
        if hi <= lo:
            hi = lo + 0.25 * (j - i)
        uk = sum(duz[i:j])
        x = lo
        for k in range(i, j):
            dx = (hi - lo) * duz[k] / uk
            t[k] = (x, x + dx)
            x += dx
        i = j
    for k in range(1, n):  # monotono
        if t[k][0] < t[k - 1][0]:
            t[k] = (t[k - 1][0] + 0.05, max(t[k][1], t[k - 1][0] + 0.1))
    return t


def delovi_titla(R, isecak):
    """Komadi titla (najviše dva reda), svaki sa rečima i tačnim vremenom svake reči (0 = početak isečka).
    [(a, b, tekst, [(rec, od, do), ...])]"""
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    f = B.SEMI(R["titl_f"])
    t0, t1 = isecak["od"], isecak["do"]
    seg = isecak.get("titl") or [{"a": t0, "b": t1, "t": isecak.get("tekst", "")}]
    if "_izgovor" not in isecak:
        # "prevod": true (izjava na stranom jeziku, titl je prevod): reči ne mogu da prate govornika, pa nema žute reči
        isecak["_izgovor"] = vremena_iz_zvuka(isecak["video"], t0, t1) if not (os.environ.get("TITL_BEZ_ZVUKA") or isecak.get("prevod")) else []
    izg = isecak["_izgovor"]
    out = []
    for s in seg:
        a, b = max(t0, s["a"]) - t0, min(t1, s["b"]) - t0
        if b <= a or not s["t"].strip():
            continue
        sve = s["t"].strip().split()
        blizu = [z for z in izg if z[2] >= a - 1.5 and z[1] <= b + 1.5]
        vr = poravnaj(sve, blizu, a, b)
        redovi = B.wrap(d, s["t"].strip(), f, R["titl_w"])
        m = max(1, -(-len(redovi) // 2))
        vel = -(-len(sve) // m)
        for k in range(0, len(sve), vel):
            rr = [(sve[q], vr[q][0], vr[q][1]) for q in range(k, min(len(sve), k + vel))]
            out.append((rr[0][1], rr[-1][2], " ".join(w for w, _, _ in rr), [] if isecak.get("prevod") else rr))
    # komad ostaje dok ne počne sledeći (najviše 0,6 s posle poslednje reči)
    res = []
    for i, (a, b, tx, rr) in enumerate(out):
        nb = out[i + 1][0] if i + 1 < len(out) else b + 0.6
        res.append((a, max(b, min(nb, b + 0.6)), tx, rr))
    return res


def sloj_tint(R):
    img = Image.new("RGBA", (R["W"], R["H"]), B.NAVY + (TAMNO,))
    d = ImageDraw.Draw(img)
    if R["kod"] == "9x16" and R["stil"] in ("reels", "zamucen"):  # gore se vidi isti kadar zamućen, bez teget sloja
        d.rectangle([0, 0, R["W"], R["vid_dno"]], fill=(0, 0, 0, 0))
    elif R["kod"] == "9x16" and R["stil"] == "teget":
        img = Image.new("RGBA", (R["W"], R["H"]), B.NAVY + (255,))
        d = ImageDraw.Draw(img)
    if R["kod"] == "9x16":  # 17.12. Daniel: donji deo UVEK pun tamnoplavi #0D1730, bez boje snimka ispod
        dno = R["vid_dno"] if R["stil"] != "traka" else R["ime_y"] - 40
        for y in range(max(0, dno - 160), dno):  # mek prelaz (vidi se na karticama uvoda i kraja)
            a = TAMNO + int((255 - TAMNO) * (y - (dno - 160)) / 160)
            if img.getpixel((0, y))[3] < a:
                d.line([(0, y), (R["W"], y)], fill=B.NAVY + (a,))
        d.rectangle([0, dno, R["W"], R["H"]], fill=B.NAVY + (255,))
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


# ---------- DVA UGLA (Daniel 19.12.2026) ----------
def _kadar_sa_lica(video, t, w, h, fokus_y=0.42, lice_max=0.5):
    """(ulaz, izlaz) -> ffmpeg lanac koji daje w x h sa licem govornika celim (glava + gornji deo tela).
    Kad bi lice pri popunjavanju bilo preveliko (tesan snimak telefonom), snimak se umanji tako da lice bude
    oko lice_max visine, a ivice popuni isti snimak zamućen (ništa se ne seče, Daniel 17.12.)."""
    import io
    import kadar as K
    sw, sh = probe(video)
    s = max(w / sw, h / sh)
    g, im = None, None
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1", "-f", "image2pipe",
                        "-vcodec", "png", "-"], capture_output=True)
    if r.stdout:
        im = Image.open(io.BytesIO(r.stdout))
        g = K._glavna(K.lica(im))
    if g:
        k = sw / im.width
        fh = g[4] * k
        if fh * s > lice_max * h:
            s = lice_max * h / fh
        cx, cy = (g[0] + g[2]) / 2 * k * s, (g[1] + g[3]) / 2 * k * s
    W2, H2 = int(round(sw * s / 2) * 2), int(round(sh * s / 2) * 2)
    if not g:
        cx, cy = W2 / 2, None
    spusti = cy is not None and H2 >= h and cy - min(max(cy - fokus_y * h, 0), H2 - h) < (fokus_y - 0.08) * h
    if W2 >= w and H2 >= h and not spusti:
        ox = min(max(cx - w / 2, 0), W2 - w)
        oy = min(max((cy - fokus_y * h) if cy is not None else (H2 - h) * 0.2, 0), H2 - h)
        return lambda i, o: f"[{i}]scale={W2}:{H2},crop={w}:{h}:{int(ox)}:{int(oy)},setsar=1[{o}]"
    px = int(min(max(w / 2 - cx, w - W2), 0)) if W2 >= w else int(w / 2 - cx)
    py = int(fokus_y * h - cy) if cy is not None else int((h - H2) / 2)
    px = max(min(px, 0), w - W2) if W2 >= w else px
    py = min(max(py, h - H2), int(0.25 * h)) if spusti else (max(min(py, 0), h - H2) if H2 >= h else py)
    q = 4
    return lambda i, o: (f"[{i}]split[{o}a][{o}b];[{o}a]scale={w // q}:{h // q}:force_original_aspect_ratio=increase,"
                         f"crop={w // q}:{h // q},scale={w}:{h},setsar=1,drawbox=x=0:y=0:w={w}:h={h}:color=0x0D1730:t=fill[{o}g];"
                         f"[{o}b]scale={W2}:{H2},setsar=1[{o}f];[{o}g][{o}f]overlay={px}:{py}[{o}]")


def _still(video, t, w, h, tmp, ime):
    import kadar as K
    p = os.path.join(tmp, f"still_{ime}.png")
    run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1", p])
    return K.uokviri(Image.open(p), w, h, fokus_y=0.40, lice_h=0.30)


def _cip(d, cx, cy, tekst, f, pad=34):
    tw = d.textlength(tekst, font=f)
    bb = d.textbbox((0, 0), tekst, font=f)
    hh = bb[3] - bb[1]
    d.rounded_rectangle([cx - tw / 2 - pad, cy - hh / 2 - 22, cx + tw / 2 + pad, cy + hh / 2 + 22], 999, fill=B.RED)
    d.text((cx - tw / 2, cy - hh / 2 - bb[1]), tekst, font=f, fill=B.WHITE)


def sloj_dva_otvaranje(R, sp, a, b):
    W, H, MX = R["W"], R["H"], R["MX"]
    vert = R["kod"] == "9x16"
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    if True:
        for y in range(0, 300):  # zaglavlje čitljivo preko snimka
            od.line([(0, y), (W, y)], fill=B.INK + (int(170 * (1 - y / 300)),))
    img.alpha_composite(ov)
    d = ImageDraw.Draw(img)
    rub = sp.get("rubrika") or "DVA UGLA"
    f = B.SEMI(26 if vert else 22)
    if vert:  # manji logotip u uglu, iznad glave gornjeg govornika (lice je spušteno na 56% polovine)
        B.logotip(d, MX, R["SAFE_TOP"] - 20, 44)
        B.tracked(d, (R["SAFE_RIGHT"] - B.tracked_w(d, rub, f, 2.4), R["SAFE_TOP"] - 12), rub, f, B.WHITE, 2.4)
    else:
        y0 = R["SAFE_TOP"]
        B.logotip(d, MX, y0, R["logo"])
        B.tracked(d, (W - MX - B.tracked_w(d, rub, f, 2.4), y0 + 14), rub, f, B.WHITE, 2.4)
    tema = (sp["dva_ugla"].get("tema") or "").upper()
    fi, ff = B.DISP(40 if vert else 36), B.MED(24 if vert else 22)

    def ploca(x, y, isecak, maxw):
        ime, fun = isecak["ime"], isecak.get("funkcija", "")
        fi2, ff2 = fi, ff
        while d.textlength(ime, font=fi2) > maxw - 60 and fi2.size > 26:
            fi2 = B.DISP(fi2.size - 1)
        while d.textlength(fun, font=ff2) > maxw - 60 and ff2.size > 18:
            ff2 = B.MED(ff2.size - 1)
        sir = max(d.textlength(ime, font=fi2), d.textlength(fun, font=ff2)) + 64
        glass(img, (x, y, x + sir, y + 100), alpha=190, radius=16)
        d.rectangle([x + 16, y + 20, x + 22, y + 80], fill=B.RED)
        d.text((x + 40, y + 12), ime, font=fi2, fill=B.WHITE)
        d.text((x + 40, y + 62), fun, font=ff2, fill=B.KREDIT)

    if vert:
        h2 = H // 2
        ploca(MX - 12, h2 - 150, a, R["SAFE_RIGHT"] - MX + 24)
        ploca(MX - 12, h2 + 48, b, R["SAFE_RIGHT"] - MX + 24)
        d = ImageDraw.Draw(img)
        d.rectangle([0, h2 - 4, W, h2 + 4], fill=B.RED)
        if tema:
            fc = B.DISPX(46)
            while d.textlength(tema, font=fc) > R["SAFE_RIGHT"] - MX - 60 and fc.size > 28:
                fc = B.DISPX(fc.size - 2)
            _cip(d, W / 2, h2, tema, fc)
    else:
        w2 = W // 2
        ploca(MX - 12, R["SAFE_BOT"] - 130, a, w2 - MX - 40)
        ploca(w2 + 48, R["SAFE_BOT"] - 130, b, w2 - MX - 40)
        d = ImageDraw.Draw(img)
        d.rectangle([w2 - 4, 0, w2 + 4, H], fill=B.RED)
        if tema:
            _cip(d, w2, H // 2, tema, B.DISPX(48))
    return img


def render_dva_otvaranje(R, sp, a, b, tmp, out, dur=2.2):
    W, H = R["W"], R["H"]
    vert = R["kod"] == "9x16"
    a, b = dict(a, video=a.get("video_lice") or a["video"]), dict(b, video=b.get("video_lice") or b["video"])
    hw, hh = (W, H // 2) if vert else (W // 2, H)
    # 9:16: gornje lice niže (iznad je logotip), donje niže od ploče sa imenom koja stoji odmah ispod crte
    ka = _kadar_sa_lica(a["video"], a["od"] + 1.0, hw, hh, 0.56 if vert else 0.40)
    kb = _kadar_sa_lica(b["video"], b["od"] + 1.0, hw, hh, 0.42 if vert else 0.40)
    ui = os.path.join(tmp, f"dva_ui_{R['kod']}.png")
    sloj_dva_otvaranje(R, sp, a, b).save(ui)
    poz = f"0:{hh}" if vert else f"{hw}:0"
    fc = (f"color=c=0x0d1730:s={W}x{H}:r={FPS}:d={dur:.2f}[c];"
          f"[0:v]fps={FPS}[ia];[1:v]fps={FPS}[ib];{ka('ia', 'va')};{kb('ib', 'vb')};"
          f"[c][va]overlay=0:0:shortest=1[s1];[s1][vb]overlay={poz}:shortest=1[s2];[s2][2:v]overlay=0:0,"
          f"fade=t=out:st={dur - 0.25:.2f}:d=0.25:color=0x0d1730,format=yuv420p[v];"
          f"anoisesrc=d={dur:.2f}:c=pink:a=0.35:r=48000,highpass=f=300,lowpass=f=3200,"
          f"afade=t=in:d=0.2,afade=t=out:st=0.3:d=0.5,volume=0.5,aformat=channel_layouts=stereo[au]")
    run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{a['od']:.3f}", "-t", f"{dur:.3f}", "-i", a["video"],
         "-ss", f"{b['od']:.3f}", "-t", f"{dur:.3f}", "-i", b["video"], "-i", ui,
         "-filter_complex", fc, "-map", "[v]", "-map", "[au]"] + kodek(dur) + [out])


def kartica_dva_kraj(R, sp, a, b, tmp):
    W, H, MX = R["W"], R["H"], R["MX"]
    vert = R["kod"] == "9x16"
    du = sp["dva_ugla"]
    img = Image.new("RGBA", (W, H), B.NAVY + (255,))
    d = ImageDraw.Draw(img)
    B.logotip(d, MX, R["SAFE_TOP"], R["logo"])
    if vert:
        tw, th, gap = (W - 2 * MX - 24) // 2, 540, 24
        x0, ty = MX, R["SAFE_TOP"] + 150
        cx_tekst, y_pit = W / 2, ty + th + 140
    else:
        tw, th, gap = 380, 500, 24
        x0, ty = MX + 40, (H - th) // 2 - 30
        cx_tekst, y_pit = x0 + 2 * tw + gap + (W - MX - (x0 + 2 * tw + gap)) / 2, H // 2 - 120
    fq = B.SEMI(30 if vert else 28)
    for k, x in enumerate((a, b)):
        st = _still(x.get("video_lice") or x["video"], x["od"] + 1.0, tw, th, tmp, f"{R['kod']}_{k}")
        m = Image.new("L", (tw, th), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, tw - 1, th - 1], 28, fill=255)
        xx = x0 + k * (tw + gap)
        img.paste(st, (xx, ty), m)
        c = x.get("citat")
        if c:
            redovi = B.wrap(d, "„" + c.strip("„“\"") + "“", fq, tw - 10)[:2]
            for j, r in enumerate(redovi):
                d.text((xx + (tw - d.textlength(r, font=fq)) / 2, ty + th + 22 + j * 40), r, font=fq, fill=B.WHITE)
    fp = B.DISPX(92 if vert else 84)
    pit = du.get("pitanje") or "Ko je u pravu?"
    maxp = (W - 2 * MX) if vert else (W - MX - (x0 + 2 * tw + gap) - 60)
    while d.textlength(pit, font=fp) > maxp and fp.size > 50:
        fp = B.DISPX(fp.size - 4)
    d.text((cx_tekst - d.textlength(pit, font=fp) / 2, y_pit), pit, font=fp, fill=B.WHITE)
    fz = B.MED(40 if vert else 36)
    poz = du.get("poziv") or "Napiši u komentaru."
    d.text((cx_tekst - d.textlength(poz, font=fz) / 2, y_pit + fp.size + 34), poz, font=fz, fill=B.KREDIT)
    yl = y_pit + fp.size + 34 + 90
    d.rectangle([cx_tekst - 44, yl, cx_tekst + 44, yl + 5], fill=B.RED)
    fs = B.MED(30)
    su = du.get("sutra") or "Sutra u 19:00, nova tema."
    d.text((cx_tekst - d.textlength(su, font=fs) / 2, yl + 36), su, font=fs, fill=B.STEEL)
    if vert:
        d.text((MX, R["SAFE_BOT"] + 20), "prestonica.rs", font=B.MED(28), fill=B.STEEL)
    return img


def render_dva_kraj(R, sp, a, b, tmp, out, dur=3.6):
    p = os.path.join(tmp, f"dva_kraj_{R['kod']}.png")
    kartica_dva_kraj(R, sp, a, b, tmp).convert("RGB").save(p)
    fc = (f"[0:v]fps={FPS},format=yuv420p,fade=t=in:st=0:d=0.3:color=0x0d1730[v];"
          f"anullsrc=r=48000:cl=stereo,atrim=0:{dur:.2f}[au]")
    run(["ffmpeg", "-loglevel", "error", "-y", "-loop", "1", "-t", f"{dur:.3f}", "-i", p,
         "-filter_complex", fc, "-map", "[v]", "-map", "[au]"] + kodek(dur) + [out])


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
    """21.12.2026 Daniel: blur nije potreban, nigde. Pozadina = pun teget (ranije zamućen isti snimak)."""
    W, H = R["W"], R["H"]
    return f"scale={W}:{H},setsar=1,drawbox=x=0:y=0:w={W}:h={H}:color=0x0D1730:t=fill"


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


def zvuk_isecka(isecak, t0, t1, tmp, i, ulazi):
    """Očišćen govor kao dodatni ulaz (Daniel 29.12.2026); "ocisti_zvuk": false u isečku zadržava originalan zvuk."""
    wav = os.path.join(tmp, f"zvuk_{i}.wav")
    if isecak.get("ocisti_zvuk", True) is False:
        return 0, []
    if not os.path.exists(wav):
        try:
            import zvuk
            wav = zvuk.ocisti(isecak["video"], t0, t1, tmp, f"zvuk_{i}")
        except Exception as e:
            print(f"zvuk: original ({e})", flush=True)
            wav = None
    if not wav:
        return 0, []
    return sum(1 for x in ulazi if x == "-i"), ["-i", wav]


def _render_isecak_stari(R, sp, isecak, i, n, tmp, out):
    sw, sh = probe(isecak["video"])
    t0, t1 = float(isecak["od"]), float(isecak["do"])
    dur = t1 - t0
    ui = os.path.join(tmp, f"ui_{R['kod']}_{i}.png"); sloj_ui(R, sp, isecak, i, n).save(ui)
    ti = os.path.join(tmp, f"tint_{R['kod']}.png"); sloj_tint(R).save(ti)
    delovi = delovi_titla(R, isecak)
    ulazi = ["-ss", f"{t0:.3f}", "-t", f"{dur:.3f}", "-i", isecak["video"], "-i", ti, "-i", ui]
    seq, pad = sekvenca_titla(R, delovi, dur, os.path.join(tmp, f"titl_{R['kod']}_{i}"))
    ulazi += ["-framerate", str(FPS), "-i", seq]
    pre, vy = filtri_pozadine(R, sw, sh, float(isecak.get("fx", 0.5)))
    if "[mask]" in pre:
        mp = os.path.join(tmp, f"maska_{R['stil']}.png")
        maska_vrha(R["W"], R["vid_dno"] - VID_TOP, 160 if R["stil"] == "teget" else 90).save(mp)
        ulazi += ["-loop", "1", "-t", f"{dur:.3f}", "-i", mp]
        pre = pre.replace("[mask]", f"[{sum(1 for a in ulazi if a == '-i') - 1}:v]")
    fc = pre + "[bg][1:v]overlay=0:0[s1];[s1][fg]overlay=(W-w)/2:" + str(vy) + "[s2];[s2][2:v]overlay=0:0[s3]"
    fc += f";[s3][3:v]overlay=0:{R['titl_y'] - pad}:eof_action=pass[u0]"
    last = "u0"
    nb = "0x0d1730"
    fc += f";[{last}]fade=t=in:st=0:d=0.25:color={nb},fade=t=out:st={max(0, dur - 0.25):.2f}:d=0.25:color={nb},format=yuv420p[v]"
    zi, zu = zvuk_isecka(isecak, t0, t1, tmp, i, ulazi)
    ulazi += zu
    fc += f";[{zi}:a]aresample=48000,afade=t=in:d=0.15,afade=t=out:st={max(0, dur - 0.3):.2f}:d=0.3,loudnorm=I=-16:TP=-2:LRA=9[au]"
    run(["ffmpeg", "-loglevel", "error", "-y"] + ulazi + ["-filter_complex", fc, "-map", "[v]", "-map", "[au]"] + kodek(dur) + [out])


# ---------- VEST stil 9:16 (Daniel 21.12.2026): živa izjava u istom formatu kao vesti ----------
# Snimak oštar od samog vrha do fade-a, isti prelaz i teget kao prestonica_v4.py (media_mask, base_bg, grade),
# BEZ ikakvog zamućenja i sa najmanjim mogućim uvećanjem (kvalitet je sve).
def vest_maska(W=1080):
    import numpy as np
    y = np.arange(VEST_IMG_H, dtype=np.float32)
    a = np.clip((y - 560) / (VEST_IMG_H - 560), 0, 1) ** 1.25
    top = np.clip(1 - y / 430, 0, 1) ** 1.6 * 0.82
    al = 255 - (np.maximum(a, top) * 255).astype(np.uint8)
    return Image.fromarray(np.repeat(al[:, None], W, axis=1))


def vest_pozadina(W, H):
    import numpy as np
    k = (np.arange(H, dtype=np.float32) / H)[:, None, None]
    a = np.array(B.NAVY, np.float32) * (1 - k) + np.array(B.INK, np.float32) * k
    return Image.fromarray(np.repeat(a, W, axis=1).astype(np.uint8))


def govornik(video, t, n=8, korak=0.25):
    """Lice koje GOVORI: od većih lica u kadru bira ono sa najviše pokreta u donjem delu lica (usta, brada)
    kroz ~2 s. Vraća (cx, cy) u pikselima izvora ili None. Kad je jedno lice, to je ono."""
    import io
    import numpy as np
    import kadar as K
    kadrovi = []
    for j in range(n):
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t + j * korak:.2f}", "-i", video, "-frames:v", "1",
                            "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
        if r.stdout:
            kadrovi.append(Image.open(io.BytesIO(r.stdout)).convert("L"))
    if not kadrovi:
        return None
    lc = K.lica(kadrovi[0].convert("RGB"))
    if not lc:
        return None
    hmax = lc[0][3]
    kand = [f for f in lc if f[3] >= 0.6 * hmax][:5]
    if len(kand) == 1 or len(kadrovi) < 3:
        x, y, w, h = kand[0]
        return x + w / 2, y + h / 2
    arr = [np.asarray(k, dtype=np.int16) for k in kadrovi]
    best, bs = None, -1.0
    for (x, y, w, h) in kand:
        x0, x1 = int(max(0, x + 0.15 * w)), int(x + 0.85 * w)
        y0, y1 = int(y + 0.55 * h), int(min(arr[0].shape[0], y + 1.05 * h))
        sc = float(np.mean([np.abs(arr[i + 1][y0:y1, x0:x1] - arr[i][y0:y1, x0:x1]).mean() for i in range(len(arr) - 1)]))
        if sc > bs:
            best, bs = (x + w / 2, y + h / 2), sc
    return best


def vest_kadar(isecak, sw, sh, W=1080):
    """Isečak iz originala za 1080 x VEST_IMG_H: lice govornika na ~sredini, bez dopune i bez blura.
    isecak: "fokus": [x, y] (0..1) ručno; "dno": px u izvoru gde počinje traka kanala (npr. Grad Beograd 765 na 1080)
    pa ona ne ulazi u kadar. Vraća (x, y, w, h, uvecanje, polozaj_lica)."""
    import io
    import kadar as K
    t = float(isecak["od"]) + float(isecak.get("kadar_t", 1.0))
    cx = cy = None
    if isecak.get("fokus"):
        cx, cy = isecak["fokus"][0] * sw, isecak["fokus"][1] * sh
    else:
        g = govornik(isecak["video"], t)
        if g:
            cx, cy = g
    dno = int(isecak.get("dno") or sh)
    win_h = min(dno, sw * VEST_IMG_H / W)
    if cy is None:
        cx, cy = float(isecak.get("fx", 0.5)) * sw, 0.42 * win_h
    top = min(max(cy - 0.5 * win_h, 0), dno - win_h)
    if (cy - top) / win_h > 0.58:  # govornik nisko u kadru: uže, najviše 1,9x, da lice ne bude ispod naslova
        win_h = max(VEST_IMG_H / 1.9, (dno - cy) / 0.42)
        top = min(max(cy - 0.5 * win_h, 0), dno - win_h)
    h = int(win_h) // 2 * 2
    w = int(round(h * W / VEST_IMG_H)) // 2 * 2
    x = int(min(max(cx - w / 2, 0), sw - w))
    return x, int(top), w, h, VEST_IMG_H / h, (cy - top) / h


def vest_fg(isecak, sw, sh, W=1080):
    x, y, w, h, s, poz = vest_kadar(isecak, sw, sh, W)
    print(f"  kadar {isecak['ime']}: isečak {w}x{h} od ({x},{y}), uvećanje {s:.2f}, lice na {poz:.2f}", flush=True)
    ostro = ",unsharp=5:5:0.45:5:5:0" if s > 1.15 else ""
    # boja kao grade() u prestonica_v4: manje zasićeno, malo kontrasta, senke ka tegetu
    return (f"[b]crop={w}:{h}:{x}:{y},scale={W}:{VEST_IMG_H}:flags=lanczos{ostro},setsar=1,"
            f"eq=saturation=0.78:contrast=1.08,colorlevels=romin=0.008:gomin=0.014:bomin=0.03,format=rgba[fgc];"
            f"[fgc][mask]alphamerge[fg];")


def _fit(d, text, maker, size, maxw, maxlines, minsize):
    f = maker(size)
    ls = B.wrap(d, text, f, maxw)
    while len(ls) > maxlines and size > minsize:
        size -= 4
        f = maker(size)
        ls = B.wrap(d, text, f, maxw)
    return f, ls[:maxlines]


def sloj_ui_vest(R, sp, isecak, i, n):
    """Zaglavlje, oznaka, tema, kredit, ime, citat i podnožje tačno po rasporedu vesti (prestonica_v4 hero).
    Vraća (PNG, y za živi titl)."""
    W, H, MX, SR = R["W"], R["H"], R["MX"], R["SAFE_RIGHT"]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    y0 = R["SAFE_TOP"]
    B.logotip(d, MX, y0, 62)
    B.tracked(d, (MX + 26, y0 + 76), sp["datum"], B.SEMI(24), B.STEEL, 1.6)
    rub = (sp.get("rubrika") or "ŽIVA IZJAVA").upper() + (f"  {i}/{n}" if n > 1 else "")
    f = B.SEMI(26)
    lw = B.tracked_w(d, rub, f, 2.4)
    x1 = W - MX
    x0 = x1 - lw - 36
    d.rounded_rectangle([x0, y0 + 74, x1, y0 + 114], 6, fill=B.RED)
    B.tracked(d, (x0 + 18, y0 + 80), rub, f, B.WHITE, 2.4)
    tema = (isecak.get("tema") or "").upper()
    if tema:
        tw2 = B.tracked_w(d, tema, f, 2.0)
        d.rounded_rectangle([MX, y0 + 132, MX + tw2 + 32, y0 + 174], 6, fill=(8, 14, 32))
        d.rectangle([MX, y0 + 132, MX + 5, y0 + 174], fill=B.RED)
        B.tracked(d, (MX + 18, y0 + 139), tema, f, B.WHITE, 2.0)
    if isecak.get("izvor"):  # kredit snimka desno iznad imena, kao "FOTO: ..." kod vesti
        s = ("SNIMAK: " + isecak["izvor"]).upper()
        size = 22
        while size > 17 and B.tracked_w(d, s, B.MED(size), 1.2) > SR - MX:
            size -= 1
        fk = B.MED(size)
        B.tracked(d, (max(MX, SR - B.tracked_w(d, s, fk, 1.2)), 800), s, fk, B.KREDIT, 1.2)
    y = 870
    ime = isecak["ime"].upper()
    kr = (isecak.get("kratko") or isecak.get("funkcija") or "").upper()
    size = 30
    while size > 22 and B.tracked_w(d, ime + " · " + kr, B.SEMI(size), 2.8) + 14 > SR - MX:
        size -= 1
    fi = B.SEMI(size)
    x = B.tracked(d, (MX, y), ime, fi, B.RED, 2.8)
    if kr:
        if B.tracked_w(d, ime + " · " + kr, fi, 2.8) + 14 <= SR - MX:
            B.tracked(d, (x + 14, y), "· " + kr, fi, B.STEEL, 2.8)
    d.rectangle([MX, y + 46, MX + 80, y + 50], fill=B.RED)
    y += 74
    nas = (isecak.get("naslov") or "").strip()
    if nas:
        if not nas.startswith("„"):
            nas = "„" + nas.strip("\"“”„") + "“"
        fn, ls = _fit(d, nas, B.DISP, 86, SR - MX, 3, 60)
        for ln in ls:
            d.text((MX, y), ln, font=fn, fill=B.WHITE)
            y += int(fn.size * 1.08)
    titl_y = y + 50
    yb = R["SAFE_BOT"]
    d.line([(MX, yb), (W - MX, yb)], fill=B.LINE, width=3)
    d.rectangle([MX, yb - 1, MX + int((W - 2 * MX) * i / max(1, n)), yb + 2], fill=B.WHITE)
    s = "Izvor: " + (isecak.get("izvor") or "prestonica.rs")
    fz = B.MED(28)
    while d.textlength(s, font=fz) > SR - MX and fz.size > 20:
        fz = B.MED(fz.size - 1)
    d.text((MX, yb + 20), s, font=fz, fill=B.STEEL)
    return img, titl_y


def render_isecak_vest(R, sp, isecak, i, n, tmp, out):
    sw, sh = probe(isecak["video"])
    t0, t1 = float(isecak["od"]), float(isecak["do"])
    dur = t1 - t0
    W, H = R["W"], R["H"]
    pz = os.path.join(tmp, "vest_pozadina.png")
    if not os.path.exists(pz):
        vest_pozadina(W, H).save(pz)
        vest_maska(W).save(os.path.join(tmp, "vest_maska.png"))
    ui_img, titl_y = sloj_ui_vest(R, sp, isecak, i, n)
    ui = os.path.join(tmp, f"ui_vest_{i}.png"); ui_img.save(ui)
    delovi = delovi_titla(R, isecak)
    seq, pad = sekvenca_titla(R, delovi, dur, os.path.join(tmp, f"titl_vest_{i}"))
    ulazi = ["-ss", f"{t0:.3f}", "-t", f"{dur:.3f}", "-i", isecak["video"],
             "-loop", "1", "-t", f"{dur:.3f}", "-i", pz, "-loop", "1", "-t", f"{dur:.3f}", "-i", os.path.join(tmp, "vest_maska.png"),
             "-i", ui, "-framerate", str(FPS), "-i", seq]
    fc = (f"[0:v]fps={FPS}[b];" + vest_fg(isecak, sw, sh, W).replace("[mask]", "[2:v]")
          + f"[1:v]fps={FPS},format=rgba[bg];[bg][fg]overlay=0:0[s1];[s1][3:v]overlay=0:0[s2];"
          + f"[s2][4:v]overlay=0:{titl_y - pad}:eof_action=pass[u0]")
    nb = "0x0d1730"
    fc += f";[u0]fade=t=in:st=0:d=0.25:color={nb},fade=t=out:st={max(0, dur - 0.25):.2f}:d=0.25:color={nb},format=yuv420p[v]"
    zi, zu = zvuk_isecka(isecak, t0, t1, tmp, i, ulazi)
    ulazi += zu
    fc += f";[{zi}:a]aresample=48000,afade=t=in:d=0.15,afade=t=out:st={max(0, dur - 0.3):.2f}:d=0.3,loudnorm=I=-16:TP=-2:LRA=9[au]"
    run(["ffmpeg", "-loglevel", "error", "-y"] + ulazi + ["-filter_complex", fc, "-map", "[v]", "-map", "[au]"] + kodek(dur) + [out])


def prazan_vrh(video, t):
    """True kad je iznad zaglavlja prazna teget traka umesto snimka (Daniel 28.12.2026: snimak kreće od same ivice)."""
    import numpy as np
    b = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1", "-vf",
                        "scale=1080:1920,crop=1080:180:0:60,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    if len(b) != 180 * 1080:
        return False
    x = np.frombuffer(b, np.uint8).reshape(180, 1080).astype(float)
    return bool(x.mean() < 30 and x.mean(0).std() < 1.0)


def render_isecak(R, sp, isecak, i, n, tmp, out):
    if R.get("stil") == "vest":
        render_isecak_vest(R, sp, isecak, i, n, tmp, out)
        if prazan_vrh(out, (float(isecak["do"]) - float(isecak["od"])) / 2):
            print("UPOZORENJE: prazna teget traka na vrhu. Snimak mora od same gornje ivice: uzmi ceo kadar po visini, "
                  "bez dodatog crnog vrha. Ako natpis tada pada na glavu, naslovna ide sa Adobe pozadinom: "
                  "instagram-zadatak/odeljci/ziva-izjava.md, NASLOVNA SA ADOBE POZADINOM.", flush=True)
        return
    return _render_isecak_stari(R, sp, isecak, i, n, tmp, out)


def render_kartica(R, png_karta, izvor, t, dur, tmp, out, zvuk="whoosh"):
    """Kartica preko zamućenog kadra iz izvora (isti izgled kao isečci)."""
    ti = os.path.join(tmp, f"tint_kartica_{R['kod']}.png")  # kartice uvek teget preko zamućenja, u svakom stilu
    if not os.path.exists(ti):
        sloj_tint(dict(R, stil="traka")).save(ti)
    if R.get("stil") == "vest":  # 9:16 vest: ista teget pozadina kao vesti (NAVY -> INK), bez snimka ispod
        pz = os.path.join(tmp, "vest_pozadina.png")
        if not os.path.exists(pz):
            vest_pozadina(R["W"], R["H"]).save(pz)
        izvor, t = pz, 0.0
        ti = os.path.join(tmp, "prazan_tint.png")
        Image.new("RGBA", (R["W"], R["H"]), (0, 0, 0, 0)).save(ti)
        ulaz = ["-loop", "1", "-t", f"{dur:.3f}", "-i", izvor]
    else:
        ulaz = ["-ss", f"{t:.3f}", "-t", f"{dur:.3f}", "-i", izvor]
    fc = (f"[0:v]fps={FPS},{bg_filter(R) if R.get('stil') != 'vest' else 'format=rgba'}[bg];[bg][1:v]overlay=0:0[s1];[s1][2:v]overlay=0:0,"
          f"fade=t=in:st=0:d=0.3:color=0x0d1730,fade=t=out:st={dur - 0.3:.2f}:d=0.3:color=0x0d1730,format=yuv420p[v]")
    # zvuk: kratak "whoosh" (filtriran šum) pa tišina; bez muzike (autorska prava)
    if zvuk == "whoosh":
        fa = (f"anoisesrc=d={dur:.2f}:c=pink:a=0.35:r=48000,highpass=f=300,lowpass=f=3200,"
              f"afade=t=in:d=0.25,afade=t=out:st=0.35:d=0.5,volume=0.5,aformat=channel_layouts=stereo[au]")
    else:
        fa = f"anullsrc=r=48000:cl=stereo,atrim=0:{dur:.2f}[au]"
    run(["ffmpeg", "-loglevel", "error", "-y"] + ulaz + ["-i", ti, "-i", png_karta,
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
    dva = sp.get("dva_ugla")
    if dva:
        if n != 2:
            raise SystemExit("DVA UGLA traži tačno 2 isečka (dve strane, ista tema).")
        sp.setdefault("rubrika", "DVA UGLA")
    tmp = tempfile.mkdtemp(prefix="izjave_")
    rezultat = {}
    for fmt in sp.get("formati", ["9x16", "16x9"]):
        R = raspored(fmt, sp.get("stil", "traka"))
        delovi = []
        if dva:  # prvi kadar = oba lica i tema (udica), bez kartice uvoda
            o = os.path.join(tmp, f"0_dva_{fmt}.mp4")
            render_dva_otvaranje(R, sp, isecci[0], isecci[1], tmp, o); delovi.append(o)
        elif not sp.get("bez_uvoda"):  # živa izjava: odmah govornik (prvi kadar je hook)
            p = os.path.join(tmp, f"uvod_{fmt}.png"); kartica_uvod(R, sp, n).save(p)
            o = os.path.join(tmp, f"0_uvod_{fmt}.mp4")
            render_kartica(R, p, isecci[0]["video"], isecci[0]["od"], 2.4, tmp, o); delovi.append(o)
        for i, x in enumerate(isecci, 1):
            o = os.path.join(tmp, f"{i}_{fmt}.mp4")
            render_isecak(R, sp, x, i, n, tmp, o); delovi.append(o)
            print(f"{fmt} isečak {i}/{n} gotov", flush=True)
        o = os.path.join(tmp, f"9_kraj_{fmt}.mp4")
        if dva:
            render_dva_kraj(R, sp, isecci[0], isecci[1], tmp, o); delovi.append(o)
        else:
            p = os.path.join(tmp, f"kraj_{fmt}.png"); kartica_kraj(R, sp).save(p)
            render_kartica(R, p, isecci[-1]["video"], isecci[-1]["od"], 3.2, tmp, o, zvuk="tisina"); delovi.append(o)
        out = os.path.join(izl, f"izjave-{fmt}.mp4")
        spoji(delovi, out, tmp)
        rezultat[fmt] = out
        print(out, flush=True)
    json.dump(rezultat, open(os.path.join(izl, "rezultat.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
