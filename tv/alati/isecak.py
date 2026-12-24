"""Isečci sa TV servera za Instagram redakciju i rils rutine.

YouTube ne da preuzimanje iz oblaka (rutine), ali server preuzima preko kućnog proxy-ja (YT_PROXY),
a prenose koje program pušta ionako snima u /data/snimak/<id>/. Ovaj alat to deli rutinama.
Pokreće se u kontejneru (workflow tv-isecak.yml):

  python3 /tv/alati/isecak.py spisak                       snimci na serveru (id, početak, trajanje, naslov, prepis)
  python3 /tv/alati/isecak.py prepis <id>                  prepis snimka sa vremenima (sekunde od početka snimka)
  python3 /tv/alati/isecak.py isecak <id|url> <od> <do>    mp4 (do 10 min); vreme kao 1234, 20:34 ili 1:02:03
  python3 /tv/alati/isecak.py zvuk <id|url> [od] [do]      m4a mono 16 kHz za prepis (do 4 h)

<id> = YouTube id: ako je snimak na serveru, seče se lokalno (brzo, bez YouTube-a), inače se preuzima.
<url> = bilo koji link koji yt-dlp zna (YouTube, X, Instagram, TikTok, Facebook...).
Rezultat ide u /data/isecci/izlaz/<OZNAKA>/ (pre svakog poziva se prazni; workflow ga posle briše), opis u /data/isecci/izlaz/rezultat.json.
Proxy se nikad ne ispisuje.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, "/tv")
import dnevnik as DN  # noqa: E402  (ytdlp() i ff_proxy() sa proxy-jem)

PODACI = Path("/data")
SNIMAK = PODACI / "snimak"
IZLAZ = PODACI / "isecci" / "izlaz" / re.sub(r"[^A-Za-z0-9_-]", "", os.environ.get("OZNAKA", "rucno"))[:40]
MAX_ISECAK = 600
MAX_ZVUK = 4 * 3600
YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
# id snimka na serveru: YouTube id ili "skupstina-nsOdbor2-20261222-1215", "rucno-..." (bez kose crte, bez linka)
SNIMAK_ID = re.compile(r"^[A-Za-z0-9_-]+$")


def maskiraj(s: str) -> str:
    s = re.sub(r"://[^/\s@]+@", "://***@", s or "")
    return s.replace(DN.PROXY, "***") if DN.PROXY else s


def sekunde(v: str | None) -> float | None:
    if v in (None, "", "-"):
        return None
    d = [float(x) for x in str(v).strip().split(":")]
    t = 0.0
    for x in d:
        t = t * 60 + x
    return t


def ime(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "-", s)[:60].strip("-") or "isecak"


def naslovi() -> dict:
    """Naslovi snimaka iz onoga što režija već zna (reprize, događaji)."""
    out = {}
    for f in ("reprize.json", "dogadjaji.json"):
        try:
            d = json.loads((PODACI / f).read_text())
        except Exception:
            continue
        stavke = d if isinstance(d, list) else list(d.values()) if isinstance(d, dict) else []
        for x in stavke:
            if isinstance(x, list):
                stavke.extend(x)
                continue
            if isinstance(x, dict):
                vid = x.get("id") or x.get("src")
                if isinstance(vid, str) and YT_ID.match(vid) and x.get("naslov"):
                    out[vid] = {"naslov": x.get("naslov"), "kanal": x.get("kratko") or x.get("izvor", "")}
    return out


def delovi(vid: str) -> list[tuple[float, float, Path]]:
    d = SNIMAK / vid
    pl = d / "izvor.m3u8"
    if not pl.exists():
        return []
    out, t, dur = [], 0.0, 4.0
    for line in pl.read_text().splitlines():
        if line.startswith("#EXTINF:"):
            dur = float(line[8:].split(",")[0])
        elif line and not line.startswith("#"):
            if (d / line).exists():
                out.append((t, dur, d / line))
            t += dur
    return out


def spisak():
    n = naslovi()
    out = []
    for d in sorted(SNIMAK.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True):
        if not d.is_dir():
            continue
        dl = delovi(d.name)
        poc = (d / "pocetak.txt").read_text().strip() if (d / "pocetak.txt").exists() else ""
        out.append({"id": d.name, "pocetak": poc, "trajanje_s": round(dl[-1][0] + dl[-1][1]) if dl else 0,
                    "naslov": n.get(d.name, {}).get("naslov", ""), "kanal": n.get(d.name, {}).get("kanal", ""),
                    "prepis": any((d / x).exists() for x in ("titlovi.json", "prepis.jsonl")),
                    "izmenjen": datetime.fromtimestamp(d.stat().st_mtime).isoformat(timespec="minutes")})
    return {"snimci": out}


def prepis(vid: str):
    d = SNIMAK / vid
    redovi = []
    # titlovi.json ima najfinije redove (~12 s), prepis.jsonl blokove od 2 min
    try:
        for c in json.loads((d / "titlovi.json").read_text())["cues"]:
            redovi.append({"od": round(c["od"], 1), "do": round(c["do"], 1), "t": c.get("t", ""), "jezik": c.get("jezik", "")})
    except Exception:
        pass
    if not redovi and (d / "prepis.jsonl").exists():
        for x in (d / "prepis.jsonl").read_text().splitlines():
            if x.strip():
                r = json.loads(x)
                redovi.append({"od": r.get("od"), "do": r.get("do"), "t": r.get("tekst") or r.get("t", "")})
    if not redovi:
        raise SystemExit(f"Nema prepisa za {vid}")
    (IZLAZ / f"prepis-{ime(vid)}.json").write_text(json.dumps(redovi, ensure_ascii=False, indent=0))
    return {"id": vid, "redova": len(redovi), "fajl": f"prepis-{ime(vid)}.json",
            "pocetak": (d / "pocetak.txt").read_text().strip() if (d / "pocetak.txt").exists() else ""}


def kasnjenje(f: Path) -> float:
    """Koliko slika u delu počinje posle početka fajla. Kod snimaka sa sajta Skupštine zvuk u istom delu ide ~6 s ranije."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=start_time:stream=codec_type,start_time",
                        "-of", "json", str(f)], capture_output=True, text=True, timeout=60)
    try:
        d = json.loads(r.stdout)
        v = next(float(x["start_time"]) for x in d["streams"] if x.get("codec_type") == "video")
        return max(0.0, v - float(d["format"]["start_time"]))
    except Exception:
        return 0.0


def lokalno(vid: str, od: float, do: float, izlaz: Path, zvuk: bool) -> bool:
    # 12 s rezerve sa obe strane: zvuk i slika istog trenutka mogu biti u susednim delovima
    dl = [(t, dur, f) for t, dur, f in delovi(vid) if t + dur >= od - 12 and t <= do + 12]
    if not any(t + dur >= od and t <= do for t, dur, _ in dl):
        return False
    # Trajanje mora da piše uz svaki deo. Bez njega ffmpeg uzme zbir slike i zvuka (~16 s umesto 10), pa isečak
    # na svakom delu zapne i izgubi zvuk (23.12, konferencija Studentske liste). Razlika kašnjenja drži sliku na
    # vremenskoj osi spiska i kad se kašnjenje promeni (početak snimanja, nastavak posle prekida).
    with ThreadPoolExecutor(4) as ex:
        ka = list(ex.map(kasnjenje, [f for _, _, f in dl]))
    sledece = ka[1:] + ka[-1:]
    lista = IZLAZ / "lista.txt"
    lista.write_text("ffconcat version 1.0\n" + "".join(
        f"file '{f}'\nduration {dur + k0 - k1:.6f}\n" for (_, dur, f), k0, k1 in zip(dl, ka, sledece)))
    pocetak = max(0.0, od - dl[0][0] + ka[0])
    k = ["-vn", "-ac", "1", "-ar", "16000", "-c:a", "aac", "-b:a", "64k"] if zvuk else \
        ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart"]
    r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lista),
                        "-ss", f"{pocetak:.2f}", "-t", f"{do - od:.2f}", *k, str(izlaz)],
                       capture_output=True, text=True, timeout=1800)
    lista.unlink(missing_ok=True)
    if r.returncode:
        print(maskiraj(r.stderr[-800:]), file=sys.stderr)
    return r.returncode == 0 and izlaz.exists()


def preuzmi(url: str, od: float | None, do: float | None, izlaz: Path, zvuk: bool) -> dict:
    if YT_ID.match(url):
        url = f"https://www.youtube.com/watch?v={url}"
    yt = "youtube.com" in url or "youtu.be" in url
    osnova = DN.ytdlp if yt else (lambda *a: ["yt-dlp", *a])
    info = {}
    try:
        r = subprocess.run(osnova("-q", "--no-warnings", "--skip-download", "--print",
                                  "%(title)j\t%(uploader)j\t%(duration)j\t%(upload_date)j\t%(webpage_url)j", url),
                           capture_output=True, text=True, timeout=120)
        p = r.stdout.strip().split("\t")
        if len(p) == 5:
            info = dict(zip(("naslov", "autor", "trajanje_videa_s", "datum", "url"), (json.loads(x) for x in p)))
    except Exception:
        pass
    sek = []
    if od is not None or do is not None:
        sek = ["--download-sections", f"*{od or 0}-{do if do is not None else 'inf'}", "--force-keyframes-at-cuts"]
    fmt = "ba[acodec^=mp4a]/ba" if zvuk else "bv*[height<=1080][vcodec^=avc1]+ba[acodec^=mp4a]/bv*[height<=1080]+ba/b"
    tmp = IZLAZ / ("preuzeto.%(ext)s")
    r = subprocess.run(osnova("-q", "--no-warnings", "--no-playlist", "-f", fmt, *sek,
                              *([] if zvuk else ["--merge-output-format", "mp4"]), "-o", str(tmp), url),
                       capture_output=True, text=True, timeout=3600)
    gotov = sorted(IZLAZ.glob("preuzeto.*"))
    if r.returncode or not gotov:
        raise SystemExit("Preuzimanje nije uspelo: " + maskiraj((r.stderr or r.stdout)[-800:]))
    src = gotov[0]
    k = ["-vn", "-ac", "1", "-ar", "16000", "-c:a", "aac", "-b:a", "64k"] if zvuk else \
        ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart"]
    r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(src), *k, str(izlaz)],
                       capture_output=True, text=True, timeout=3600)
    src.unlink(missing_ok=True)
    if r.returncode:
        raise SystemExit("ffmpeg: " + maskiraj(r.stderr[-800:]))
    return info


def iseci(izvor: str, od: str | None, do: str | None, zvuk: bool):
    o, d = sekunde(od), sekunde(do)
    gr = MAX_ZVUK if zvuk else MAX_ISECAK
    if not zvuk and (o is None or d is None):
        raise SystemExit("Za isečak treba i od i do")
    if o is not None and d is not None:
        if d <= o:
            raise SystemExit("do mora biti posle od")
        if d - o > gr:
            raise SystemExit(f"Najviše {gr // 60} min odjednom")
    naziv = f"{'zvuk' if zvuk else 'isecak'}-{ime(izvor.rsplit('/', 1)[-1] if '/' in izvor else izvor)}" \
            f"-{int(o or 0)}-{int(d) if d is not None else 'kraj'}.{'m4a' if zvuk else 'mp4'}"
    izlaz = IZLAZ / naziv
    info, nacin = {}, ""
    if SNIMAK_ID.match(izvor) and delovi(izvor):
        kraj = delovi(izvor)[-1]
        if lokalno(izvor, o or 0.0, d if d is not None else min(kraj[0] + kraj[1], (o or 0) + gr), izlaz, zvuk):
            nacin = "lokalni snimak servera (vreme od početka snimanja, kao u prepisu)"
            info = naslovi().get(izvor, {})
    if not nacin:
        info = preuzmi(izvor, o, d, izlaz, zvuk)
        nacin = "preuzeto sa izvora" + (" preko proxy-ja" if DN.PROXY and ("youtu" in izvor or YT_ID.match(izvor)) else "")
    if not izlaz.exists():
        raise SystemExit("Nema izlaznog fajla")
    tr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(izlaz)],
                        capture_output=True, text=True).stdout.strip()
    return {**info, "fajl": naziv, "izvor": izvor, "od": o, "do": d, "nacin": nacin, "trajanje_s": float(tr or 0),
            "bajtova": izlaz.stat().st_size}


def main(a: list[str]):
    IZLAZ.mkdir(parents=True, exist_ok=True)
    for f in IZLAZ.glob("*"):
        f.unlink(missing_ok=True)
    if not a:
        raise SystemExit(__doc__)
    radnja = a[0]
    if radnja == "spisak":
        rez = spisak()
    elif radnja == "prepis" and len(a) > 1:
        rez = prepis(a[1])
    elif radnja in ("isecak", "zvuk") and len(a) > 1:
        rez = iseci(a[1], a[2] if len(a) > 2 else None, a[3] if len(a) > 3 else None, radnja == "zvuk")
    else:
        raise SystemExit(__doc__)
    rez = json.loads(maskiraj(json.dumps(rez, ensure_ascii=False)))
    (IZLAZ / "rezultat.json").write_text(json.dumps(rez, ensure_ascii=False, indent=1))
    print(json.dumps(rez, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except SystemExit as e:
        if e.code not in (None, 0) and not isinstance(e.code, int):
            IZLAZ.mkdir(parents=True, exist_ok=True)
            (IZLAZ / "rezultat.json").write_text(json.dumps({"greska": maskiraj(str(e.code))}, ensure_ascii=False))
            print("GREŠKA: " + maskiraj(str(e.code)), file=sys.stderr)
            sys.exit(1)
        raise
