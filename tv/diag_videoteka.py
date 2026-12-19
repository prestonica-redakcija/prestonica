import sys, json
sys.path.insert(0, "/tv")
import videoteka as V
d, t = V.lokalni_snimak("Wo0vCGybumw")
print("lokalni", d, t)
reci = V.reci_lokalne(d) if d else []
print("reci", len(reci), reci[:3], reci[-3:])
print("pokrivenost", V.pokrivenost(reci, t))
if d:
    print(sorted(p.name for p in d.iterdir())[:15])
    for l in (d / "reci.jsonl").read_text().splitlines()[:2]:
        print(l[:300])
    print("titlovi", (d / "titlovi.json").exists())
bl = V.blokovi([(a, b) for a, b, _ in reci], 60, t)
print("bl", bl[:10], sum(b - a for a, b in bl))
rd = V.RAD / "rad" / "Wo0vCGybumw"
print("rd", rd.exists(), list(rd.iterdir()) if rd.exists() else "")
import subprocess
rd.mkdir(parents=True, exist_ok=True)
st = V.ucitaj(); x = st["v"]["Wo0vCGybumw"]
izv, nas = V.pripremi_izvor(x, rd)
print("izvor", izv, nas, izv.stat().st_size, "trajanje", V.trajanje_fajla(izv))
print(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,duration", "-of", "compact", str(izv)], capture_output=True, text=True).stdout)
print(subprocess.run(["sh", "-c", f"head -c 600 {d}/izvor.m3u8; echo; tail -c 300 {d}/izvor.m3u8; grep -c EXTINF {d}/izvor.m3u8; grep -c DISCONT {d}/izvor.m3u8"], capture_output=True, text=True).stdout)
import shutil; shutil.rmtree(rd)
