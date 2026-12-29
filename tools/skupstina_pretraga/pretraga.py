#!/usr/bin/env python3
"""Nova sednica u pretrazi „Ko je šta rekao u Skupštini“. Uputstvo i redosled koraka: README.md u ovom folderu.

  pretraga.py prepis  <folder> [od] [do]    naš prepis zvuka (m4a u folderu, od početka snimka) -> tw-<od>.jsonl
  pretraga.py razlike <folder>              tekst sa razlikama između dva prepisa -> razlike.txt
  pretraga.py pomeraj <folder> <zvuk>       koliko YouTube verzija kasni za našim snimkom, na 12 mesta
  pretraga.py slicice <folder>              sličice izjava iz mp4 delova (naziv ...-<od>-<do>.mp4) -> sprajt
  pretraga.py pregled <folder>              slika za potvrdu: ko govori i od kog minuta -> pregled.jpg
  pretraga.py izvezi  <folder> [datum]      data/skupstina-pretraga/<id>.json; sa datumom potvrde (GGGG-MM-DD) ide na portal
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sastavi import sastavi  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PODACI, SLIKE = ROOT / "data" / "skupstina-pretraga", ROOT / "static" / "skupstina-pretraga"
UVOD = "Narodna skupština Republike Srbije. Poštovane kolege narodni poslanici, zahvaljujem, reč ima narodni poslanik."


def _ucitaj(d: Path) -> tuple[dict, dict]:
    s = yaml.safe_load((d / "sednica.yaml").read_text(encoding="utf-8"))
    s["datum"] = str(s["datum"])
    s.setdefault("red", [[0, "vise-govornika"]])
    gov = json.loads((PODACI / "govornici.json").read_text(encoding="utf-8")) | (s.get("novi_govornici") or {})
    nema = {g for _, g in s["red"] if g} - set(gov)
    if nema:
        sys.exit(f"govornici bez podataka: {', '.join(sorted(nema))}")
    return s, gov


def prepis(d: Path, od: float = 0, do: float = 0) -> None:
    import numpy as np
    from faster_whisper import BatchedInferencePipeline, WhisperModel
    f = next(iter([*d.glob("zvuk*.m4a"), *d.glob("*.m4a")]))
    kom = ["ffmpeg", "-nostdin", "-loglevel", "error", "-ss", str(od), *(["-t", str(do - od)] if do else []), "-i", str(f),
           "-f", "s16le", "-ac", "1", "-ar", "16000", "-"]
    x = np.frombuffer(subprocess.run(kom, capture_output=True, check=True).stdout, np.int16).astype("float32") / 32768
    t0 = time.time()
    m = BatchedInferencePipeline(WhisperModel("large-v3-turbo", device="cpu", compute_type="int8", cpu_threads=4))
    delovi, _ = m.transcribe(x, language="sr", beam_size=3, batch_size=4, word_timestamps=True, initial_prompt=UVOD)
    with open(d / f"tw-{int(od)}.jsonl", "w", encoding="utf-8") as o:
        for y in delovi:
            for w in y.words:
                o.write(json.dumps({"t": w.word, "s": round(w.start + od, 2), "e": round(w.end + od, 2)}, ensure_ascii=False) + "\n")
            o.flush()
    print("prepis gotov za", round(time.time() - t0), "s")


def pomeraj(d: Path, drugi: Path, opseg: float = 600) -> None:
    """Pomeraj zvuka YouTube verzije prema našem snimku. Poklapanje ispod 0,3 nije pouzdano (tišina, drugi miks)."""
    import numpy as np

    def uzmi(f):
        k = ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(f), "-f", "s16le", "-ac", "1", "-ar", "4000", "-"]
        return np.frombuffer(subprocess.run(k, capture_output=True, check=True).stdout, np.int16).astype("float32")

    a, b = uzmi(next(iter([*d.glob("zvuk*.m4a"), *d.glob("*.m4a")]))), uzmi(drugi)
    kraj = len(a) / 4000
    for t in np.linspace(20, kraj - 40, 12):
        x, od = a[int(t * 4000):int((t + 15) * 4000)], int(max(0, t - opseg) * 4000)
        y = b[od:int((t + opseg + 15) * 4000)]
        if len(y) <= len(x):
            continue
        n = len(x) + len(y)
        c = np.fft.irfft(np.fft.rfft(y, n) * np.conj(np.fft.rfft(x, n)), n)[:len(y) - len(x)]
        s = np.concatenate([[0], np.cumsum(y.astype("float64") ** 2)])
        e = s[len(x):len(x) + len(c)] - s[:len(c)]
        c = c / np.sqrt((x ** 2).sum() * np.maximum(e, e.mean() / 10) + 1)      # tiha mesta ne smeju da pobede deljenjem sa nulom
        i = int(c.argmax())
        print(f"{t:7.0f} s  pomeraj {(od + i) / 4000 - t:8.2f}  poklapanje {c[i]:.2f}")


def _kadar(d: Path, t: float, o: Path, filter_: str) -> bool:
    """Jedan kadar iz mp4 dela koji pokriva sekundu t našeg snimka."""
    for f in d.glob("*.mp4"):
        m = re.search(r"-(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\.mp4$", f.name)
        if m and float(m[1]) <= t < float(m[2]):
            subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", str(t - float(m[1])), "-i", str(f), "-frames:v", "1",
                            "-vf", filter_, "-q:v", "4", str(o)], check=True)
            return o.exists()
    return False


def _sredina(x: dict) -> float:
    return min(x["od"] + 4, (x["od"] + x["do"]) / 2)


def slicice(d: Path) -> None:
    from PIL import Image
    s, gov = _ucitaj(d)
    (d / "slicice").mkdir(exist_ok=True)
    ima = []
    for x in sastavi(d, s, gov):
        o = d / "slicice" / f"{int(x['od'])}.jpg"
        if o.exists() or _kadar(d, _sredina(x), o, "scale=-2:120,crop=160:120"):
            ima.append(o)
    if not ima:
        return print("nema video delova, stranica će koristiti sličicu sa YouTube-a")
    redova = -(-len(ima) // 10)
    im = Image.new("RGB", (1600, 120 * redova))
    for i, f in enumerate(ima):
        im.paste(Image.open(f), (i % 10 * 160, i // 10 * 120))
    im.save(SLIKE / f"{s['id']}.webp", quality=62, method=6)
    (d / "sprajt.json").write_text(json.dumps({"redova": redova, "od": [int(f.stem) for f in ima]}))
    print(len(ima), "sličica")


def _sat(t: float) -> str:
    t = int(max(0, t))
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def pregled(d: Path) -> None:
    """Prvi nastup svakog govornika: kadar, ime, uloga i minut. To Daniel gleda kad potvrđuje."""
    from PIL import Image, ImageDraw, ImageFont
    s, gov = _ucitaj(d)
    prvi, broj = {}, {}
    for x in sastavi(d, s, gov):
        broj[x["g"]] = broj.get(x["g"], 0) + 1
        if x["g"] not in prvi or (prvi[x["g"]]["do"] - prvi[x["g"]]["od"] < 5):
            prvi[x["g"]] = x
    F = next(iter(sorted(Path("/usr/share/fonts").rglob("DejaVuSans-Bold.ttf"))), None)
    font = lambda v: ImageFont.truetype(str(F), v) if F else ImageFont.load_default(v)
    im = Image.new("RGB", (1080, 60 + 230 * len(prvi)), "#ffffff")
    c = ImageDraw.Draw(im)
    for i, (g, x) in enumerate(sorted(prvi.items(), key=lambda p: p[1]["od"])):
        y, o = 30 + 230 * i, d / f"pregled-{g}.jpg"
        if _kadar(d, _sredina(x), o, "scale=356:200"):
            im.paste(Image.open(o), (30, y))
        else:
            c.rectangle((30, y, 386, y + 200), fill="#0f2142")
        c.text((416, y + 14), f"{i + 1}. {gov[g]['ime']}", font=font(34), fill="#10141f")
        c.text((416, y + 68), gov[g]["uloga"][:44], font=font(22), fill="#475066")
        c.text((416, y + 112), f"od {_sat(x['od'])}, izjava: {broj[g]}", font=font(24), fill="#c91f34")
    im.save(d / "pregled.jpg", quality=88)
    print(d / "pregled.jpg", len(prvi), "govornika")


def izvezi(d: Path, potvrda: str = "") -> None:
    s, gov = _ucitaj(d)
    pomeraj = s.get("pomeraj") or [[0, 0]]      # YouTube vreme = naše vreme + pomeraj; više redova kad YouTube snimak ima rez

    def yt(t):
        return round(max(0, t + [p for a, p in pomeraj if t >= a][-1]), 1)

    izjave = sastavi(d, s, gov)
    if s.get("kraj"):                           # završna verzija je kraća od našeg snimka: ono posle toga ne može da se pusti
        izjave = [x | {"do": min(x["do"], s["kraj"])} for x in izjave if x["od"] < s["kraj"]]
    sp = json.loads((d / "sprajt.json").read_text()) if (d / "sprajt.json").exists() else None
    mesto = {t: i for i, t in enumerate(sp["od"])} if sp else {}
    o = {k: s[k] for k in ("id", "datum", "naziv", "kratko", "yt", "izvor", "do")}
    if potvrda:
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", potvrda):
            sys.exit("datum potvrde mora biti GGGG-MM-DD")
        o["potvrdjeno"] = potvrda
    if s.get("napomena"):
        o["napomena"] = s["napomena"]
    if sp:
        o["sprajt"] = [f"{s['id']}.webp", sp["redova"]]
    redovi = []
    for x in izjave:
        r = {"g": x["g"], "od": yt(x["od"]), "do": yt(x["do"]), "ok": x["ok"], "w": x["w"]}
        if int(x["od"]) in mesto:
            r["sl"] = mesto[int(x["od"])]
        redovi.append(json.dumps(r, ensure_ascii=False, separators=(",", ":")))
    glava = json.dumps(o, ensure_ascii=False, indent=1)[:-2]
    (PODACI / f"{s['id']}.json").write_text(glava + ',\n "izjave": [\n' + ",\n".join(redovi) + "\n]}\n", encoding="utf-8")
    koriste = {x["g"] for x in izjave}
    postoje = json.loads((PODACI / "govornici.json").read_text(encoding="utf-8"))
    postoje |= {k: v for k, v in (s.get("novi_govornici") or {}).items() if k in koriste}
    (PODACI / "govornici.json").write_text(json.dumps(postoje, ensure_ascii=False, indent=1), encoding="utf-8")
    print(s["id"], len(izjave), "izjava, za proveru u snimku:", sum(not x["ok"] for x in izjave), "| potvrđeno:", potvrda or "NE, ne ide na portal")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    kom, folder, ostalo = sys.argv[1], Path(sys.argv[2]).resolve(), sys.argv[3:]
    if kom == "prepis":
        prepis(folder, *map(float, ostalo))
    elif kom == "razlike":
        sastavi(folder, *_ucitaj(folder), razlike=folder / "razlike.txt")
        print(folder / "razlike.txt")
    elif kom == "pomeraj":
        pomeraj(folder, Path(ostalo[0]))
    elif kom in ("slicice", "pregled"):
        globals()[kom](folder)
    elif kom == "izvezi":
        izvezi(folder, *ostalo)
    else:
        sys.exit(__doc__)
