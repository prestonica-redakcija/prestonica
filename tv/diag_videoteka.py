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
