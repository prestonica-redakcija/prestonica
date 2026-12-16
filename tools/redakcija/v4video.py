# PRESTONICA v4 - video varijanta (hero kadrovi sa pravim snimcima i njihovim zvukom), 12.12.2026.
# Isti dizajn kao prestonica_v4.py (zaglavlje, podnožje, hero, titl, kartica linka, dugme), plus:
#  beat["clip_audio"]=true: originalni zvuk snimka ide u miks (ispod glasa -14 dB, između rečenica pun)
#  beat["hold"]: sekundi više posle naracije (snimak diše sa svojim zvukom)
#  beat["ss"]: početak isečka u snimku
import sys, os, json, subprocess, shutil, wave, glob
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

def _ucitaj_kadar():
    # 16.12.2026 pametan kadar (kadar.py): lice se traži i kadrira, slika uvek pokriva ceo medijski sloj,
    # praznine (tesan portret, mala slika) popunjava ista fotografija zamućena. Daniel: "svuda cijelu sliku, ne iseckano".
    import importlib
    ovde = os.path.dirname(os.path.abspath(__file__))
    for d in (ovde, "/mnt/project-files/redakcija-alati", os.path.join(ovde, "..", "reels"), "/home/claude/tools"):
        if os.path.exists(os.path.join(d, "kadar.py")):
            sys.path.insert(0, os.path.abspath(d)); return importlib.import_module("kadar")
    sys.stderr.write("UPOZORENJE: kadar.py nije nađen, slike idu starim isecanjem po sredini\n"); return None
KADAR = _ucitaj_kadar()

W, H, FPS = 1080, 1920, 30
NAVY = (13, 23, 48); INK = (6, 11, 26); WHITE = (255, 255, 255)
STEEL = (150, 168, 206); MUTED = (104, 120, 158); LINE = (34, 50, 92)
SAFE_TOP, SAFE_BOT, SAFE_RIGHT, MX = 262, 1480, 870, 150  # brend.py "reel" (Daniel 9.12.: iPhone odseca ~98 px, ikone desno od x 870)
IMG_H = 1240
FI = "/usr/share/fonts/opentype/inter/"; FD = "/usr/share/fonts/truetype/dejavu/"
def _f(paths, s):
    for p in paths:
        if os.path.exists(p): return ImageFont.truetype(p, s)
    return ImageFont.load_default()
DISP = lambda s: _f([FI + "InterDisplay-Bold.otf", FD + "DejaVuSans-Bold.ttf"], s)
SEMI = lambda s: _f([FI + "Inter-SemiBold.otf", FD + "DejaVuSans-Bold.ttf"], s)
MED = lambda s: _f([FI + "Inter-Medium.otf", FD + "DejaVuSans.ttf"], s)
REG = lambda s: _f([FI + "Inter-Regular.otf", FD + "DejaVuSans.ttf"], s)
def WORDM(s):  # 17.12. jedinstveni brend: Playfair Display ExtraBold kao TV i rils v2 (brend.py)
    import os as _o
    for _d in ("/mnt/project-files/redakcija-alati/fonts", _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), "fonts")):
        _p = _o.path.join(_d, "PlayfairDisplay-latin.woff2")
        if _o.path.exists(_p):
            try:
                _f2 = ImageFont.truetype(_p, s); _f2.set_variation_by_name(b"ExtraBold"); return _f2
            except Exception: pass
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", s)

SPEC = json.load(open(sys.argv[1]))
ACC = (56, 78, 134) if SPEC.get("hronika") else (214, 38, 56)
DATUM = SPEC.get("datum", "SUBOTA, 12. DECEMBAR 2026.")

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(t): t = clamp(t); return 1 - pow(2, -10 * t) if t < 1 else 1.0
def eio(t): t = clamp(t); return 4*t*t*t if t < .5 else 1 - pow(-2*t + 2, 3) / 2
def tracked(d, xy, text, font, fill, track=0.0):
    x, y = xy
    for ch in text: d.text((x, y), ch, font=font, fill=fill); x += d.textlength(ch, font=font) + track
    return x
def tracked_w(d, text, font, track): return sum(d.textlength(c, font=font) for c in text) + track * max(0, len(text) - 1)
def wrap(d, text, font, maxw):
    out, cur = [], ""
    for w_ in text.split():
        t = (cur + " " + w_).strip()
        if d.textlength(t, font=font) <= maxw: cur = t
        else:
            if cur: out.append(cur)
            cur = w_
    if cur: out.append(cur)
    return out
def fit_lines(d, text, maker, size, maxw, maxlines, minsize):
    while size > minsize:
        f = maker(size); ls = wrap(d, text, f, maxw)
        if len(ls) <= maxlines: return f, ls
        size -= 4
    f = maker(minsize); return f, wrap(d, text, f, maxw)
def grade(arr):
    a = arr.astype(np.float32) / 255
    g = a.mean(axis=2, keepdims=True); a = g + (a - g) * 0.78
    lift = np.array([13, 23, 48], np.float32) / 255
    a = a * (1 - 0.16) + lift * 0.16 * (1 - g)
    a = np.clip((a - 0.5) * 1.08 + 0.5, 0, 1)
    return (a * 255).astype(np.uint8)
def cover(img, w, h, fx=0.5):
    # 16.12.2026: pametan kadar po licu (kadar.py); ručni fx (različit od 0.5) i dalje važi
    if KADAR and fx == 0.5: return KADAR.uokviri(img, w, h, fokus_y=0.47)
    return _cover_staro(img, w, h, fx)

def _cover_staro(img, w, h, fx=0.5):
    iw, ih = img.size; s = max(w / iw, h / ih)
    img = img.resize((int(iw * s + .5), int(ih * s + .5)), Image.LANCZOS)
    x = int((img.width - w) * fx); y = (img.height - h) // 3
    return img.crop((x, y, x + w, y + h))

class Media:
    def __init__(self, path, tmp, need_s, ss=0.0, fx=0.5):
        self.video = path.lower().endswith((".mp4", ".mov", ".webm"))
        if self.video:
            dd = os.path.join(tmp, "v_%s_%s" % (os.path.basename(path), ss)); os.makedirs(dd, exist_ok=True)
            cw, ch = W * 112 // 100, IMG_H * 112 // 100
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(ss), "-i", path, "-t", str(need_s + 1), "-vf",
                            (f"fps={FPS}," + KADAR.ffmpeg_isecak(cw, ch, KADAR.video_fokus_x(path, ss, min(need_s, 6.0)))) if (KADAR and fx == 0.5) else
                            f"fps={FPS},scale={cw}:{ch}:force_original_aspect_ratio=increase,crop={cw}:{ch}:(iw-{cw})*{fx}:(ih-{ch})/3",
                            "-q:v", "3", os.path.join(dd, "%05d.jpg")], check=True)
            self.frames = sorted(glob.glob(dd + "/*.jpg"))
        else:
            self.still = Image.fromarray(grade(np.asarray(cover(Image.open(path).convert("RGB"), W * 112 // 100, IMG_H * 112 // 100, fx))))
    def get(self, k, prog):
        if self.video:
            n = len(self.frames); i = min(k, n - 1) if SPEC.get("freeze_end", True) else k % n
            im = Image.fromarray(grade(np.asarray(Image.open(self.frames[i]).convert("RGB"))))
        else: im = self.still
        z = 1.0 + 0.07 * eio(prog)
        cw, ch = int(im.width / 1.04 / z), int(im.height / 1.04 / z)
        cx = (im.width - cw) // 2; cy = max(0, (im.height - ch) // 2 - int(16 * prog))
        return im.crop((cx, cy, cx + cw, cy + ch)).resize((W, IMG_H), Image.BILINEAR)

_G = None
def media_mask():
    global _G
    if _G is None:
        y = np.arange(IMG_H, dtype=np.float32)
        a = np.clip((y - 560) / (IMG_H - 560), 0, 1) ** 1.25
        top = np.clip(1 - y / 430, 0, 1) ** 1.6 * 0.82
        _G = Image.fromarray(np.repeat(((1 - np.maximum(a, top)) * 255).astype(np.uint8)[:, None], W, axis=1))
    return _G
_B = None
def base_bg():
    global _B
    if _B is None:
        k = (np.arange(H, dtype=np.float32) / H)[:, None, None]
        _B = Image.fromarray((np.array(NAVY) * (1 - k) + np.array(INK) * k).repeat(W, axis=1).astype(np.uint8))
    return _B

def header(d, rub):
    y0 = SAFE_TOP
    d.rectangle([MX, y0, MX + 7, y0 + 64], fill=ACC)
    d.text((MX + 24, y0 - 6), "PRESTONICA", font=WORDM(62), fill=WHITE)
    tw = d.textlength("PRESTONICA", font=WORDM(62))
    d.ellipse([MX + 24 + tw + 12, y0 + 42, MX + 24 + tw + 28, y0 + 58], fill=ACC)
    tracked(d, (MX + 26, y0 + 76), DATUM, SEMI(24), STEEL, 1.6)
    f = SEMI(26); lw = tracked_w(d, rub, f, 2.4); x1 = W - MX; x0 = x1 - lw - 36
    d.rounded_rectangle([x0, y0 + 74, x1, y0 + 114], 6, fill=ACC)
    tracked(d, (x0 + 18, y0 + 80), rub, f, WHITE, 2.4)
    if SPEC.get("traka"):                      # traka razvoja priče ispod zaglavlja
        f = SEMI(24); s = SPEC["traka"].upper(); w_ = tracked_w(d, s, f, 2.0)
        d.rounded_rectangle([MX, y0 + 132, MX + w_ + 32, y0 + 172], 6, fill=(8, 14, 32))
        d.ellipse([MX + 12, y0 + 146, MX + 24, y0 + 158], fill=(214, 38, 56))
        tracked(d, (MX + 34, y0 + 139), s, f, WHITE, 2.0)
def footer(d, fi, n, src):
    y = SAFE_BOT
    d.line([(MX, y), (W - MX, y)], fill=LINE, width=3)
    d.rectangle([MX, y - 1, MX + int((W - 2 * MX) * fi / max(1, n - 1)), y + 2], fill=WHITE)
    f = MED(28); s = src if src.lower().startswith("izvor") else "Izvori: " + src
    while d.textlength(s, font=f) > SAFE_RIGHT - MX and f.size > 20: f = MED(f.size - 1)
    d.text((MX, y + 20), s, font=f, fill=STEEL)
def kicker(d, x, y, text, a=1.0):
    c = tuple(int(v * a + NAVY[i] * (1 - a)) for i, v in enumerate(ACC if ACC != (56, 78, 134) else (150, 172, 226)))
    tracked(d, (x, y), text.upper(), SEMI(30), c, 2.8)
def glass(img, box, radius=28, blur=24, alpha=22):
    x0, y0, x1, y1 = [int(v) for v in box]
    region = img.crop((x0, y0, x1, y1)).filter(ImageFilter.GaussianBlur(blur))
    m = Image.new("L", (x1 - x0, y1 - y0), 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, x1 - x0 - 1, y1 - y0 - 1], radius, fill=255)
    img.paste(region, (x0, y0), m)
    ov = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
    ImageDraw.Draw(ov).rounded_rectangle([0, 0, x1 - x0 - 1, y1 - y0 - 1], radius, fill=(255, 255, 255, alpha), outline=(255, 255, 255, 46), width=2)
    img.paste(ov, (x0, y0), ov)
def subtitle(d, text, frac, y0=1290, maxlines=3):
    f = SEMI(42); lines = wrap(d, text, f, W - 2 * MX - 40)
    chunks = [lines[k:k + maxlines] for k in range(0, len(lines), maxlines)] or [[]]
    nw = [sum(len(l.split()) for l in c) for c in chunks]; tot = max(1, sum(nw))
    cur = frac * tot; acc = 0; ci = len(chunks) - 1
    for k, n in enumerate(nw):
        if cur < acc + n: ci = k; break
        acc += n
    lit = int(cur - acc + 0.999); k = 0
    for j, ln in enumerate(chunks[ci]):
        x = MX; y = y0 + j * 56
        for wd in ln.split():
            d.text((x, y), wd, font=f, fill=WHITE if k < lit else (98, 114, 152)); x += d.textlength(wd + " ", font=f); k += 1
def rise(t, delay=0.0, dur=0.55): e = ease((t - delay) / dur); return e, int((1 - e) * 34)
def fade_col(c, a, bg=NAVY): return tuple(int(c[i] * a + bg[i] * (1 - a)) for i in range(3))
def kredit_hero(d, kredit):
    s = kredit.upper(); maxw = SAFE_RIGHT - MX; size = 22
    while size > 17 and tracked_w(d, s, MED(size), 1.2) > maxw: size -= 1
    f = MED(size); w_ = tracked_w(d, s, f, 1.2)
    tracked(d, (max(MX, SAFE_RIGHT - w_), 800), s, f, (196, 204, 224), 1.2)
def draw_hero(img, b, lt, k, prog):
    if b.get("_prvi"): lt += 1.2
    img.paste(b["_m"].get(k, prog), (0, 0), media_mask())
    d = ImageDraw.Draw(img)
    if b.get("kredit"): kredit_hero(d, b["kredit"])
    y = 870
    if b.get("nadnaslov"):
        e, dy = rise(lt, 0.05); kicker(d, MX, y + dy, b["nadnaslov"], e)
        d.rectangle([MX, y + 46, MX + int(80 * e), y + 50], fill=ACC); y += 74
    f, ls = fit_lines(d, b.get("naslov", ""), DISP, 86, W - 2 * MX - 40, 3, 60)
    for i, ln in enumerate(ls):
        e, dy = rise(lt, 0.12 + 0.08 * i)
        d.text((MX, y + dy), ln, font=f, fill=fade_col(WHITE, e)); y += int(f.size * 1.08)
    return d
def cta_button(img, y0, e=1.0, bw=640, bh=120):
    x0 = (W - bw) // 2; a = int(255 * clamp(e))
    if a <= 0: return
    sh = Image.new("L", (W, H), 0); ImageDraw.Draw(sh).rounded_rectangle([x0, y0 + 16, x0 + bw, y0 + bh + 16], bh // 2, fill=int(170 * clamp(e)))
    img.paste((0, 0, 0), (0, 0), sh.filter(ImageFilter.GaussianBlur(22)))
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], bh // 2, fill=(250, 250, 252, a))
    r = 42; cx = x0 + 18 + r; cy = y0 + bh // 2
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=NAVY + (a,))
    pw = d.textlength("P", font=WORDM(52)); d.text((cx - pw / 2 - 5, cy - 33), "P", font=WORDM(52), fill=(255, 255, 255, a))
    d.ellipse([cx + pw / 2 - 3, cy + 11, cx + pw / 2 + 9, cy + 23], fill=ACC + (a,))
    ax = x0 + bw - 24 - 36
    d.ellipse([ax - 36, cy - 36, ax + 36, cy + 36], fill=ACC + (a,))
    d.line([(ax - 13, cy), (ax + 13, cy)], fill=(255, 255, 255, a), width=5)
    d.line([(ax + 2, cy - 12), (ax + 14, cy), (ax + 2, cy + 12)], fill=(255, 255, 255, a), width=5, joint="curve")
    t = "Pročitaj ceo tekst"; f = DISP(42); tw = d.textlength(t, font=f)
    lx = x0 + 18 + 2 * r; d.text((lx + ((ax - 36) - lx - tw) / 2, cy - 27), t, font=f, fill=NAVY + (a,))
    img.paste(ov, (0, 0), ov)
def story_band(img):
    cta_button(img, 1640); d = ImageDraw.Draw(img)
    s = "Dodirni dugme za ceo tekst na prestonica.rs" if SPEC.get("story_link") == "nalepnica" else "Ceo tekst: link u biografiji"
    f = MED(28); sw = d.textlength(s, font=f); d.text(((W - sw) / 2, 1782), s, font=f, fill=(196, 204, 224))
def link_card(img, lt, thumb):
    cl = SPEC.get("clanak") or {}; d = ImageDraw.Draw(img)
    e = ease(lt / .7); dy = int((1 - e) * 40)
    kicker(d, MX, 700 + dy, "Ceo tekst na portalu", e)
    d.rectangle([MX, 746 + dy, MX + int(80 * e), 750 + dy], fill=ACC)
    s2 = "Prati @prestonica.rs za vesti dana"; fw2 = d.textlength(s2, font=SEMI(34))
    d.text(((W - fw2) / 2, 1346), s2, font=SEMI(34), fill=fade_col(STEEL, ease((lt - .9) / .6)))
    e2 = ease((lt - .25) / .7); y0 = 780 + int((1 - e2) * 50)
    if e2 > 0:
        glass(img, (MX, y0, W - MX, y0 + 300), radius=30, alpha=int(26 * e2)); d = ImageDraw.Draw(img)
        th = 252; t = cover(thumb, th, th)
        m = Image.new("L", (th, th), 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, th - 1, th - 1], 20, fill=255)
        img.paste(t, (MX + 24, y0 + 24), m); d = ImageDraw.Draw(img); tx = MX + 24 + th + 28
        tracked(d, (tx, y0 + 34), "PRESTONICA.RS", SEMI(24), fade_col((150, 172, 226), e2, INK), 2.2)
        for i, ln in enumerate(wrap(d, cl.get("naslov") or "Ceo tekst na portalu", SEMI(36), W - MX - 24 - tx)[:3]):
            d.text((tx, y0 + 76 + i * 46), ln, font=SEMI(36), fill=fade_col(WHITE, e2, INK))
        url = (cl.get("url") or "https://prestonica.rs").replace("https://", ""); f3 = REG(26)
        while d.textlength(url, font=f3) > W - MX - 24 - tx and len(url) > 20: url = url[:-4] + "…" if not url.endswith("…") else url[:-5] + "…"
        d.text((tx, y0 + 242), url, font=f3, fill=fade_col(MUTED, e2, INK))
    e3 = ease((lt - .7) / .6)
    if e3 > 0:
        cta_button(img, 1116 + int((1 - e3) * 20), e3); d = ImageDraw.Draw(img)
        cta = "Komentariši i šaljemo ti link u poruci" if SPEC.get("cta") == "komentar" else "Ceo tekst: link u biografiji"
        f4 = SEMI(32); fw = d.textlength(cta, font=f4); d.text(((W - fw) / 2, 1272 + int((1 - e3) * 20)), cta, font=f4, fill=fade_col(WHITE, e3))
def dur(p): return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True).stdout.strip())
def load_wav(src, tmp, ss=0.0, t=None, SR=44100):
    wp = os.path.join(tmp, "w%d.wav" % abs(hash((src, ss))))
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", str(ss), "-i", src]
    if t: cmd += ["-t", str(t)]
    subprocess.run(cmd + ["-vn", "-ac", "1", "-ar", str(SR), wp], check=True)
    with wave.open(wp) as wf: return np.frombuffer(wf.readframes(wf.getnframes()), np.int16).astype(np.float32) / 32768

def main():
    beats = SPEC["beats"]; LEAD, TAIL, XF, OUTRO = 0.2, 0.45, 0.35, 3.4
    tmp = SPEC["out"] + "_tmp"; shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    t0 = 0.0
    for b in beats:
        b["adur"] = dur(b["audio"]); b["dur"] = max(3.2, LEAD + b["adur"] + TAIL) + float(b.get("hold", 0))
        b["t0"] = t0; t0 += b["dur"]
        b["_m"] = Media(b["media"], tmp, b["dur"], b.get("ss", 0.0), b.get("fx", 0.5))
    thumb = Image.open(SPEC.get("thumb") or beats[0]["media"]).convert("RGB") if (SPEC.get("thumb") or not beats[0]["media"].endswith(".mp4")) else beats[0]["_m"].get(0, 0)
    beats[0]["_prvi"] = True
    total = t0 + OUTRO; N = int(total * FPS)
    cov = None if SPEC.get("story") else os.path.splitext(SPEC["out"])[0] + "_cover.jpg"
    cov_fi = int(2.0 * FPS)
    print("trajanje", round(total, 1), "s")
    enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                            "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-crf", "17", "-preset", "veryfast", tmp + "/v.mp4"], stdin=subprocess.PIPE)
    prev_last = None; last_img = None; cur_bi = -1; switch_t = 0.0
    for fi in range(N):
        tt = fi / FPS; img = base_bg().copy()
        idx = [i for i, b in enumerate(beats) if b["t0"] <= tt < b["t0"] + b["dur"]]
        if idx:
            b = beats[idx[0]]; lt = tt - b["t0"]; prog = lt / b["dur"]
            d = draw_hero(img, b, lt, int(lt * FPS), prog)
            subtitle(d, b["text"], clamp((lt - LEAD) / max(.1, b["adur"] - 0.15)))
        else:
            link_card(img, tt - t0, thumb); d = ImageDraw.Draw(img)
        if SPEC.get("story") and idx: story_band(img); d = ImageDraw.Draw(img)
        header(d, SPEC["rubrika"]); footer(d, fi, N, beats[idx[0]].get("izvori", SPEC["izvori"]) if idx else SPEC["izvori"])
        bi = idx[0] if idx else len(beats)
        if bi != cur_bi: prev_last = last_img; cur_bi = bi; switch_t = tt
        cur = img
        if prev_last is not None and bi > 0 and tt - switch_t < XF: cur = Image.blend(prev_last, img, eio((tt - switch_t) / XF))
        last_img = img
        if cov and fi == cov_fi: cur.convert("RGB").save(cov, "JPEG", quality=93); print("naslovna", cov)
        enc.stdin.write(np.asarray(cur.convert("RGB")).tobytes())
    enc.stdin.close(); enc.wait()
    SR = 44100; L = int(total * SR) + SR; voice = np.zeros(L, np.float32); amb = np.zeros(L, np.float32)
    for b in beats:
        a = load_wav(b["audio"], tmp); s0 = int((b["t0"] + LEAD) * SR); voice[s0:s0 + len(a)] += a[:max(0, L - s0)]
        if b.get("clip_audio") and b["media"].endswith(".mp4"):
            c = load_wav(b["media"], tmp, b.get("ss", 0.0), b["dur"]); c = c / max(1e-3, np.sqrt(np.mean(c ** 2))) * 0.12
            fl = int(0.25 * SR); c[:fl] *= np.linspace(0, 1, fl); c[-fl:] *= np.linspace(1, 0, fl)
            s0 = int(b["t0"] * SR); amb[s0:s0 + len(c)] += c[:max(0, L - s0)]
    env = np.convolve((np.abs(voice) > 0.01).astype(np.float32), np.ones(int(0.35 * SR)) / int(0.35 * SR), mode="same")
    duck = 1.0 - 0.80 * np.clip(env * 3, 0, 1)            # ~ -14 dB ispod glasa
    mix = voice + amb * duck
    mix = np.clip(mix / max(1.0, np.abs(mix).max() / 0.95), -1, 1)
    with wave.open(tmp + "/mix.wav", "w") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(SR); wf.writeframes((mix * 32767).astype(np.int16).tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp + "/v.mp4", "-i", tmp + "/mix.wav", "-c:v", "copy",
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", "-movflags", "+faststart", SPEC["out"]], check=True)
    shutil.rmtree(tmp); print(SPEC["out"])
main()
