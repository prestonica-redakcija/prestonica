"""Prestonica uživo v2 (od 9.12.2026): rils preko celog ekrana sa pravim snimcima i fotografijama, grafikama i uvodom.

Upotreba:
  python3 tools/reels/v2/napravi.py <radni_folder>                 ceo rils -> <radni_folder>/rils.mp4
  PREGLED=1,6,12 python3 tools/reels/v2/napravi.py <radni_folder>  samo kadrovi pregled_XX.jpg
  PROVERA=1 python3 tools/reels/v2/napravi.py <radni_folder>       samo provera sigurne zone / sečenja / preklapanja
Radni folder: spec.json (vidi primer-spec.json), glas_00.mp3 .. glas_NN.mp3 (+ .words.json), mediji na koje spec pokazuje.
Potrebno: ffmpeg, node sa playwright (već postoji u okruženju), Pillow.
"""
import json, os, sys, subprocess, base64, math, shutil, re
from pathlib import Path

AL = Path(__file__).resolve().parent
REPO = AL.parent.parent.parent
RAD = Path(sys.argv[1]).resolve()
spec = json.loads((RAD / "spec.json").read_text(encoding="utf-8"))
ST = spec["stories"]; N = len(ST)
PAUZA = 0.35; FPS = 30
# PLANETA (17.12.2026): uvod traje bar UVOD_MIN s (planeta i isečci), između vesti duža pauza za let po mapi
UVOD_MIN = float(spec.get("uvod_min", 4.8 if N >= 3 else 4.0))
PAUZA_VEST = 0.8; PAUZA_KRAJ = 0.6

def run(*a, **k): return subprocess.run([str(x) for x in a], check=True, **k)
def trajanje(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout)

# 1. glas
segs = sorted(RAD.glob("glas_[0-9][0-9].mp3"))
assert len(segs) == N + 2, f"treba {N+2} segmenata glasa, ima {len(segs)}"
t = 0.25; pocetak = []; reci = []
run("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", PAUZA, RAD / "tisina.wav")
run("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "0.25", RAD / "tisina0.wav")
delovi = [f"file '{RAD / 'tisina0.wav'}'"]
for k, sg in enumerate(segs):
    wav = RAD / f"_g{k:02d}.wav"
    run("ffmpeg", "-v", "error", "-y", "-i", sg, "-ar", "44100", "-ac", "1", wav)
    d = trajanje(wav); pocetak.append(t)
    wj = sg.with_suffix(".words.json")
    if wj.exists() and k > 0:  # uvod nema titl (na ekranu je uvodna špica)
        for w in json.loads(wj.read_text(encoding="utf-8")):
            if w["w"].startswith("["): continue
            reci.append({"w": w["w"], "s": round(t + w["s"], 3), "e": round(t + w["e"], 3), "seg": k})
    pz = PAUZA
    if k == 0: pz = max(PAUZA, UVOD_MIN + 0.1 - (t + d))      # prva vest počinje posle uvoda sa planetom
    elif k < N: pz = PAUZA_VEST                                # let po mapi do sledeće vesti
    elif k == N: pz = PAUZA_KRAJ                               # povlačenje na planetu (odjava)
    tw = RAD / f"_p{k:02d}.wav"
    run("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", f"{pz:.3f}", tw)
    delovi += [f"file '{wav}'", f"file '{tw}'"]
    t += d + pz
(RAD / "glas_lista.txt").write_text("\n".join(delovi))
run("ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", RAD / "glas_lista.txt", "-c", "copy", RAD / "glas.wav")
SEG = [pocetak[i] - 0.1 for i in range(1, N + 1)]
OUT = pocetak[N + 1] - 0.15
END = t + 1.4
# vremenska osa planete (ista za sliku i muziku), vidi mapa.js
S0 = SEG[0]; korak = 0.375 if N >= 3 else 0.75
TF = S0 - 1.95
TL = {"REV": [0.45 + i * korak for i in range(N)], "TF": TF, "TDV": TF + 0.75, "TC1": TF + 1.225, "TX1": TF + 1.625, "TS1": TF + 2.05,
      "TB": [None] + [SEG[k] - 0.7 for k in range(1, N)], "TR": [None] + [SEG[k] - 0.3 for k in range(1, N)],
      "TA": [None] + [SEG[k] + 0.4 for k in range(1, N)], "TX": [None] + [SEG[k] + 0.5 for k in range(1, N)],
      "TS": [TF + 2.05] + [SEG[k] + 0.9 for k in range(1, N)], "TBO": OUT - 0.25}
TL["VS"] = [x - 0.1 for x in TL["TS"]]
print(f"trajanje {END:.1f} s; vesti počinju u {[round(x,2) for x in SEG]}, odjava {OUT:.2f}")

# titl: grupe od nekoliko reči koje staju u jedan red (do ~20 znakova); strana "p" = dva reda titla, vidi tpl.html, lomi se posle interpunkcije
for w in reci:
    w["w"] = w["w"] if (w["w"].endswith("?") or re.fullmatch(r"\d+\.", w["w"])) else w["w"].rstrip(",.:;")
# oznaka kraja rečenice iz originalnih reči
orig = []
for k, sg in enumerate(segs):
    wj = sg.with_suffix(".words.json")
    if wj.exists() and k > 0: orig += [x["w"] for x in json.loads(wj.read_text(encoding="utf-8")) if not x["w"].startswith("[")]
g = 0; duz = 0
for i, w in enumerate(reci):
    if i > 0 and (reci[i-1]["seg"] != w["seg"] or duz + len(w["w"]) + 1 > 20 or re.search(r"[.:?!,;]$", orig[i-1])):
        g += 1; duz = 0
    w["g"] = g; duz += len(w["w"]) + 1
# titl u dva reda (Daniel 9.12.): strana = dve grupe iste vesti; prvi red ostaje vidljiv dok se čita drugi
p = -1; prev = None; ured = 0
for w in reci:
    if prev is None or w["seg"] != prev["seg"] or (w["g"] != prev["g"] and ured == 1): p += 1; ured = 0
    elif w["g"] != prev["g"]: ured = 1
    w["p"] = p; prev = w

# 2. mediji: snimci u kadrove (1080x1920, 30 fps), fotografije sa dimenzijama
from PIL import Image
sys.path.insert(0, str(AL.parent))
try:
    import kadar as KADAR                      # pametan kadar po licu, tools/reels/kadar.py
except Exception as e:
    print("UPOZORENJE: kadar.py nije učitan:", e); KADAR = None
MED = RAD / "_med"; MED.mkdir(exist_ok=True)
def kraj_vesti(i): return (SEG[i + 1] if i < N - 1 else OUT)
html_med = ""
for i, s in enumerate(ST):
    for j, k in enumerate(s["kadrovi"]):
        a = SEG[i] + k["od"]; b = (SEG[i] + s["kadrovi"][j + 1]["od"]) if j < len(s["kadrovi"]) - 1 else kraj_vesti(i) + 0.45
        dur = b - a + 0.6
        src = (RAD / k["src"]) if not os.path.isabs(k["src"]) else Path(k["src"])
        if src.suffix.lower() in (".mp4", ".mov", ".webm", ".m4v"):
            d = MED / f"k{i}_{j}"
            if d.exists(): shutil.rmtree(d)
            d.mkdir()
            isecak = (KADAR.ffmpeg_isecak(1080, 1920, k["fx"] if "fx" in k else KADAR.video_fokus_x(str(src), float(k.get("ss", 0)), min(dur, 6.0)))
                      if KADAR else "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920")
            run("ffmpeg", "-v", "error", "-y", "-ss", k.get("ss", 0), "-i", src, "-t", f"{dur:.2f}",
                "-vf", f"{isecak},fps={FPS},tpad=stop_mode=clone:stop_duration=5,eq=contrast=1.06:saturation=0.92",
                "-frames:v", str(int(dur * FPS) + 2), "-q:v", "3", d / "%04d.jpg")
            k["tip"] = "video"; k["dir"] = d.as_uri(); k["n"] = len(list(d.glob("*.jpg")))
            html_med += f'<div class="med" id="m{i}_{j}"><img class="v" src="{(d / "0001.jpg").as_uri()}"></div>'
        else:
            im = Image.open(src).convert("RGB")
            if max(im.size) > 2600: im.thumbnail((2600, 2600))
            # 16.12.2026 (Daniel: "svuda cijelu sliku ... ne iseckano"): fotografija sa licem se kadrira po licu
            # (kadar.py): lice celo, iznad grafike i titla, slika preko celog ekrana; malo mesta za Ken Burns ostaje
            if KADAR and not k.get("bez_kadra"):
                inf = {}; fr = KADAR.uokviri(im, 1188, 2112, fokus_y=k.get("fokus_y", 0.30),
                                             fokus=k.get("fokus"), info=inf)
                if inf.get("lica") or k.get("fokus"): im = fr; print(f"kadar {i}.{j}: {inf}")
            p = MED / f"f{i}_{j}.jpg"; im.save(p, quality=92)
            k["tip"] = "foto"; k["w"], k["h"] = im.size
            html_med += f'<div class="med" id="m{i}_{j}"><img src="{p.as_uri()}"></div>'

# 3. HTML
def b64(p, m="png"): return f"data:image/{m};base64," + base64.b64encode(Path(p).read_bytes()).decode()
# zrno
import random
gr = Image.new("L", (620, 1040)); px = gr.load(); random.seed(7)
for y in range(1040):
    for x in range(620): px[x, y] = random.randint(0, 255)
gr.save(MED / "grain.png")
# mesta vesti za mapu: spec "mesto" (ime) i po potrebi "ll" [lon, lat]; poznata mesta su u mesta.json
MESTA = json.loads((AL / "mesta.json").read_text(encoding="utf-8"))
def mesto(s):
    ime = s.get("mesto") or "Beograd"
    ll = s.get("ll") or MESTA.get(ime)
    if not ll:
        sys.exit(f"MESTO NEPOZNATO: '{ime}' (vest '{s['naslov'][:40]}'): dodaj \"ll\": [lon, lat] u spec ili u mesta.json")
    return ime, ll
mapa = []
cards = ""; graf = ""
for i, s in enumerate(ST):
    words = " ".join(f'<span class="w"><i>{w}</i></span>' for w in s["naslov"].split())
    cards += (f'<div class="card z" data-z="card" id="c{i}"><div class="kick"><span class="bar"></span><span class="n">0{i+1}<small>/0{N}</small></span><span class="rub">{s["rubrika"]}</span></div>'
              f'<div class="h">{words}</div><div class="src">Izvori: {s["izvori"]}</div></div>')
    graf += f'<div class="g" id="g{i}"></div>'
    k0 = s["kadrovi"][s.get("uvod_kadar", 0)]
    img = (Path(k0["dir"].replace("file://", "")) / "0001.jpg").as_uri() if k0["tip"] == "video" else (MED / f"f{i}_{s.get('uvod_kadar',0)}.jpg").as_uri()
    ime, ll = mesto(s)
    kr = s.get("kratko") or " ".join(s["naslov"].split()[:4])
    mapa.append({"grad": ime, "ll": ll, "kratko": kr, "rub": s["rubrika"], "img": img})
bars = "".join(f'<b><i id="bar{i}"></i></b>' for i in range(N))
cfg = {"SEG": SEG, "OUT": OUT, "END": END, "T0": spec.get("sat_pocetak", 12 * 3600), "TL": TL}
stj = [{"kadrovi": [{kk: vv for kk, vv in k.items() if kk in ("od", "tip", "dir", "n", "w", "h", "pan", "potpis")} for k in s["kadrovi"]], "grafika": s["grafika"]} for s in ST]
html = ((AL / "tpl.html").read_text(encoding="utf-8")
        .replace("%GCSS%", (AL / "grafike.css").read_text(encoding="utf-8"))
        .replace("%GJS%", (AL / "grafike.js").read_text(encoding="utf-8"))
        .replace("%MJS%", (AL / "mapa.js").read_text(encoding="utf-8"))
        .replace("%MAPA%", json.dumps({"stories": mapa}, ensure_ascii=False)).replace("%GEO%", (AL / "svet.json").read_text(encoding="utf-8"))
        .replace("%PFLAT%", (REPO / "tools/redakcija/fonts/PlayfairDisplay-latin.woff2").as_uri()).replace("%PFEXT%", (REPO / "tools/redakcija/fonts/PlayfairDisplay-latin-ext.woff2").as_uri())
        .replace("%URL%", spec.get("url", "prestonica.rs"))
        .replace("%MEDIA%", html_med).replace("%CARDS%", cards).replace("%GRAF%", graf)
        .replace("%BARS%", bars).replace("%UVOD3%", spec.get("uvod_tekst", f"<b>{N}</b> priče · <b>1</b> minut" if N > 2 else f"<b>{N}</b> priče · <b>30</b> sekundi")).replace("%DATUM%", spec.get("datum", ""))
        .replace("%GRAIN%", (MED / "grain.png").as_uri())
        .replace("%LOGO%", b64(REPO / "static/brand/logo-512.png"))
        .replace("%SRB%", json.dumps((AL.parent / "srbija.svgpath").read_text().strip()))
        .replace("%CFG%", json.dumps(cfg)).replace("%WORDS%", json.dumps(reci, ensure_ascii=False))
        .replace("%STORIES%", json.dumps(stj, ensure_ascii=False)))
(RAD / "rils.html").write_text(html, encoding="utf-8")
(RAD / "vreme.json").write_text(json.dumps(cfg))

R = AL / "render.js"
if os.environ.get("PREGLED"):
    run("node", R, RAD / "rils.html", RAD, "--pregled", os.environ["PREGLED"]); sys.exit(0)
if os.environ.get("PROVERA"):
    run("node", R, RAD / "rils.html", RAD, "--proveri", END); sys.exit(0)

# 4. kadrovi (4 paralelna procesa)
FR = RAD / "fr"
ukupno = int(END * FPS); P = int(os.environ.get("PROCESI", "4")); kk = math.ceil(ukupno / P)
if os.environ.get("SAMO_ZVUK") and FR.exists(): P = 0  # kadrovi već postoje, ponovo samo zvuk i spajanje
else:
    if FR.exists(): shutil.rmtree(FR)
    FR.mkdir()
procs = [subprocess.Popen(["node", str(R), str(RAD / "rils.html"), str(FR), str(i * kk), str(min(ukupno, (i + 1) * kk))]) for i in range(P)]
for p in procs:
    assert p.wait() == 0, "render nije uspeo"

# 5. zvuk (planeta, 17.12.2026): partitura usklađena sa slikom (muzika_planeta.py: bit u uvodu, udari na prelazima i odjavi),
#    podloga (spec zvuk.podloga) ulazi sa prvom vešću i ide ispod glasa (ducking), udari iz spec "udari" ako postoji folder zvuk.dir
sys.path.insert(0, str(AL))
import muzika_planeta
muzika_planeta.napravi(cfg, RAD / "_partitura.wav")
zv = spec.get("zvuk", {})
muz = Path(zv.get("podloga", "/mnt/project-files/muzika-uzivo/A-puls.mp3"))
pod0 = max(0.0, TL["TS1"] - 0.3)
run("ffmpeg", "-v", "error", "-y", "-stream_loop", "3", "-i", muz, "-t", f"{END - pod0:.2f}", "-af", f"afade=t=in:d=0.6,afade=t=out:st={END-pod0-1.6:.2f}:d=1.6,adelay={int(pod0*1000)}|{int(pod0*1000)}", "-ar", "48000", "-ac", "2", RAD / "_bed.wav")
Z = Path(zv.get("dir", "/nema"))
fx = [(n, SEG[int(i)] + float(tt), db) for i, tt, n, db in zv.get("udari", []) if (Z / n).exists()]
inp = []; flt = []
for n_, (f, at, db) in enumerate(fx):
    inp += ["-i", str(Z / f)]
    flt.append(f"[{n_+4}:a]aresample=48000,aformat=channel_layouts=stereo,volume={db}dB,adelay={int(max(0,at)*1000)}|{int(max(0,at)*1000)}[f{n_}]")
nf = len(fx)
filt = ((";".join(flt) + ";") if flt else "") + (
    f"[0:a]aresample=48000,aformat=channel_layouts=stereo,apad=whole_dur={END:.2f},highpass=f=70,acompressor=threshold=-20dB:ratio=3:attack=5:release=80,loudnorm=I=-16:TP=-2,asplit=3[vo1][vo2][vo3];"
    "[1:a]highpass=f=75,equalizer=f=250:t=q:w=1:g=-3,equalizer=f=1200:t=q:w=1:g=-2,equalizer=f=2800:t=q:w=1:g=-4,volume=" + str(zv.get("podloga_db", -15)) + "dB[bd];"
    "[bd][vo1]sidechaincompress=threshold=0.03:ratio=8:attack=15:release=450[bdd];"
    "[3:a]aresample=48000,volume=" + str(zv.get("partitura_db", -9)) + "dB[pt];"
    "[pt][vo3]sidechaincompress=threshold=0.05:ratio=3:attack=10:release=300[ptd];"
    "[bdd][vo2][ptd]" + "".join(f"[f{n_}]" for n_ in range(nf)) + f"amix=inputs={nf+3}:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[out]")
run("ffmpeg", "-v", "error", "-y", "-i", RAD / "glas.wav", "-i", RAD / "_bed.wav", "-i", RAD / "_bed.wav", "-i", RAD / "_partitura.wav", *inp, "-filter_complex", filt,
    "-map", "[out]", "-ar", "48000", "-t", f"{END:.2f}", RAD / "zvuk.wav")
run("ffmpeg", "-v", "error", "-y", "-framerate", FPS, "-i", FR / "%05d.jpg", "-i", RAD / "zvuk.wav", "-c:v", "libx264", "-preset", "medium",
    "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", RAD / "rils.mp4")
print(json.dumps({"rils": str(RAD / "rils.mp4"), "trajanje": round(END, 1), "kadrova": ukupno}))
