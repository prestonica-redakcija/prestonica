"""Prestonica uživo: rils od 30 ili 60 sekundi iz vesti koje su već na portalu.

Upotreba:
  python3 napravi.py <radni_folder>
Radni folder mora da ima:
  spec.json                      (vidi README.md)
  glas_00.mp3 ... glas_NN.mp3    (naracija: 00 = uvod, 01..N = vesti redom, poslednji = odjava), ElevenLabs SNefkZFJLHW1rJcS3FU1 (glas Prestonica TV)
  glas_XX.words.json (nije obavezno) reči sa vremenima [{"w","s","e"}] iz ElevenLabsa; bez njih se vreme reči deli srazmerno dužini
Izlaz: <radni_folder>/rils.mp4 (1080x1920, 30 fps, H.264 + AAC, -14 LUFS)
"""
import json, os, sys, subprocess, base64, math, shutil, asyncio, wave
from pathlib import Path
import numpy as np

AL = Path(__file__).resolve().parent
RAD = Path(sys.argv[1]).resolve()
spec = json.loads((RAD / "spec.json").read_text(encoding="utf-8"))
N = len(spec["stories"])
PAUZA = 0.35
FPS = 30

def trajanje(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout)

# 1. glas: segmenti jedan za drugim, sa kratkom pauzom; odatle tačni počeci vesti
segs = sorted(RAD.glob("glas_[0-9][0-9].mp3"))
assert len(segs) == N + 2, f"treba {N+2} segmenata glasa (uvod, {N} vesti, odjava), ima {len(segs)}"
t = 0.25; pocetak = []; reci = []
lista = RAD / "glas_lista.txt"
tisina = RAD / "tisina.wav"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", str(PAUZA), tisina], check=True)
pocetna = RAD / "tisina0.wav"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "0.25", pocetna], check=True)
delovi = [f"file '{pocetna}'"]
for k, sg in enumerate(segs):
    wav = RAD / f"_g{k:02d}.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", sg, "-ar", "44100", "-ac", "1", wav], check=True)
    d = trajanje(wav); pocetak.append(t)
    wj = sg.with_suffix(".words.json")
    if wj.exists():
        for w in json.loads(wj.read_text(encoding="utf-8")):
            if w["w"].startswith("["): continue
            reci.append({"w": w["w"], "s": round(t + w["s"], 3), "e": round(t + w["e"], 3)})
    else:
        tekst = (spec.get("uvod_tekst") if k == 0 else spec.get("odjava_tekst") if k == N + 1 else spec["stories"][k-1].get("narration", "")) or ""
        ws = tekst.split(); tot = sum(len(w) + 2 for w in ws) or 1; c = t + 0.05
        for w in ws:
            dd = (d - 0.15) * (len(w) + 2) / tot; reci.append({"w": w, "s": round(c, 3), "e": round(c + dd, 3)}); c += dd
    delovi += [f"file '{wav}'", f"file '{tisina}'"]
    t += d + PAUZA
lista.write_text("\n".join(delovi))
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lista, "-c", "copy", RAD / "glas.wav"], check=True)
SEG = [pocetak[i] - 0.1 for i in range(1, N + 1)]
OUT = pocetak[N + 1] - 0.1
END = t + 1.2
cfg = {"SEG": SEG, "OUT": OUT, "END": END, "T0": spec.get("sat_pocetak", 12 * 3600)}

# 2. slike
def b64(p, m="jpeg"):
    return f"data:image/{m};base64," + base64.b64encode(Path(p).read_bytes()).decode()
for i, s in enumerate(spec["stories"]):
    src = s.get("img", "")
    p = RAD / f"img{i}.jpg"
    if src.startswith("http"):
        subprocess.run(["curl", "-sL", "--max-time", "20", "-o", p, src])
    elif src:
        shutil.copy(src, p)
    if not p.exists() or p.stat().st_size < 3000:
        from PIL import Image
        Image.new("RGB", (1080, 1350), (13, 23, 48)).save(p)
    s["_data"] = b64(p)

# 3. HTML
logo = b64(AL.parent.parent / "static/brand/logo-512.png", "png")
cards = ""
for i, s in enumerate(spec["stories"]):
    words = "".join(f'<span class="w" style="--d:{j}">{w}</span> ' for j, w in enumerate(s["headline"].split()))
    f = s.get("fact") or {}
    if f.get("kind") == "count":
        fh = f'<b class="fv" data-n="{f["value"]}" data-suf="{f.get("suffix","")}">0{f.get("suffix","")}</b>'
    elif f.get("kind") == "score":
        fh = f'<b class="fv sc">{f["value"]}</b>'
    elif f.get("kind") == "pin":
        fh = f'<b class="fv"><svg viewBox="0 0 24 24" width="26" height="26"><path d="M12 2a7 7 0 0 0-7 7c0 5 7 13 7 13s7-8 7-13a7 7 0 0 0-7-7zm0 9.5A2.5 2.5 0 1 1 12 6.5a2.5 2.5 0 0 1 0 5z" fill="#ff4a5e"/></svg> {f["value"]}</b>'
    elif f.get("kind"):
        fh = f'<b class="fv">{f.get("value","")}</b>'
    else:
        fh = ""
    fact = f'<div class="fact" id="f{i}">{fh}<small>{f.get("label","")}</small></div>' if fh else f'<div class="fact" id="f{i}" style="display:none"></div>'
    src_txt = ", ".join(s.get("sources", [])[:3]) or "Prestonica"
    cards += (f'<div class="card" id="c{i}"><div class="cat"><span class="pill">{s["section_label"]}</span><span class="cnt">{i+1}/{N}</span></div>'
              f'<div class="h">{words}</div>{fact}<div class="src">Izvor: {src_txt}{" · ilustracija" if s.get("il") else ""}</div></div>')
bgs = "".join(f'<div class="bg" id="bg{i}" style="background-image:url({s["_data"]})"></div>' for i, s in enumerate(spec["stories"]))
bars = "".join(f'<b><i id="bar{i}"></i></b>' for i in range(N))
tick = "NAJNOVIJE · " + " · ".join(s["headline"] for s in spec["stories"]) + " · prestonica.rs · "
spec_js = {"stories": [{"scene": s.get("scene")} for s in spec["stories"]]}
html = ((AL / "tpl.html").read_text(encoding="utf-8")
        .replace("%BGS%", bgs).replace("%CARDS%", cards).replace("%LOGO%", logo).replace("%TICK%", tick * 2)
        .replace("%BARS%", bars).replace("%DATUM%", spec.get("datum", "").upper())
        .replace("%SRB%", json.dumps((AL / "srbija.svgpath").read_text().strip()))
        .replace("%SCENEJS%", (AL / "scene.js").read_text(encoding="utf-8"))
        .replace("%SPEC%", json.dumps(spec_js, ensure_ascii=False))
        .replace("%CFG%", json.dumps(cfg)).replace("%WORDS%", json.dumps(reci, ensure_ascii=False)))
(RAD / "rils.html").write_text(html, encoding="utf-8")


# PREGLED=2,9,16 : samo kadrovi u tim sekundama (pregled_XX.jpg), bez videa
if os.environ.get("PREGLED"):
    async def pregled():
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            b = await p.chromium.launch(args=["--no-sandbox"])
            pg = await (await b.new_context(viewport={"width": 540, "height": 960}, device_scale_factor=2)).new_page()
            await pg.goto((RAD / "rils.html").as_uri()); await pg.wait_for_timeout(2500); await pg.evaluate("document.fonts.ready")
            print("dno kartica (mora <= 750):", await pg.evaluate("fit()"))
            for k, s in enumerate(os.environ["PREGLED"].split(",")):
                await pg.evaluate(f"render({float(s)})"); await pg.screenshot(path=str(RAD / f"pregled_{k:02d}.jpg"), type="jpeg", quality=90)
            await b.close()
    asyncio.run(pregled()); sys.exit(0)

# 4. kadrovi, u tri paralelna procesa
okviri = RAD / "fr"; okviri.mkdir(exist_ok=True)
ukupno = int(END * FPS)
async def renderuj(od, do):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        kw = {"args": ["--no-sandbox"]}
        if os.path.exists("/usr/bin/google-chrome"): kw["executable_path"] = "/usr/bin/google-chrome"
        b = await p.chromium.launch(**kw)
        pg = await (await b.new_context(viewport={"width": 540, "height": 960}, device_scale_factor=2)).new_page()
        await pg.goto((RAD / "rils.html").as_uri()); await pg.wait_for_timeout(2500); await pg.evaluate("document.fonts.ready"); await pg.evaluate("fit()")
        for f in range(od, do):
            await pg.evaluate(f"render({f/FPS})")
            await pg.screenshot(path=str(okviri / f"{f:05d}.jpg"), type="jpeg", quality=92)
        await b.close()
async def sve():
    k = math.ceil(ukupno / 3)
    await asyncio.gather(*[renderuj(i * k, min(ukupno, (i + 1) * k)) for i in range(3)])
asyncio.run(sve())

# 5. muzika ispod glasa (bez zvona i bez otkucaja), meki prelazi
subprocess.run([sys.executable, str(AL / "muzika.py"), str(RAD), str(END), ",".join(str(x) for x in SEG[1:] + [OUT])], check=True)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", RAD / "glas.wav", "-i", RAD / "muzika.wav", "-i", RAD / "fx.wav", "-filter_complex",
    "[0:a]aresample=44100,highpass=f=70,acompressor=threshold=-20dB:ratio=3:attack=5:release=80,asplit=2[vo1][vo2];[1:a]volume=0.18[mu];[2:a]volume=0.10[fxa];"
    "[mu][vo1]sidechaincompress=threshold=0.04:ratio=5:attack=20:release=350[mud];[mud][vo2][fxa]amix=inputs=3:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9[out]",
    "-map", "[out]", "-ar", "48000", "-t", str(END), RAD / "zvuk.wav"], check=True)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", okviri / "%05d.jpg", "-i", RAD / "zvuk.wav", "-c:v", "libx264", "-preset", "veryfast",
    "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", RAD / "rils.mp4"], check=True)
print(json.dumps({"rils": str(RAD / "rils.mp4"), "trajanje": round(END, 1), "kadrova": ukupno}))
