"""Videoteka: završna verzija svakog zvaničnog događaja na kanalu @prestonica, po kategorijama.

Daniel, 17.12.2026: svaki događaj (npr. sednica Skupštine grada Beograda) kao poseban video, u videoteci svoje
kategorije, „ne želim nijedan minut više da vidim osim to“, profesionalno montirano, u našem dizajnu i okviru.

Kako radi (posebna usluga „videoteka“ u docker-compose.yml, isti image kao TV, niži prioritet procesora):
  1. Na ~10 min gleda zvanične kanale iz config/videoteka.yaml (YouTube Data API, 1 jedinica po kanalu) i pamti
     završene prenose i snimke sednica iz poslednjih `unazad_sati` sati, svaki sa svojom kategorijom.
  2. Jedan po jedan (prvo prioritet 1, u okviru njega najnoviji): izvor je naš snimak sa servera (/data/snimak/<id>,
     ako je ceo) ili zvanični snimak preuzet preko yt-dlp-a i YT_PROXY.
  3. Prepis: reči iz naših titlova (reci.jsonl, već plaćeno uživo) ili YouTube automatski titl; bez toga
     prepoznavanje tišine. Sve pre prve i posle poslednje reči se seče, svaka tišina duža od `pauza_s` takođe,
     a na mestu pauze ide kartica „Nastavak u 14:32“.
  4. Claude iz prepisa pravi naslov, opis, poglavlja po govornicima i imena govornika (samo izgovorena imena).
  5. Montaža: naš uvod, snimak u okviru (logo, kategorija, događaj, datum; ime govornika kad uzme reč),
     kartice pauza, odjava. Grafiku crta Chromium (naši fontovi), sve ostalo ffmpeg.
  6. Otpremanje na @prestonica (Google dozvola kao naslov.py), sličica po šablonu događaja, plejlista
     „Videoteka · <kategorija>“. Sa privatnošću „javno“ sirovi snimak prenosa događaja (dogadjaji.py) ide na
     „neizlistano“: ostaje dostupan preko linka, ali u kanalu je samo završna verzija. Ništa se ne briše.
  7. Međufajlovi se brišu kad je video otpremljen; plan montaže (plan.json) ostaje u /data/videoteka/gotovo/.

Ručno (u kontejneru):  python3 /tv/videoteka.py petlja | spisak | obradi <id> [--bez-otpremanja] [--ponovo] [--javno]
                       | obrisi <youtube id> (prvo arhiva u /data/videoteka/arhiva, pa brisanje) | javno
Režim: promenljiva VIDEOTEKA = javno | neizlistano | privatno | 0 (isključeno); inače `privatnost` iz konfiguracije.
"""
from __future__ import annotations

import html
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tisina as IT  # noqa: E402
import imena as IM  # noqa: E402
import dnevnik as DN  # noqa: E402  ytdlp() i ff_proxy() sa proxy-jem
from naslov import Naslov  # noqa: E402  Google dozvola (/data/yt-oauth.json)

log = logging.getLogger("videoteka")
TZ = ZoneInfo("Europe/Belgrade")
OSNOVA = Path(__file__).resolve().parent
PODACI = Path(os.environ.get("PODACI", "/data"))
RAD = PODACI / "videoteka"
STANJE = RAD / "stanje.json"
KONFIG = Path(os.environ.get("VIDEOTEKA_KONFIG", "/config/videoteka.yaml"))
FONTOVI = OSNOVA / "program" / "fonts" / "fonts.css"
ZVUCI = OSNOVA / "program" / "zvuk"
API = "https://www.googleapis.com/youtube/v3"
PRIVATNOST = {"javno": "public", "neizlistano": "unlisted", "privatno": "private"}
MODEL = os.environ.get("MODEL", "claude-sonnet-5-5")

# Daniel 17.12.2026 23:43: snimak preko celog ekrana, donja Prestonica traka od ivice do ivice, gore levo znak
# Prestonica TV (kao Skupština uživo), titl reč po reč UVEK (strani govor preveden). Video bez titla se ne objavljuje.
W, H = 1920, 1080
UVOD_S, PAUZA_S, KRAJ_S, IME_S = 6.0, 3.0, 6.0, 10.0
KODIRANJE = ["-c:v", "libx264", "-preset", os.environ.get("VIDEOTEKA_PRESET", "veryfast"), "-crf", "21",
             "-pix_fmt", "yuv420p", "-r", "30", "-g", "60", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
NITI = os.environ.get("VIDEOTEKA_NITI", "3")
# isti lanac zvuka kao snimač TV-a (rezija.ZVUK): RNNoise + blago izjednačavanje; naši snimci ga već imaju
ZVUK = os.environ.get("ZVUK_FILTER", f"highpass=f=80,arnndn=m={OSNOVA / 'modeli' / 'sh.rnnn'},"
                      "dynaudnorm=f=500:g=31:p=0.6:m=4,alimiter=limit=0.7:level=disabled")

CIR = str.maketrans({**dict(zip("абвгдђежзијклљмнњопрстћуфхцчџшАБВГДЂЕЖЗИЈКЛЉМНЊОПРСТЋУФХЦЧЏШ",
                                ["a", "b", "v", "g", "d", "đ", "e", "ž", "z", "i", "j", "k", "l", "lj", "m", "n", "nj", "o", "p",
                                 "r", "s", "t", "ć", "u", "f", "h", "c", "č", "dž", "š", "A", "B", "V", "G", "D", "Đ", "E", "Ž",
                                 "Z", "I", "J", "K", "L", "Lj", "M", "N", "Nj", "O", "P", "R", "S", "T", "Ć", "U", "F", "H", "C",
                                 "Č", "Dž", "Š"]))})


def latinica(t: str) -> str:
    return (t or "").translate(CIR)


def sad() -> datetime:
    return datetime.now(timezone.utc)


def datum(t: datetime) -> str:
    t = t.astimezone(TZ)
    return f"{t.day}. {t.month}. {t.year}."


def hms(s: float) -> str:
    s = int(round(s))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def skrati(t: str, n: int) -> str:
    t = re.sub(r"\s+", " ", t or "").strip(" -|:")
    return t if len(t) <= n else t[: n - 1].rsplit(" ", 1)[0].rstrip(" ,-–:") + "…"


def trajanje_iso(d: str) -> float:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return 0.0
    dd, h, mi, s = (int(x or 0) for x in m.groups())
    return dd * 86400 + h * 3600 + mi * 60 + s


def ff(*a: str, timeout: int = 7200) -> subprocess.CompletedProcess:
    return subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *a],
                          capture_output=True, text=True, timeout=timeout)


def trajanje_fajla(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True, timeout=120)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def konfig() -> dict:
    k = yaml.safe_load(KONFIG.read_text()) if KONFIG.exists() else {}
    k = k or {}
    k.setdefault("kategorije", [])
    return k


def rezim(k: dict) -> str:
    return (os.environ.get("VIDEOTEKA") or str(k.get("privatnost") or "neizlistano")).lower()


# ====================================================================== 1. pronalaženje događaja
def kategorija(k: dict, cid: str, naslov: str, prenos: bool, trajanje: float) -> dict | None:
    for c in k["kategorije"]:
        kanali = c["kanal"] if isinstance(c["kanal"], list) else [c["kanal"]]
        if cid not in kanali:
            continue
        if c.get("naslov") and not re.search(c["naslov"], naslov, re.I):
            continue
        if c.get("ne") and re.search(c["ne"], naslov, re.I):
            continue
        if c.get("samo_prenosi") and not prenos:
            continue
        if trajanje < 60 * float(c.get("min_min", k.get("min_trajanje_min", 5))):
            continue
        return c
    return None


def pronadji(st: dict, k: dict):
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key:
        return
    granica = sad() - timedelta(hours=float(k.get("unazad_sati", 36)))
    kanali = []
    for c in k["kategorije"]:
        for cid in (c["kanal"] if isinstance(c["kanal"], list) else [c["kanal"]]):
            if cid not in kanali:
                kanali.append(cid)
    for cid in kanali:
        try:
            r = requests.get(f"{API}/playlistItems", timeout=20, params={
                "part": "contentDetails", "playlistId": "UU" + cid[2:], "maxResults": 15, "key": key})
            ids = [it["contentDetails"]["videoId"] for it in r.json().get("items", [])
                   if datetime.fromisoformat(it["contentDetails"].get("videoPublishedAt", "1970-01-01T00:00:00Z")
                                             .replace("Z", "+00:00")) > granica - timedelta(hours=24)]
            ids = [i for i in ids if i not in st["v"]]
            if not ids:
                continue
            r = requests.get(f"{API}/videos", timeout=20, params={
                "part": "snippet,contentDetails,liveStreamingDetails", "id": ",".join(ids), "key": key})
            for it in r.json().get("items", []):
                sn, ls = it["snippet"], it.get("liveStreamingDetails") or {}
                if sn.get("liveBroadcastContent") != "none":
                    continue                       # još traje ili je zakazan: sledeći krug
                prenos = bool(ls.get("actualStartTime"))
                kraj = ls.get("actualEndTime") or sn.get("publishedAt")
                kraj_t = datetime.fromisoformat(kraj.replace("Z", "+00:00"))
                if kraj_t < granica:
                    continue
                dur = trajanje_iso(it["contentDetails"].get("duration", ""))
                naslov = sn.get("title", "")
                c = kategorija(k, cid, naslov, prenos, dur)
                if not c:
                    continue
                poc = ls.get("actualStartTime") or sn.get("publishedAt")
                m = re.search(r"(\d{1,2})\.\s?(\d{1,2})\.\s?(20\d\d)", naslov)
                if m and not ls.get("actualStartTime"):   # otpremljen snimak: datum događaja je u naslovu, ne datum otpremanja
                    try:
                        poc = datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)), 12, tzinfo=TZ).isoformat()
                    except ValueError:
                        pass
                st["v"][it["id"]] = {
                    "id": it["id"], "kanal": cid, "izvor": sn.get("channelTitle", ""), "naslov": naslov,
                    "opis": sn.get("description", "")[:3000], "kat": c["id"], "prenos": prenos,
                    "pocetak": poc.replace("Z", "+00:00"), "kraj": kraj_t.isoformat(), "trajanje": dur,
                    "status": "ceka", "pokusaji": 0, "dodat": sad().isoformat()}
                log.info("Videoteka: novi događaj %s [%s] %s (%s)", it["id"], c["id"], latinica(naslov)[:90], hms(dur))
        except Exception as e:
            log.info("Videoteka kanal %s: %s", cid, e)


# ====================================================================== 2. izvor
class BotBlok(Exception):
    pass


def lokalni_snimak(vid: str) -> tuple[Path | None, float]:
    d = PODACI / "snimak" / vid
    m = d / "izvor.m3u8"
    if not m.exists():
        return None, 0.0
    t = sum(float(x[8:].split(",")[0]) for x in m.read_text().splitlines() if x.startswith("#EXTINF:"))
    return d, t


def pripremi_izvor(x: dict, rd: Path) -> tuple[Path, bool]:
    """(mp4, nas_snimak). Naš snimak sa servera ako je ceo (već ima RNNoise zvuk i reči titla), inače zvaničan."""
    izv = rd / "izvor.mp4"
    d, t = lokalni_snimak(x["id"])
    if d and t >= 0.95 * x["trajanje"]:
        if izv.exists() and (rd / "lokalni").exists() and abs(trajanje_fajla(izv) - t) <= 0.03 * t:
            return izv, True
        izv.unlink(missing_ok=True)
        (rd / "lokalni").unlink(missing_ok=True)
        dobro = spoji_lokalni(d, rd, izv, t)
        if dobro:
            (rd / "lokalni").write_text(str(d))
            return izv, True
        izv.unlink(missing_ok=True)
        log.warning("Videoteka: naš snimak %s se ne može spojiti u ceo fajl, uzimam zvaničan", x["id"])
    if izv.exists() and trajanje_fajla(izv) >= 0.97 * x["trajanje"]:
        return izv, False
    slobodno = shutil.disk_usage(PODACI).free
    potrebno = x["trajanje"] * 1.2e6        # ~1 MB/s za 1080p izvor + montažu
    if slobodno < potrebno + 15e9:
        raise RuntimeError(f"malo mesta na disku ({slobodno / 1e9:.0f} GB slobodno)")
    r = ytdlp_preuzmi("--no-warnings", "--no-progress", "-f",
                      "bv*[height<=1080][vcodec^=avc1]+ba[acodec^=mp4a]/b[height<=1080]/b",
                      "--merge-output-format", "mp4", "-o", str(izv), f"https://www.youtube.com/watch?v={x['id']}")
    if r.returncode or not izv.exists():
        greska = (r.stderr or "").strip()
        if BOT.search(greska):
            raise BotBlok("nova adresa" if DN.rotiraj_proxy() else "")
        raise RuntimeError("preuzimanje: " + DN_maskiraj(greska)[-300:])
    return izv, False


def spoji_lokalni(d: Path, rd: Path, izv: Path, t: float) -> bool:
    """Spaja delove našeg HLS snimka u jedan mp4 na vremenskoj osi spiska (EXTINF), istoj na kojoj su reči titla.
    Snimač posle prekida nastavlja isti spisak (append_list) a vremenske oznake kreću ispočetka; običan remux
    spiska tada daje fajl pogrešne dužine (19.12.: sednica od 2:26 ispala „manje od 2 minuta govora“).
    Concat sa zadatim trajanjem svakog dela slaže delove redom, bez obzira na njihove oznake."""
    redovi, dur = ["ffconcat version 1.0"], None
    for l in (d / "izvor.m3u8").read_text().splitlines():
        if l.startswith("#EXTINF:"):
            dur = float(l[8:].split(",")[0])
        elif l and not l.startswith("#") and dur is not None:
            f = d / l.strip()
            if f.exists():
                redovi += [f"file '{f}'", f"duration {dur:.6f}"]
            dur = None
    lista = rd / "delovi.ffconcat"
    lista.write_text("\n".join(redovi) + "\n")
    r = ff("-f", "concat", "-safe", "0", "-i", str(lista), "-map", "0:v:0", "-map", "0:a:0", "-c", "copy",
           "-avoid_negative_ts", "make_zero", "-movflags", "+faststart", str(izv))
    if r.returncode:
        log.warning("Videoteka: spajanje našeg snimka: %s", r.stderr[-300:])
        return False
    dobijeno = trajanje_fajla(izv)
    log.info("Videoteka: naš snimak spojen, %s od %s po spisku (%d delova)", hms(dobijeno), hms(t), len(redovi) // 2)
    return abs(dobijeno - t) <= 0.03 * t


BOT = re.compile(r"not a bot|cookies|confirm you", re.I)


def ytdlp_preuzmi(*a: str, timeout: int = 4 * 3600) -> subprocess.CompletedProcess:
    """yt-dlp preko stalne kućne adrese (YT_PROXY); ako YouTube nju blokira, isti poziv još jednom preko rezervne
    adrese koja se smenjuje (YT_PROXY_REZERVA). Tako preuzimanje ne čeka da blokada prođe."""
    r = subprocess.run(DN.ytdlp(*a), capture_output=True, text=True, timeout=timeout)
    if r.returncode and BOT.search(r.stderr or "") and DN.REZERVA:
        log.info("Videoteka: YouTube blokira stalnu adresu, preuzimam preko rezervne kućne adrese")
        r = subprocess.run(DN.ytdlp(*a, px=DN.rezerva_proxy()), capture_output=True, text=True, timeout=timeout)
        if r.returncode:
            log.warning("Videoteka: ni rezervna adresa nije prošla: %s", DN_maskiraj(r.stderr or "")[-200:])
        # potrošnja plaćenog saobraćaja (po GB): veličina preuzetog, zapis u /data/videoteka/rezerva.jsonl
        izlaz = a[a.index("-o") + 1] if "-o" in a else ""
        mb = sum(f.stat().st_size for f in Path(izlaz).parent.glob(Path(izlaz).name + "*") if f.is_file()) / 1e6 if izlaz else 0
        url = next((x for x in a if "youtube.com/" in x), "")
        try:
            with open(RAD / "rezerva.jsonl", "a") as f:
                f.write(json.dumps({"t": sad().isoformat(timespec="seconds"), "url": url, "mb": round(mb), "ok": not r.returncode}) + "\n")
        except Exception:
            pass
        log.info("Videoteka: rezervna adresa potrošila oko %.0f MB", mb)
    return r


def DN_maskiraj(s: str) -> str:
    return DN.maskiraj(s)


# ====================================================================== 3. reči i govor
def reci_lokalne(d: Path) -> list[tuple[float, float, str]]:
    f = d / "reci.jsonl"
    out = []
    if f.exists():
        for red in f.read_text().splitlines():
            try:
                b = json.loads(red)
            except Exception:
                continue
            out += [(float(w["s"]), float(w["e"]), latinica(w["t"])) for w in b.get("reci", [])]
    return sorted(out)


def reci_youtube(vid: str, rd: Path) -> list[tuple[float, float, str]]:
    """YouTube automatski titl (json3: reči sa vremenom), besplatno; za sednice ga YouTube obično pravi."""
    for f in rd.glob("titl*.json3"):
        f.unlink()
    ytdlp_preuzmi("--no-warnings", "--skip-download", "--write-auto-subs", "--write-subs", "--sub-langs",
                  "sr,sr-Latn,sr-orig,hr,bs,en", "--sub-format", "json3", "-o", str(rd / "titl"),
                  f"https://www.youtube.com/watch?v={vid}", timeout=300)
    fajlovi = sorted(rd.glob("titl*.json3"), key=lambda p: (".sr" not in p.name, p.name))
    if not fajlovi:
        return []
    out = []
    for e in json.loads(fajlovi[0].read_text()).get("events", []):
        t0 = e.get("tStartMs", 0) / 1000
        segs = [s for s in e.get("segs") or [] if (s.get("utf8") or "").strip()]
        for i, s in enumerate(segs):
            a = t0 + s.get("tOffsetMs", 0) / 1000
            b = t0 + (segs[i + 1].get("tOffsetMs", 0) / 1000 if i + 1 < len(segs) else e.get("dDurationMs", 2000) / 1000)
            out.append((a, max(a + 0.2, b), latinica(s["utf8"].strip())))
    return sorted(out)


def jezici_whispera(rd: Path) -> list[tuple[float, str]]:
    f = rd / "whisper.jsonl"
    if not f.exists():
        return []
    return [(g["od"], g.get("jezik", "sr")) for g in (json.loads(x) for x in f.read_text().splitlines() if x.strip())]


def reci_whisper(izv: Path, rd: Path, jezik: str = "sr", uvod: str = "") -> list[tuple[float, float, str]]:
    """Prepis na serveru (faster-whisper „small“, int8, bez troška): kad nema naših titlova ni YouTube titla.
    Ide po 20 minuta (cela sednica od 5 h u memoriji bila bi 1 GB), sa VAD-om, reči sa vremenom.
    Međurezultat se čuva u rd/whisper.jsonl, pa se posle prekida nastavlja."""
    try:
        import numpy as np
        from faster_whisper import WhisperModel
    except ImportError:
        log.info("Videoteka: faster-whisper nije instaliran, prepis preskočen")
        return []
    f = rd / "whisper.jsonl"
    gotovo = [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.exists() else []
    out = [tuple(w) for g in gotovo for w in g["reci"]]
    od = gotovo[-1]["do"] if gotovo else 0.0
    kraj = trajanje_fajla(izv)
    if od >= kraj - 1:
        return out
    # large-v3-turbo: titl mora da bude čitljiv (small je na sednici pisao „tektuškom oddaču“); ~0,3x realnog vremena
    model = WhisperModel(os.environ.get("VIDEOTEKA_WHISPER", "large-v3-turbo"), device="cpu", compute_type="int8",
                         cpu_threads=int(NITI), download_root=str(PODACI / "modeli" / "whisper"))
    KOMAD = 1200.0
    while od < kraj - 1:
        r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-ss", f"{od:.1f}", "-t", f"{KOMAD:.0f}", "-i", str(izv),
                            "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True, timeout=900)
        zvuk = np.frombuffer(r.stdout, dtype=np.float32)
        reci, jez = [], jezik
        if len(zvuk) > 16000:
            seg, info = model.transcribe(zvuk, language=None if jezik == "auto" else jezik, word_timestamps=True, vad_filter=True,
                                      vad_parameters={"min_silence_duration_ms": 1500}, beam_size=1,
                                      condition_on_previous_text=False, initial_prompt=uvod or None)
            for sg in seg:
                for w in sg.words or []:
                    reci.append([round(float(od + w.start), 2), round(float(od + w.end), 2), latinica(w.word.strip())])
            jez = getattr(info, "language", None) or jezik
        do = min(kraj, od + KOMAD)
        with open(f, "a") as fh:
            fh.write(json.dumps({"od": od, "do": do, "jezik": jez, "reci": reci}, ensure_ascii=False) + "\n")
        out += [tuple(w) for w in reci]
        log.info("Videoteka: prepis %s / %s", hms(do), hms(kraj))
        od = do
    del model                 # ~1,5 GB; montaža posle treba memoriju
    import gc
    gc.collect()
    return out


def govor_iz_tisine(izv: Path) -> list[tuple[float, float]]:
    """Bez prepisa: govor = sve što nije tišina duža od 6 s (sala bez govora je tiha, šum skida RNNoise)."""
    r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(izv), "-vn", "-af",
                        "highpass=f=200,lowpass=f=3500,silencedetect=n=-38dB:d=6", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=7200)
    tis, poc = [], None
    for m in re.finditer(r"silence_(start|end): ([\d.]+)", r.stderr):
        if m.group(1) == "start":
            poc = float(m.group(2))
        elif poc is not None:
            tis.append((poc, float(m.group(2))))
            poc = None
    kraj = trajanje_fajla(izv)
    if poc is not None:
        tis.append((poc, kraj))
    gov, t = [], 0.0
    for a, b in tis:
        if a > t:
            gov.append((t, a))
        t = b
    if t < kraj:
        gov.append((t, kraj))
    return gov


def pokrivenost(reci: list[tuple[float, float, str]], kraj: float) -> float:
    """Deo snimka (prozori od 5 min) u kom prepis ima reči. Naš titl sa reprize ili delimičan YouTube titl
    pokrivaju samo komad snimka; tada se pravi ceo prepis (whisper), inače bi se „sav govor“ sveo na taj komad."""
    if kraj <= 0 or not reci:
        return 0.0
    n = max(1, int(kraj // 300) + 1)
    broj = [0] * n
    for a, _, _ in reci:
        if 0 <= a <= kraj:
            broj[min(n - 1, int(a // 300))] += 1
    return sum(1 for b in broj if b >= 3) / n


def blokovi(govor: list[tuple[float, float]], pauza: float, kraj: float) -> list[tuple[float, float]]:
    """Delovi koji ostaju: govor spojen preko pauza kraćih od `pauza` s, sa malo vazduha na ivicama.
    Kratki usamljeni delovi na početku i kraju (proba mikrofona, „dobar dan“ pre početka) otpadaju."""
    if not govor:
        return []
    bl = [list(govor[0])]
    for a, b in govor[1:]:
        if a - bl[-1][1] <= pauza:
            bl[-1][1] = max(bl[-1][1], b)
        else:
            bl.append([a, b])
    while len(bl) > 1 and bl[0][1] - bl[0][0] < 25 and bl[1][0] - bl[0][1] > 180:
        bl.pop(0)
    while len(bl) > 1 and bl[-1][1] - bl[-1][0] < 25 and bl[-1][0] - bl[-2][1] > 180:
        bl.pop()
    return [(max(0.0, a - 1.5), min(kraj, b + 2.5)) for a, b in bl if b - a >= 4]


class Mapa:
    """Vreme u izvorniku -> vreme u završnom videu (uvod + delovi + kartice pauza)."""

    def __init__(self, bl: list[tuple[float, float]]):
        self.bl, self.poc, t = bl, [], UVOD_S
        for i, (a, b) in enumerate(bl):
            if i:
                t += PAUZA_S
            self.poc.append(t)
            t += b - a
        self.ukupno = t + KRAJ_S

    def u(self, s: float) -> float:
        for (a, b), p in zip(self.bl, self.poc):
            if s < a:
                return p
            if s <= b:
                return p + s - a
        return self.poc[-1] + self.bl[-1][1] - self.bl[-1][0]


# ====================================================================== 4. Claude: naslov, opis, poglavlja, govornici
def prepis_tekst(reci: list[tuple[float, float, str]], bl: list[tuple[float, float]], korak: float = 20.0) -> str:
    redovi, kljuc, buf = [], None, []
    for a, _, t in reci:
        if not any(x - 1 <= a <= y + 1 for x, y in bl):
            continue
        k = int(a // korak)
        if k != kljuc and buf:
            redovi.append(f"[{int(kljuc * korak)}] " + " ".join(buf))
            buf = []
        kljuc = k
        buf.append(t)
    if buf:
        redovi.append(f"[{int(kljuc * korak)}] " + " ".join(buf))
    return "\n".join(redovi)


def opisi(x: dict, kat: dict, reci, bl, imena: IM.Imena | None = None) -> dict:
    from rezija import claude          # isti poziv kao TV (alat „odgovor“, popravka JSON-a)
    tekst = prepis_tekst(reci, bl) or "(prepis nije dostupan: koristi samo zvaničan naslov i opis; poglavlja i govornici prazni)"
    if len(tekst) > 380_000:          # ~95k tokena: ravnomerno proređeno
        korak_r = -(-len(tekst) // 380_000)
        tekst = "\n".join(tekst.splitlines()[::korak_r])
    poc = datetime.fromisoformat(x["pocetak"]).astimezone(TZ)
    spisak = ("Tačno pisanje imena (samo za pravopis; ko nije pomenut u prepisu, ne pominje se): "
              + ", ".join(imena.spisak()) + "\n") if imena and imena.spisak() else ""
    j = None
    try:
        j = claude(
            f"Zvanični snimak: {latinica(x['naslov'])}\nKanal: {x['izvor']}\nKategorija videoteke: {kat['naziv']}\n"
            f"Datum: {datum(poc)}\nZvaničan opis: {latinica(x.get('opis', ''))[:2000]}\n{spisak}\n"
            "Ispod je prepis snimka po delovima od 20 s; broj u zagradi je sekunda od početka snimka.\n"
            "Pravi završnu verziju za videoteku YouTube kanala Prestonica (vesti iz Beograda i Srbije). "
            "Sve na srpskom, latinicom, ekavski. Samo činjenice iz prepisa i zvaničnog naslova, bez ocena i bez "
            "izmišljanja. Ime osobe samo ako je izgovoreno u prepisu (predsedavajući daje reč, govornik se "
            "predstavi); funkcija samo ako je izgovorena ili je u zvaničnom naslovu. Ne pogađaj po glasu. "
            "Procenat ili broj glasova navedi samo ako je u prepisu jasan i slaže se sa ostalim brojkama; inače ga izostavi.\n"
            "Vrati JSON:\n"
            '{"tema": "do 60 znakova, najvažnija konkretna stvar (zakon, budžet, ime, broj), npr. Budžet Beograda za 2027.",'
            ' "dogadjaj": "do 55 znakova, šta je događaj, npr. Sednica Skupštine grada Beograda ili Odbor za finansije",'
            ' "red1": "1 do 2 reči za sličicu, npr. Budžet", "red2": "do 16 znakova, npr. Beograda 2027",'
            ' "opis": "3 do 5 rečenica: o čemu se radilo, ko je govorio, šta je odlučeno",'
            ' "poglavlja": [{"t": sekunda, "naslov": "do 60 znakova: ime i tema, npr. Aleksandar Šapić o budžetu"}]'
            ' (svaka promena govornika ili tačke dnevnog reda, hronološki, najviše 60),'
            ' "tacke": [{"t": sekunda kad tačka počinje, "naslov": "do 80 znakova, tačka dnevnog reda kako je izgovorena"}]'
            ' (samo tačke dnevnog reda koje predsedavajući najavi, hronološki, najviše 15; prazno ako ih nema),'
            ' "govornici": [{"t": sekunda kad počinje da govori, "ime": "Ime Prezime", "uloga": "funkcija ili stranka, do 45 znakova, ili prazno"}]'
            ' (samo izgovorena imena; isti govornik ponovo samo kad ponovo uzme reč),'
            ' "oznake": ["do 10 kratkih oznaka za pretragu, malim slovima"]}\n\n' + tekst,
            MODEL, 8000)
    except Exception as e:
        log.info("Videoteka Claude: %s", e)
    j = j or {}
    if not j.get("tema"):
        n = re.sub(r"\s*[-|,]?\s*\d{1,2}\.\s?\d{1,2}\.\s?\d{4}\.?", "", latinica(x["naslov"])).strip(" -|")
        j.update(tema=skrati(n, 60), dogadjaj=kat["naziv"].split("·")[-1].strip(), red1=skrati(n, 14), red2="",
                 opis="", poglavlja=[], govornici=[], oznake=[])
    return j


# ====================================================================== 5. grafika (Chromium, naši fontovi)
ZNAK = ('<svg class="mk" viewBox="0 0 100 100"><circle cx="50" cy="50" r="50" fill="#0d1730"/>'
        '<circle cx="50" cy="50" r="45.3" fill="none" stroke="#fff" stroke-width="1.3"/>'
        '<path fill="#fff" fill-rule="evenodd" d="M32 29.6H48.4C55.6 29.6 60.2 33.3 60.2 39.1C60.2 45 55.5 48.7 48.2 '
        '48.7H42.7V61.5H47.2V63.5H32V61.5H37.4V31.6H32ZM42.7 31.6V46.7H47.7C52.4 46.7 54.8 43.9 54.8 39.1C54.8 34.4 '
        '52.4 31.6 47.7 31.6Z"/><circle cx="64.2" cy="58.6" r="3.6" fill="#d62638"/>'
        '<rect x="33" y="69.8" width="24.2" height="2.3" fill="#fff"/><rect x="57.2" y="69.8" width="9.8" height="2.3" fill="#d62638"/></svg>')
ZNAK_TV = ZNAK.replace('class="mk"', 'class="mark"')

# kartice (uvod, pauza, odjava): ceo ekran, teget
CSS = """html,body{margin:0;width:1920px;height:1080px;overflow:hidden;background:#0d1730}
*{box-sizing:border-box}
.s{position:relative;width:1920px;height:1080px;color:#fff;font-family:"Inter Tight",sans-serif;-webkit-font-smoothing:antialiased;
 background:radial-gradient(1200px 820px at 80% 18%,#1c2f68 0,#0d1730 55%,#060b1a 100%);overflow:hidden}
.s::after{content:"";position:absolute;right:-300px;top:-300px;width:1150px;height:1150px;border-radius:50%;border:2px solid rgba(255,255,255,.06);
 box-shadow:0 0 0 90px rgba(255,255,255,.015),0 0 0 180px rgba(255,255,255,.01)}
.mk{display:block;flex:none}
.lock{position:absolute;left:120px;top:84px;display:flex;align-items:center;gap:22px}.lock .mk{width:92px;height:92px}
.wm{display:flex;flex-direction:column;gap:10px}.wm b{font:800 40px/1 "Playfair Display",Georgia,serif;letter-spacing:.01em}
.wm b i{font-style:normal;color:#d62638}.wm span{display:flex;align-items:center;gap:12px;font:700 19px/1 "Inter Tight";letter-spacing:.5em}
.ul{display:block;height:4px;width:var(--w,150px);background:linear-gradient(90deg,#fff 0 72%,#d62638 72% 100%);border-radius:1px}
.chip{display:inline-block;background:#d62638;font:800 30px/1 "Inter Tight";letter-spacing:.14em;padding:14px 22px 13px;text-transform:uppercase}
.big{font:800 96px/1.02 "Inter Tight";letter-spacing:-.01em;text-wrap:balance}
.mid{font:600 40px/1.25 "Inter Tight";color:#96a8ce}
.dt{font:700 26px/1 "Inter Tight";letter-spacing:.2em;color:#96a8ce;text-transform:uppercase}
.lst{margin:34px 0 0;padding:0;list-style:none;font:600 30px/1.3 "Inter Tight";color:#dbe2f3}
.lst li{display:flex;gap:18px;margin-top:12px}.lst li b{color:#ff5468;font-weight:800;min-width:34px}
"""

# grafika preko snimka: isti tv.css kao program uživo (Skupština), providna pozadina
TV_CSS = OSNOVA / "program" / "tv.css"
CSS_PREKO = """html,body{margin:0;width:1920px;height:1080px;overflow:hidden;background:transparent!important}
.ptv{background:transparent!important}
.ptv *{animation:none!important;transition:none!important}
.ptv .since{top:178px;left:@PL@px;background:none;backdrop-filter:none;padding:0;height:auto}
.ptv .bug{top:52px}
.ptv .bugbg{position:absolute;left:56px;top:34px;width:@BW@px;height:200px;border-radius:20px;
  background:linear-gradient(180deg,rgba(13,23,48,.94),rgba(9,16,36,.94));box-shadow:0 14px 40px -12px rgba(0,0,0,.6),inset 0 0 0 1px rgba(255,255,255,.08)}
.ptv .stat .clk{min-width:136px;height:100%}
.ptv .srcn{top:148px;bottom:auto;font-size:18px;text-shadow:0 2px 8px rgba(0,0,0,.8)}
.ptv .tick .lab{width:@LAB@px;padding-right:20px;white-space:nowrap;overflow:hidden}
.ptv .tick .url{width:@URL@px;justify-content:flex-end}
.ptv .l3{bottom:248px}
.ptv .l3 .nm .kick{display:block;font:800 20px/1 "Inter Tight";letter-spacing:.16em;color:#d62638;margin-bottom:10px}
.ptv .l3 .nm .tx{display:flex;flex-direction:column;min-width:0}
.ptv .l3 .nm.tk b{white-space:normal;font-size:40px;line-height:1.12;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
"""
TRAKA_LAB, TRAKA_URL, TRAKA_Y0, TRAKA_H = 470, 300, 1080 - 78 + 4, 74   # pokretna traka: između natpisa i adrese
PLOCA = (0, 520, 1500, 320)        # isečak (x, y, š, v) u kom stoji natpis sa imenom (l3 na bottom 248)
SAT_XY = (1920 - 96 - 68, 102)     # sredina polja za sat u gornjem desnom uglu (.stat .clk)


def crtaj(telo: str, png: Path, klasa: str = "", preko: bool = False, sirina_bug: int = 640):
    if preko:
        css = (CSS_PREKO.replace("@LAB@", str(TRAKA_LAB)).replace("@URL@", str(TRAKA_URL))
               .replace("@PL@", "96").replace("@BW@", str(sirina_bug)))
        stranica = (f'<!DOCTYPE html><html><head><meta charset="utf-8"><link rel="stylesheet" href="{FONTOVI.as_uri()}">'
                    f'<link rel="stylesheet" href="{TV_CSS.as_uri()}"><style>{css}</style></head>'
                    f'<body><div class="ptv">{telo}</div></body></html>')
    else:
        stranica = (f'<!DOCTYPE html><html><head><meta charset="utf-8"><link rel="stylesheet" href="{FONTOVI.as_uri()}">'
                    f'<style>{CSS}</style></head><body><div class="s {klasa}">{telo}</div></body></html>')
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "s.html"
        f.write_text(stranica)
        subprocess.run([os.environ.get("CHROMIUM", "chromium"), "--headless=new", "--no-sandbox", "--disable-gpu",
                        "--hide-scrollbars", "--force-device-scale-factor=1", "--window-size=1920,1080",
                        "--allow-file-access-from-files", "--virtual-time-budget=4000", "--default-background-color=00000000",
                        f"--user-data-dir={d}/p", f"--screenshot={png}", f.as_uri()], capture_output=True, timeout=90)
    if not png.exists():
        raise RuntimeError("Chromium nije nacrtao " + png.name)


def lock(tv: str = "VIDEOTEKA") -> str:
    return f'<div class="lock">{ZNAK}<div class="wm"><b>PRESTONICA<i>.</i></b><span>{tv}<i class="ul"></i></span></div></div>'


def izvor_tekst(x: dict) -> str:
    return {"UCghngrfQwzJ4aaPZ-UgNIZQ": "zvanični prenos Narodne skupštine"}.get(x.get("kanal", ""), f"zvanični kanal {x['izvor']}")


def grafika(rd: Path, kat: dict, meta: dict, dan: str, x: dict, ploce: list[dict], pauze: list[str],
            kadar: Path | None = None) -> dict:
    e = html.escape
    g = rd / "grafika"
    g.mkdir(exist_ok=True)
    out = {}
    # uvod i odjava: kadar iz sale, zamućen i zatamnjen, ispod teksta (isti motiv kao sličica)
    poz = (f'<div style="position:absolute;inset:-40px;background:url({kadar.as_uri()}) center/cover;filter:blur(18px) '
           f'brightness(.55)"></div><div style="position:absolute;inset:0;background:linear-gradient(90deg,rgba(6,11,26,.97) 0,'
           f'rgba(13,23,48,.86) 55%,rgba(13,23,48,.55) 100%)"></div>') if kadar and kadar.exists() else ""
    tacke = [t for t in (meta.get("tacke") or []) if t.get("naslov")][:5]
    lista = ("<ol class=lst>" + "".join(f"<li><b>{i + 1}.</b><span>{e(skrati(latinica(str(t['naslov'])), 90))}</span></li>"
                                         for i, t in enumerate(tacke)) + "</ol>") if tacke else ""
    out["uvod"] = g / "uvod.png"
    crtaj(f"""{poz}{lock("TV")}<div style="position:absolute;left:120px;top:{280 if lista else 330}px;width:1560px">
<div class="chip">{e(kat['naziv'])}</div>
<div class="big" style="margin-top:40px;font-size:{84 if lista else 96}px">{e(meta['tema'])}</div>
<div class="mid" style="margin-top:26px">{e(meta['dogadjaj'])}</div>{lista}</div>
<div class="dt" style="position:absolute;left:120px;bottom:96px">{e(dan)} · ceo snimak, bez pauza, sa titlovima</div>""", out["uvod"])
    out["kraj"] = g / "kraj.png"
    crtaj(f"""{poz}{lock("TV")}<div style="position:absolute;left:120px;top:360px;width:1500px">
<div class="big">Hvala što ste uz Prestonicu</div>
<div class="mid" style="margin-top:34px">Svi događaji na jednom mestu: Videoteka · {e(kat['naziv'])}</div>
<div class="chip" style="margin-top:56px">Pretplatite se · prestonica.rs</div></div>""", out["kraj"])

    # stalna grafika preko snimka: znak Prestonica TV gore levo, SNIMAK + vreme sednice gore desno,
    # donja traka od ivice do ivice (natpis kategorije, pokretni red sa podacima, adresa)
    out["preko"] = g / "preko.png"
    sat = '<div class="clk"></div>' if x.get("prenos") else ""
    from PIL import ImageFont
    sirina_bug = int(min(1300, max(470, 40 + 21 + ImageFont.truetype(str(TTF / "InterTight-SemiBold.ttf"), 22)
                                   .getlength(f"{meta['dogadjaj']} · {dan}") + 44)))
    crtaj(f"""<div class="shade"></div><div class="bugbg"></div>
<div class="bug">{ZNAK_TV}<div class="wm"><b>PRESTONICA<i>.</i></b><span>TV<i class="uline"></i></span></div></div>
<div class="since rec"><i></i><span>{e(meta['dogadjaj'])} · {e(dan)}</span></div>
<div class="stat"><div class="pill am"><i></i><span>SNIMAK</span></div>{sat}</div>
<div class="srcn">Snimak: {e(izvor_tekst(x))}</div>
<div class="tick"><div class="lab">{ZNAK_TV}{e(kat.get('traka') or 'VIDEOTEKA')}</div><div class="run"></div><div class="url">prestonica.rs</div></div>""",
          out["preko"], preko=True, sirina_bug=sirina_bug)
    out["red"] = pokretni_red(g / "red.png", kat, meta, dan, ploce)

    # natpisi: ime i funkcija govornika kad uzme reč, tačka dnevnog reda kad počne
    for i, p in enumerate(ploce):
        f = g / f"ploca{i:03d}.png"
        if p["vrsta"] == "ime":
            ime = e(p["ime"])
            telo = (f'<div class="l3"><div class="nm {"long" if len(p["ime"]) > 26 else ""}">{ZNAK_TV}<b>{ime}</b></div>'
                    + (f'<div class="ro">{e(p["uloga"])}</div>' if p.get("uloga") else "")
                    + f'<div class="tp">{e(skrati(meta["tema"], 70))}</div></div>')
        else:
            telo = (f'<div class="l3"><div class="nm long tk">{ZNAK_TV}<span class="tx"><span class="kick">TAČKA DNEVNOG REDA'
                    f'{" · " + str(p["br"]) if p.get("br") else ""}</span><b>{e(skrati(p["naslov"], 110))}</b></span></div>'
                    f'<div class="ro">{e(meta["dogadjaj"])}</div></div>')
        crtaj(telo, f, preko=True)
        t = f.with_name(f.stem + "-c.png")
        ff("-i", str(f), "-vf", "crop={2}:{3}:{0}:{1}".format(*PLOCA), str(t), timeout=60)
        p["png"] = str(t)
    for i, t in enumerate(pauze):
        p = g / f"pauza{i:03d}.png"
        crtaj(f"""{lock("TV")}<div style="position:absolute;left:120px;top:410px;width:1600px">
<div class="chip">Pauza u radu</div><div class="big" style="margin-top:40px">{e(t)}</div></div>""", p)
        out[f"pauza{i}"] = p
    return out


def pokretni_red(png: Path, kat: dict, meta: dict, dan: str, ploce: list[dict]) -> dict:
    """Pokretni red u donjoj traci (kao vesti na kanalu uživo): događaj, tema, dnevni red, ko govori.
    Crta se jednom kao dugačka slika (dva puta isti tekst), u montaži se kroz nju „klizi“ isečkom."""
    from PIL import Image, ImageDraw, ImageFont
    f_b = ImageFont.truetype(str(TTF / "InterTight-ExtraBold.ttf"), 27)
    f_r = ImageFont.truetype(str(TTF / "InterTight-SemiBold.ttf"), 27)
    stavke = [("DOGAĐAJ", f"{meta['dogadjaj']}, {dan}"), ("TEMA", meta["tema"])]
    for i, t in enumerate([t for t in (meta.get("tacke") or []) if t.get("naslov")][:8]):
        stavke.append((f"TAČKA {i + 1}", skrati(latinica(str(t["naslov"])), 110)))
    imena = []
    for p in ploce:
        if p["vrsta"] == "ime" and p["ime"] not in imena:
            imena.append(p["ime"])
    if imena:
        stavke.append(("GOVORE", ", ".join(imena[:12]) + (" i drugi" if len(imena) > 12 else "")))
    stavke.append(("PRESTONICA", "ceo snimak bez pauza, sa titlovima · sve vesti na prestonica.rs"))
    sirina_reda = W - TRAKA_LAB - TRAKA_URL
    # širina jednog kruga
    meri = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    delovi, x = [], 0
    for k, t in stavke:
        wk = meri.textlength(k, font=f_b)
        wt = meri.textlength(t, font=f_r)
        delovi.append((x, k, t, wk))
        x += 30 + wk + 14 + wt + 30 + 9
    krug = int(x)
    sl = Image.new("RGB", (krug * 2 + sirina_reda, TRAKA_H), (13, 23, 48))
    d = ImageDraw.Draw(sl)
    y = TRAKA_H // 2
    for ponovo in range(3):
        o = ponovo * krug
        if o > sl.width:
            break
        for x0, k, t, wk in delovi:
            xx = o + x0 + 30
            d.text((xx, y), k, font=f_b, fill=(255, 84, 104), anchor="lm")
            d.text((xx + wk + 14, y), t, font=f_r, fill=(255, 255, 255), anchor="lm")
            xt = xx + wk + 14 + d.textlength(t, font=f_r) + 30
            d.ellipse((xt, y - 4, xt + 9, y + 5), fill=(214, 38, 56))
    sl.save(png)
    return {"png": str(png), "krug": krug, "sirina": sirina_reda}


# ====================================================================== 5b. titlovi reč po reč (ASS, libass)
TTF = OSNOVA / "program" / "fonts" / "ttf"
ZUTA, BELA, AMBER = "&H0AD6FF&", "&HFFFFFF&", "&H33B2F2&"
ASS_GLAVA = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Titl,Inter Tight SemiBold,42,&H00FFFFFF,&H00FFFFFF,&H5E100704,&H5E100704,0,0,0,0,100,100,0,0,4,16,0,2,230,230,122,1
Style: Sat,Inter Tight SemiBold,30,&H00FFFFFF,&H00FFFFFF,&HFF000000,&HFF000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def ass_vreme(s: float) -> str:
    s = max(0.0, s)
    return f"{int(s // 3600)}:{int(s // 60) % 60:02d}:{s % 60:05.2f}"


def ass_tekst(t: str) -> str:
    return t.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def titl_dogadjaji(cues: list[dict], a: float, b: float) -> list[str]:
    """Titl u delu [a, b]: svaka reč je žuta od trenutka kad se izgovori do sledeće reči (kao uživo na kanalu)."""
    out = []
    for c in cues:
        od, do = float(c["od"]), float(c["do"]) + 0.6
        if do <= a or od >= b:
            continue
        tok = str(c.get("t") or "").split()
        if not tok:
            continue
        prefiks = (f"{{\\c{AMBER}\\b1}}{ass_tekst(c['jezik'][:2].upper())} → SR{{\\c{BELA}\\b0}}  "
                   if c.get("jezik") and c["jezik"][:2] not in ("sr", "hr", "bs", "sh") else "")
        w = c.get("w") if isinstance(c.get("w"), list) and len(c.get("w")) == len(tok) else None
        if not w:
            out.append(f"Dialogue: 0,{ass_vreme(od - a)},{ass_vreme(min(do, b) - a)},Titl,,0,0,0,,{prefiks}{ass_tekst(' '.join(tok))}")
            continue
        granice = [od] + [max(od, float(x[0])) for x in w] + [do]
        for i in range(-1, len(tok)):
            t0, t1 = granice[i + 1], granice[i + 2]
            if t1 - t0 < 0.02 or t1 <= a or t0 >= b:
                continue
            reci = [(f"{{\\c{ZUTA}}}{ass_tekst(r)}{{\\c{BELA}}}" if j == i else ass_tekst(r)) for j, r in enumerate(tok)]
            out.append(f"Dialogue: 0,{ass_vreme(max(t0, a) - a)},{ass_vreme(min(t1, b) - a)},Titl,,0,0,0,,{prefiks}{' '.join(reci)}")
    return out


def sat_dogadjaji(poc: datetime | None, a: float, b: float) -> list[str]:
    """Vreme sednice (po Beogradu) u gornjem desnom uglu, menja se svakog minuta."""
    if not poc:
        return []
    out, t = [], a
    while t < b:
        stvarno = (poc + timedelta(seconds=t)).astimezone(TZ)
        sledeci_min = t + (60 - stvarno.second - stvarno.microsecond / 1e6)
        t1 = min(b, sledeci_min)
        out.append(f"Dialogue: 1,{ass_vreme(t - a)},{ass_vreme(t1 - a)},Sat,,0,0,0,,"
                   f"{{\\an5\\pos({SAT_XY[0]},{SAT_XY[1]})}}{stvarno:%H:%M}")
        t = t1
    return out


def napisi_ass(f: Path, cues: list[dict], poc: datetime | None, a: float, b: float):
    f.write_text(ASS_GLAVA + "\n".join(titl_dogadjaji(cues, a, b) + sat_dogadjaji(poc, a, b)) + "\n", encoding="utf-8")


def titlovi_iz_reci(reci: list[tuple[float, float, str]], jezici: list[tuple[float, str]]) -> list[dict]:
    """Reči (prepis) -> redovi titla sa vremenom svake reči; strani govor prevodi Claude na srpski."""
    from rezija import u_titlove
    cues = u_titlove([{"text": t, "start": float(s), "end": float(e)} for s, e, t in reci])
    jez = sorted(jezici)
    for c in cues:
        c.pop("_r", None)
        j = "sr"
        for t, jj in jez:
            if t <= c["od"]:
                j = jj
        if j not in ("sr", "hr", "bs", "sh"):
            c["jezik"] = j
    strani = [c for c in cues if c.get("jezik")]
    if strani:
        prevedi(strani, reci)
    return cues


def prevedi(cues: list[dict], reci) -> None:
    """Prevod na srpski (latinica, ekavski) u grupama; reči prevoda se raspoređuju preko stvarnog govora."""
    from rezija import claude, MODEL_BRZI
    for i in range(0, len(cues), 40):
        grupa = cues[i:i + 40]
        j = None
        try:
            j = claude("Prevedi redove titla na srpski (latinica, ekavski, prirodno, kratko kao original, imena ostaju). "
                       'Vrati JSON {"prevodi": ["...", ...]} istim redom, isti broj redova.\n\n'
                       + "\n".join(f"{k + 1}. {c['t']}" for k, c in enumerate(grupa)), MODEL_BRZI, 4000)
        except Exception as e:
            log.info("Videoteka prevod: %s", e)
        p = (j or {}).get("prevodi") or []
        if len(p) != len(grupa):
            continue
        for c, t in zip(grupa, p):
            t = latinica(str(t)).strip()
            if not t:
                continue
            r = [(w[2], w[0], w[1]) for w in reci if c["od"] - 0.05 <= w[0] <= c["do"] + 0.05]
            c["t"], c["w"] = t, DN.vreme_reci(t, r)


def titlovi_lokalni(d: Path | None) -> list[dict]:
    """Titlovi koje je TV već napravio uživo (/data/snimak/<id>/titlovi.json, sa prevodom i vremenom reči)."""
    if not d:
        return []
    try:
        cues = json.loads((d / "titlovi.json").read_text())["cues"]
    except Exception:
        return []
    for c in cues:
        c["t"] = latinica(str(c.get("t") or ""))
    return [c for c in cues if c["t"]]


# ====================================================================== 6. montaža
def deo_kartica(png: Path, zvuk: Path | None, trajanje: float, izlaz: Path):
    ulaz = ["-loop", "1", "-framerate", "30", "-t", f"{trajanje:.2f}", "-i", str(png)]
    if zvuk and zvuk.exists():
        ulaz += ["-i", str(zvuk)]
        af = f"[1:a]volume=0.55,apad,atrim=0:{trajanje:.2f},afade=t=out:st={trajanje - 0.6:.2f}:d=0.6,aformat=sample_rates=48000:channel_layouts=stereo[a]"
    else:
        ulaz += ["-f", "lavfi", "-t", f"{trajanje:.2f}", "-i", "anullsrc=r=48000:cl=stereo"]
        af = "[1:a]anull[a]"
    vf = f"[0:v]format=yuv420p,fade=t=in:st=0:d=0.4,fade=t=out:st={trajanje - 0.4:.2f}:d=0.4[v]"
    r = ff(*ulaz, "-filter_complex", f"{vf};{af}", "-map", "[v]", "-map", "[a]", "-t", f"{trajanje:.2f}",
           "-threads", NITI, *KODIRANJE, "-f", "mpegts", str(izlaz), timeout=600)
    if r.returncode:
        raise RuntimeError("kartica: " + r.stderr[-300:])


def deo_snimak(izv: Path, a: float, b: float, gr: dict, ploce: list[dict], ass: Path, uspravan: bool, izlaz: Path):
    """Jedan deo izvornika [a, b] preko celog ekrana: naša grafika (kao Skupština uživo), pokretni red u traci,
    natpisi (ime govornika, tačka dnevnog reda) u svom trenutku i titl reč po reč.
    Slike se dekodiraju jednom i ponavljaju u filteru (loop); natpisi se pojavljuju tek kad dođe njihovo vreme."""
    red = gr["red"]
    ul = ["-ss", f"{a:.2f}", "-t", f"{b - a:.2f}", "-an", "-i", str(izv), "-i", str(gr["preko"]), "-i", red["png"]]
    fc = []
    if uspravan:   # uspravan snimak: cela visina, sa strane isti snimak zamućen (BREND 4)
        fc.append(f"[0:v]split[s1][s2];[s1]scale={W // 4}:{H // 4}:force_original_aspect_ratio=increase,crop={W // 4}:{H // 4},"
                  f"boxblur=10,scale={W}:{H},eq=brightness=-0.12[bg];[s2]scale={W}:{H}:force_original_aspect_ratio=decrease:force_divisible_by=2[fg];"
                  f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,fps=30[vid]")
    else:
        fc.append(f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps=30[vid]")
    fc.append(f"[1:v]format=rgba,loop=loop=-1:size=1,setpts=N/30/TB[pr];[vid][pr]overlay=0:0:shortest=1:format=auto[v0]")
    fc.append(f"[2:v]loop=loop=-1:size=1,setpts=N/30/TB,crop={red['sirina']}:{TRAKA_H}:'mod(t*95,{red['krug']})':0[rd];"
              f"[v0][rd]overlay={TRAKA_LAB}:{TRAKA_Y0}:shortest=1[v1]")
    zadnji = "v1"
    n_okvira = int(IME_S * 30)
    for i, p in enumerate(ploce):
        n = i + 3
        ul += ["-i", p["png"]]
        t0 = p["t_deo"]
        fc.append(f"[{n}:v]format=yuva420p,loop=loop={n_okvira - 1}:size=1,setpts=N/30/TB+{t0:.2f}/TB,"
                  f"fade=t=in:st={t0:.2f}:d=0.4:alpha=1,fade=t=out:st={t0 + IME_S - 0.4:.2f}:d=0.4:alpha=1[p{i}];"
                  f"[{zadnji}][p{i}]overlay={PLOCA[0]}:{PLOCA[1]}:eof_action=pass[w{i}]")
        zadnji = f"w{i}"
    fc.append(f"[{zadnji}]subtitles=filename={ass}:fontsdir={TTF},format=yuv420p[vz]")
    d = b - a
    vk = KODIRANJE[:KODIRANJE.index("-c:a")]
    r = ff(*ul, "-filter_complex", ";".join(fc), "-map", "[vz]", "-t", f"{d:.2f}", "-an",
           "-threads", NITI, *vk, "-f", "mpegts", str(izlaz), timeout=int(d * 6) + 600)
    if r.returncode:
        raise RuntimeError(f"deo snimka (kod {r.returncode}{', nestalo memorije?' if r.returncode < 0 else ''}): "
                           + r.stderr[-400:])


KOMAD_S = 600.0     # dugačak blok (sednica bez pauze od 2,5 h) se crta u komadima: ffmpeg sa jednim komadom je rastao do 3,7 GB


def spoji_blok(izv: Path, a: float, b: float, slike: list[Path], ociscen: bool, izlaz: Path):
    """Komadi slike jednog bloka + zvuk tog bloka (kodiran jednom, bez rupa na spojevima komada)."""
    lista = izlaz.with_suffix(".txt")
    lista.write_text("".join(f"file '{p}'\n" for p in slike))
    d = b - a
    zv = (ZVUK + "," if not ociscen else "") + f"aformat=sample_rates=48000:channel_layouts=stereo,afade=t=in:d=0.5,afade=t=out:st={max(0, d - 0.8):.2f}:d=0.8"
    r = ff("-f", "concat", "-safe", "0", "-i", str(lista), "-ss", f"{a:.2f}", "-t", f"{d:.2f}", "-vn", "-i", str(izv),
           "-map", "0:v", "-map", "1:a", "-af", zv, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
           "-t", f"{d:.2f}", "-f", "mpegts", str(izlaz), timeout=int(d) + 1800)
    if r.returncode:
        raise RuntimeError(f"spajanje bloka (kod {r.returncode}): " + r.stderr[-400:])


def montiraj(izv: Path, rd: Path, bl, mapa: Mapa, gr: dict, ploce: list[dict], cues: list[dict], poc: datetime | None,
             ociscen: bool) -> Path:
    # delovi zavise od plana (granice, natpisi, titlovi): novi plan posle prekida ne sme da pokupi stare delove
    import hashlib
    otisak = hashlib.md5(json.dumps([bl, [(p["t"], p.get("ime") or p.get("naslov")) for p in ploce],
                                     sorted(str(v) for v in gr.values()), len(cues), sum(len(c["t"]) for c in cues), "v3"],
                                    default=str).encode()).hexdigest()[:10]
    for star in rd.glob("delovi*"):
        if star.name != f"delovi-{otisak}":
            shutil.rmtree(star, ignore_errors=True)
    delovi_dir = rd / f"delovi-{otisak}"
    delovi_dir.mkdir(exist_ok=True)
    w = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                        "-of", "csv=p=0", str(izv)], capture_output=True, text=True).stdout.strip().split(",")
    uspravan = len(w) == 2 and w[0].isdigit() and int(w[0]) / max(1, int(w[1])) < 1.6
    redosled = []
    f = delovi_dir / "00-uvod.ts"
    if not f.exists():
        deo_kartica(gr["uvod"], ZVUCI / "ident.mp3", UVOD_S, f)
    redosled.append(f)
    for i, (a, b) in enumerate(bl):
        if i:
            f = delovi_dir / f"{i:03d}-pauza.ts"
            if not f.exists():
                deo_kartica(gr[f"pauza{i - 1}"], ZVUCI / "prelaz.mp3", PAUZA_S, f)
            redosled.append(f)
        f = delovi_dir / f"{i:03d}-snimak.ts"
        if not f.exists():
            # natpisi bloka (najmanje IME_S + 1 s razmaka), pa svaki u komad u kom počinje
            svi = []
            for p in ploce:
                if a <= p["t"] < b - 3 and (not svi or p["t"] - svi[-1]["t"] >= IME_S + 1):
                    svi.append(p)
            n = max(1, round((b - a) / KOMAD_S))
            # granice na celom kadru (1/30 s), da se slika i zvuk ne raziđu na spojevima komada
            granice = [a + round((b - a) * j / n * 30) / 30 for j in range(n)] + [b]
            slike = []
            for j in range(n):
                c0, c1 = granice[j], granice[j + 1]
                fs = delovi_dir / f"{i:03d}-{j:03d}-slika.ts"
                if not fs.exists():
                    moje = [dict(p, t_deo=max(0.5, p["t"] - c0)) for p in svi if c0 <= p["t"] < c1 - 2]
                    ass = delovi_dir / f"{i:03d}-{j:03d}.ass"
                    napisi_ass(ass, cues, poc, c0, c1)
                    tmp = fs.with_suffix(".tmp")
                    deo_snimak(izv, c0, c1, gr, moje, ass, uspravan, tmp)
                    tmp.replace(fs)
                    log.info("Videoteka: deo %d/%d, komad %d/%d gotov", i + 1, len(bl), j + 1, n)
                slike.append(fs)
            tmp = f.with_suffix(".tmp")
            spoji_blok(izv, a, b, slike, ociscen, tmp)
            tmp.replace(f)
            for fs in slike:
                fs.unlink(missing_ok=True)
            log.info("Videoteka: deo %d/%d gotov (%s)", i + 1, len(bl), hms(b - a))
        redosled.append(f)
    f = delovi_dir / "zz-kraj.ts"
    if not f.exists():
        deo_kartica(gr["kraj"], ZVUCI / "kraj.mp3", KRAJ_S, f)
    redosled.append(f)
    lista = rd / "lista.txt"
    lista.write_text("".join(f"file '{p}'\n" for p in redosled))
    izlaz = rd / "zavrsno.mp4"
    r = ff("-f", "concat", "-safe", "0", "-i", str(lista), "-c", "copy", "-bsf:a", "aac_adtstoasc",
           "-movflags", "+faststart", str(izlaz))
    if r.returncode:
        raise RuntimeError("spajanje: " + r.stderr[-300:])
    return izlaz


# ====================================================================== 7. YouTube
class YT:
    def __init__(self):
        self.n = Naslov()

    def spreman(self) -> bool:
        return self.n.spreman()

    def api(self, metod: str, put: str, **kw) -> dict:
        kw.setdefault("timeout", 60)
        h = kw.pop("headers", {})
        h["Authorization"] = f"Bearer {self.n._token()}"
        r = requests.request(metod, put if put.startswith("http") else f"{API}/{put}", headers=h, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"{metod} {put.split('?')[0]}: {r.status_code} {r.text[:300]}")
        return r.json() if r.content else {}

    def otpremi(self, mp4: Path, telo: dict) -> str:
        h = {"Authorization": f"Bearer {self.n._token()}", "X-Upload-Content-Type": "video/mp4",
             "X-Upload-Content-Length": str(mp4.stat().st_size), "Content-Type": "application/json; charset=UTF-8"}
        r = requests.post("https://www.googleapis.com/upload/youtube/v3/videos", timeout=60, headers=h, json=telo,
                          params={"uploadType": "resumable", "part": "snippet,status"})
        if r.status_code >= 400:
            raise RuntimeError(f"otpremanje (početak): {r.status_code} {r.text[:300]}")
        url, vel, poz, deo = r.headers["Location"], mp4.stat().st_size, 0, 64 * 1024 * 1024
        greske = 0
        with open(mp4, "rb") as fh:
            while poz < vel:
                fh.seek(poz)
                komad = fh.read(deo)
                try:
                    r = requests.put(url, data=komad, timeout=600, headers={
                        "Authorization": f"Bearer {self.n._token()}",
                        "Content-Range": f"bytes {poz}-{poz + len(komad) - 1}/{vel}"})
                except requests.RequestException as e:
                    r = None
                    log.info("Videoteka otpremanje: %s", type(e).__name__)
                if r is not None and r.status_code in (200, 201):
                    return r.json()["id"]
                if r is not None and r.status_code == 308:
                    rng = r.headers.get("Range")
                    poz = int(rng.split("-")[1]) + 1 if rng else 0
                    greske = 0
                    continue
                greske += 1
                if greske > 8 or (r is not None and 400 <= r.status_code < 500):
                    raise RuntimeError(f"otpremanje: {getattr(r, 'status_code', 'mreža')} {getattr(r, 'text', '')[:200]}")
                time.sleep(min(300, 5 * 2 ** greske))
                q = requests.put(url, timeout=60, headers={"Authorization": f"Bearer {self.n._token()}",
                                                           "Content-Range": f"bytes */{vel}"})
                if q.status_code in (200, 201):
                    return q.json()["id"]
                rng = q.headers.get("Range")
                poz = int(rng.split("-")[1]) + 1 if rng else 0
        raise RuntimeError("otpremanje nije završeno")

    def plejlista(self, st: dict, kat: dict, priv: str) -> str:
        pl = st.setdefault("plejliste", {})
        if pl.get(kat["id"]):
            return pl[kat["id"]]
        j = self.api("POST", "playlists", params={"part": "snippet,status"}, json={
            "snippet": {"title": f"Videoteka · {kat['naziv']}"[:150], "defaultLanguage": "sr",
                        "description": f"Završne verzije događaja: {kat['naziv']}. Ceo snimak, bez pauza i praznog hoda, "
                                       "sa poglavljima po govornicima. Najnovije gore. Prestonica, https://prestonica.rs"},
            "status": {"privacyStatus": priv}})
        pl[kat["id"]] = j["id"]
        return j["id"]

    def u_plejlistu(self, pid: str, vid: str):
        self.api("POST", "playlistItems", params={"part": "snippet"}, json={
            "snippet": {"playlistId": pid, "position": 0, "resourceId": {"kind": "youtube#video", "videoId": vid}}})

    def privatnost(self, vid: str, priv: str):
        self.api("PUT", "videos", params={"part": "status"}, json={
            "id": vid, "status": {"privacyStatus": priv, "selfDeclaredMadeForKids": False, "embeddable": True}})


OZNAKE = Path(os.environ.get("OZNAKE", "/config/oznake.yaml"))
_ZAM = str.maketrans({"đ": "dj", "Đ": "dj", "ž": "z", "Ž": "z", "č": "c", "Č": "c", "ć": "c", "Ć": "c", "š": "s", "Š": "s"})


def oznake_za(tekst: str) -> list[dict]:
    """Ko se pominje (config/oznake.yaml, isto pravilo kao engine/oznake.py): samo provereni nalozi."""
    try:
        spisak = (yaml.safe_load(OZNAKE.read_text()) or {}).get("oznake") or []
    except Exception:
        return []
    t = latinica(tekst).translate(_ZAM).lower()
    nadjeno = []
    for o in spisak:
        obrasci = []
        for k in o.get("kljucne") or []:
            reci = str(k).translate(_ZAM).lower().replace("-", " ").split()
            if len(reci) == 1 and len(reci[0]) <= 3:
                obrasci.append(r"\b" + re.escape(reci[0]) + r"\b")
            elif reci:
                obrasci.append(r"\b" + r"\s+".join(re.escape(r) + r"\w{0,3}" for r in reci) + r"\b")
        m = re.search("|".join(obrasci), t) if obrasci else None
        if m:
            nadjeno.append((m.start(), o))
    nadjeno.sort(key=lambda z: z[0])
    return [o for _, o in nadjeno]


def opis_videa(x: dict, kat: dict, meta: dict, mapa: Mapa, dan: str) -> str:
    pog = [(0.0, "Uvod")]
    for p in sorted(meta.get("poglavlja") or [], key=lambda p: float(p.get("t", 0))):
        try:
            t = mapa.u(float(p["t"]))
        except (TypeError, ValueError, KeyError):
            continue
        if t - pog[-1][0] >= 15 and mapa.ukupno - t > 20:
            pog.append((t, skrati(latinica(str(p.get("naslov", ""))), 70)))
    delovi = [f"{meta['tema'].rstrip('.')}. {meta['dogadjaj']}, {dan}"]
    if meta.get("opis"):
        delovi.append(meta["opis"])
    tacke = [t for t in (meta.get("tacke") or []) if t.get("naslov")]
    if tacke:
        delovi.append("DNEVNI RED\n" + "\n".join(f"{i + 1}. {latinica(str(t['naslov']))}" for i, t in enumerate(tacke[:15])))
    imena = []
    for g in meta.get("govornici") or []:
        n = latinica(str(g.get("ime") or "")).strip()
        u = latinica(str(g.get("uloga") or "")).strip()
        if n and n not in [i[0] for i in imena]:
            imena.append((n, u))
    if imena:
        delovi.append("GOVORE\n" + "\n".join(f"{n}{', ' + u if u else ''}" for n, u in imena[:30]))
    delovi.append(f"Ceo snimak, montiran bez pauza i praznog hoda, sa titlovima reč po reč. Videoteka · {kat['naziv']}.")
    if len(pog) >= 3:
        delovi.append("POGLAVLJA\n" + "\n".join(f"{hms(t)} {n}" for t, n in pog))
    delovi += [f"Izvor: zvaničan snimak, kanal {x['izvor']} (https://www.youtube.com/watch?v={x['id']}). "
               "Snimak je skraćen samo za pauze; dodati su naša grafika, imena govornika i poglavlja. "
               "Izjave učesnika su njihovi stavovi, ne stavovi Prestonice.",
               "🔔 Pretplatite se: https://www.youtube.com/@prestonica?sub_confirmation=1\n"
               "Prestonica TV uživo 24/7: https://www.youtube.com/@prestonica/live\nSve vesti: https://prestonica.rs",
               ]
    ozn = oznake_za(" ".join([meta.get("tema", ""), meta.get("dogadjaj", ""), meta.get("opis", ""), x.get("naslov", "")]
                             + [f"{n} {u}" for n, u in imena]))
    pom = []
    for o in ozn:
        if o.get("youtube") and "@" + o["youtube"] not in pom:
            pom.append("@" + o["youtube"])
    if pom:
        delovi.append("Označeni: " + " ".join(pom[:8]))
    hes = ["#Prestonica", "#PrestonicaTV", "#" + re.sub(r"[^A-Za-zčćžšđČĆŽŠĐ]", "", kat["naziv"].split("·")[0].title())]
    for o in ozn:
        h = "#" + re.sub(r"[^\w]", "", str(o.get("hes") or ""))
        if len(h) > 1 and h not in hes:
            hes.append(h)
    delovi.append(" ".join(hes[:10]))
    return "\n\n".join(delovi)[:4900]


def slicica(rd: Path, izv: Path, kat: dict, meta: dict, bl, poc: datetime) -> Path | None:
    try:
        from dogadjaji import Dogadjaji
        kadar = rd / "kadar.jpg"
        png = Dogadjaji(None).slicica_png(kat.get("traka") or "VIDEOTEKA", skrati(meta.get("red1") or meta["tema"], 18),
                                          skrati(meta.get("red2") or "", 18),
                                          f"Ceo snimak · {poc.astimezone(TZ).day}. {poc.astimezone(TZ).month}.",
                                          kadar if kadar.exists() else None)
        p = rd / "slicica.png"
        p.write_bytes(png)
        return p
    except Exception as e:
        log.info("Videoteka sličica: %s", e)
        return None


# ====================================================================== glavni tok
def ucitaj() -> dict:
    try:
        st = json.loads(STANJE.read_text())
    except Exception:
        st = {}
    st.setdefault("v", {})
    st.setdefault("dan", {})
    return st


def sacuvaj(st: dict):
    RAD.mkdir(parents=True, exist_ok=True)
    tmp = STANJE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1))
    tmp.replace(STANJE)


def ispravi_titl(cues: list[dict], imena: IM.Imena) -> None:
    """Imena u titlu koji je TV napravio uživo; broj reči ostaje isti, pa i vreme svake reči."""
    prisutne: set[int] = set()
    for _ in range(2):               # prvi prolaz nalazi ko je naveden punim imenom
        for c in cues:
            c["t"] = imena.tekst(c["t"], prisutne=prisutne)


def obradi(st: dict, k: dict, x: dict, otpremi: bool = True, privatnost: str | None = None) -> str:
    kat = next(c for c in k["kategorije"] if c["id"] == x["kat"])
    rd = RAD / "rad" / x["id"]
    rd.mkdir(parents=True, exist_ok=True)
    x["status"] = "radi"
    sacuvaj(st)
    t0 = time.time()
    izv, nas = pripremi_izvor(x, rd)
    kraj = trajanje_fajla(izv)
    log.info("Videoteka: %s izvor %s (%s), očekivano %s", x["id"], hms(kraj), "naš snimak" if nas else "zvaničan",
             hms(x["trajanje"]))
    if x.get("trajanje") and kraj < 0.9 * x["trajanje"]:
        raise RuntimeError(f"izvor kraći od snimka ({hms(kraj)} od {hms(x['trajanje'])})")
    jezik = str(kat.get("jezik") or "sr")
    reci, odakle = (reci_lokalne(lokalni_snimak(x["id"])[0]), "titl") if nas else ([], "")
    if pokrivenost(reci, kraj) < 0.7 and jezik == "sr":   # naš titl nije pratio ceo snimak (npr. repriza)
        reci, odakle = reci_youtube(x["id"], rd), "youtube"
    if pokrivenost(reci, kraj) >= 0.7:
        x["prepis"] = odakle
    else:
        reci = reci_whisper(izv, rd, jezik, uvod=(f"{latinica(x['naslov'])}. {x['izvor']}. Poštovane koleginice i kolege, "
                                                   "narodni poslanici, predsedavajući, ministarka." if jezik == "sr" else ""))
        x["prepis"] = "whisper"
    if len(reci) < kraj / 60:
        # STALNO PRAVILO (Daniel 17.12.): video bez titla se ne objavljuje
        raise RuntimeError(f"nema prepisa za titl ({len(reci)} reči na {hms(kraj)})")
    imena = IM.ucitaj(k)
    reci = [(a, b, t) for (a, b, _), t in zip(reci, imena.reci([w[2] for w in reci]))]
    govor = [(a, b) for a, b, _ in reci]
    bl = blokovi(govor, float(k.get("pauza_s", 60)), kraj)
    if sum(b - a for a, b in bl) < 120:
        x["status"], x["razlog"] = "preskoceno", "manje od 2 minuta govora"
        shutil.rmtree(rd, ignore_errors=True)
        return x["status"]
    mapa = Mapa(bl)
    poc = datetime.fromisoformat(x["pocetak"])
    dan = datum(poc)
    meta = imena.meta(x.get("meta") or opisi(x, kat, reci, bl, imena))
    x["meta"] = meta
    sacuvaj(st)
    # imena govornika: tačno u trenutku kad uzme reč, samo unutar onoga što ostaje
    gov = []
    for g in sorted(meta.get("govornici") or [], key=lambda g: float(g.get("t", 0))):
        try:
            t = float(g["t"])
        except (TypeError, ValueError, KeyError):
            continue
        if g.get("ime") and any(a <= t < b for a, b in bl):
            gov.append({"t": t, "ime": skrati(latinica(str(g["ime"])), 40), "uloga": skrati(latinica(str(g.get("uloga") or "")), 60)})
    ploce = [dict(g, vrsta="ime") for g in gov]
    for i, tk in enumerate(sorted(meta.get("tacke") or [], key=lambda g: float(g.get("t", 0) or 0))):
        try:
            t = float(tk["t"])
        except (TypeError, ValueError, KeyError):
            continue
        if tk.get("naslov") and any(a <= t < b for a, b in bl):
            ploce.append({"t": t, "vrsta": "tacka", "br": i + 1, "naslov": skrati(latinica(str(tk["naslov"])), 90)})
    ploce.sort(key=lambda p: p["t"])
    # titl reč po reč: naš titl uživo (već preveden) ili iz prepisa (strani govor prevodi Claude)
    cues = titlovi_lokalni(lokalni_snimak(x["id"])[0]) if x["prepis"] == "titl" else []
    ispravi_titl(cues, imena)
    if sum(len(c["t"].split()) for c in cues) < len(reci) * 0.6:
        cues = titlovi_iz_reci(reci, jezici_whispera(rd) if x["prepis"] == "whisper" else [])
    if not cues:
        raise RuntimeError("titl nije napravljen")
    (rd / "titlovi.json").write_text(json.dumps({"cues": cues}, ensure_ascii=False))
    # pauze: koliko je trajala i kad se nastavlja (vreme po Beogradu, ako je snimak prenosa)
    pauze = []
    for i in range(1, len(bl)):
        nast = (poc + timedelta(seconds=bl[i][0])).astimezone(TZ)
        pauze.append(f"Nastavak u {nast:%H:%M}" if x.get("prenos") else "Nastavak")
    kadar = rd / "kadar.jpg"
    a0, b0 = max(bl, key=lambda p: p[1] - p[0])
    ff("-ss", f"{a0 + (b0 - a0) * 0.3:.1f}", "-i", str(izv), "-frames:v", "1", "-vf", "scale=1280:-2", str(kadar), timeout=120)
    gr = grafika(rd, kat, meta, dan, x, ploce, pauze, kadar)
    mp4 = montiraj(izv, rd, bl, mapa, gr, ploce, cues, poc if x.get("prenos") else None, nas)
    trajalo = time.time() - t0
    plan = {"id": x["id"], "kat": kat["id"], "izvor_s": kraj, "zavrsno_s": mapa.ukupno, "delovi": bl, "meta": meta,
            "prepis": x["prepis"], "montaza_s": round(trajalo)}
    (rd / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1))
    log.info("Videoteka: %s montiran (%s od %s izvornika, %d delova, %s rada)", x["id"], hms(mapa.ukupno), hms(kraj),
             len(bl), hms(trajalo))
    if not otpremi:
        x["status"] = "montirano"
        return x["status"]
    priv = PRIVATNOST.get(privatnost or rezim(k), "unlisted")
    yt = YT()
    naslov = f"{meta['tema']} | {meta['dogadjaj']}, {dan}"
    if len(naslov) > 100:
        naslov = f"{skrati(meta['tema'], 100 - len(meta['dogadjaj']) - len(dan) - 6)} | {meta['dogadjaj']}, {dan}"[:100]
    oznake = [str(o)[:30] for o in (meta.get("oznake") or [])][:10] + [g["ime"] for g in gov][:10] \
        + ["prestonica", "prestonica tv", "videoteka", kat["naziv"].split("·")[0].strip().lower()]
    while len(",".join(oznake)) > 480:
        oznake.pop(-5)
    vid = x.get("yt") or yt.otpremi(mp4, {
        "snippet": {"title": naslov, "description": opis_videa(x, kat, meta, mapa, dan), "tags": oznake,
                    "categoryId": "25", "defaultLanguage": "sr", "defaultAudioLanguage": "sr"},
        "status": {"privacyStatus": priv, "selfDeclaredMadeForKids": False, "embeddable": True}})
    x["yt"] = vid
    sacuvaj(st)
    try:
        j = yt.api("GET", "videos", params={"part": "status", "id": vid})
        stvarno = ((j.get("items") or [{}])[0].get("status") or {}).get("privacyStatus")
        if stvarno and stvarno != priv:
            log.warning("Videoteka: YouTube je video %s ostavio kao %s umesto %s (neproveren Google projekat?)", vid, stvarno, priv)
            x["upozorenje"] = f"privatnost {stvarno}"
    except Exception as e:
        log.info("Videoteka provera privatnosti: %s", e)
    sl = slicica(rd, izv, kat, meta, bl, poc)
    if sl:
        try:
            yt.api("POST", "https://www.googleapis.com/upload/youtube/v3/thumbnails/set", params={"videoId": vid, "uploadType": "media"},
                   data=sl.read_bytes(), headers={"Content-Type": "image/png"})
        except Exception as e:
            log.info("Videoteka sličica: %s", e)
    try:
        yt.u_plejlistu(yt.plejlista(st, kat, priv), vid)
    except Exception as e:
        log.info("Videoteka plejlista: %s", e)
    if priv == "public":
        sakrij_sirovo(yt, x)
    # čuva se plan montaže i sličica; izvor i delovi se brišu (završni video je na YouTube-u)
    arh = RAD / "gotovo" / x["id"]
    arh.mkdir(parents=True, exist_ok=True)
    for f in ("plan.json", "slicica.png"):
        if (rd / f).exists():
            shutil.copy2(rd / f, arh / f)
    shutil.rmtree(rd, ignore_errors=True)
    x["status"], x["gotovo"] = "otpremljeno", sad().isoformat()
    log.info("Videoteka: otpremljeno %s -> https://youtu.be/%s (%s, %s)", x["id"], vid, priv, kat["naziv"])
    return x["status"]


def sakrij_sirovo(yt: YT, x: dict):
    """Sirovi snimak našeg prenosa događaja (dogadjaji.py) na „neizlistano“, da u kanalu bude samo završna verzija."""
    try:
        d = json.loads((PODACI / "dogadjaji.json").read_text())
        dg = d.get("dog", {}).get(x["id"]) or {}
        if dg.get("bid") and not dg.get("obrisan") and not x.get("sirovo_sakriveno"):
            yt.privatnost(dg["bid"], "unlisted")
            x["sirovo_sakriveno"] = dg["bid"]
            log.info("Videoteka: sirovi prenos %s je sada neizlistan (nije obrisan)", dg["bid"])
    except FileNotFoundError:
        pass
    except Exception as e:
        log.info("Videoteka sirovi prenos: %s", e)


def arhiviraj_obrisi(vid: str) -> str:
    """Stalno pravilo (Daniel 16.12.): pre brisanja se pravi arhiva. Naš video se preuzme sa YouTube-a
    (snimak + opis i podaci) u /data/videoteka/arhiva/<id>/, tek onda se briše sa kanala."""
    yt = YT()
    j = yt.api("GET", "videos", params={"part": "snippet,status,contentDetails", "id": vid})
    if not j.get("items"):
        return f"{vid}: nema ga na kanalu"
    arh = RAD / "arhiva" / vid
    arh.mkdir(parents=True, exist_ok=True)
    (arh / "podaci.json").write_text(json.dumps(j["items"][0], ensure_ascii=False, indent=1))
    mp4 = arh / f"{vid}.mp4"
    if not mp4.exists() or mp4.stat().st_size < 1e6:
        r = ytdlp_preuzmi("--no-warnings", "--no-progress", "-f", "bv*[height<=1080]+ba/b", "--merge-output-format", "mp4",
                          "-o", str(mp4), f"https://www.youtube.com/watch?v={vid}")
        if r.returncode or not mp4.exists() or mp4.stat().st_size < 1e6:
            return f"{vid}: arhiva NIJE napravljena, video nije obrisan ({DN_maskiraj(r.stderr or '')[-200:]})"
    yt.api("DELETE", "videos", params={"id": vid})
    log.info("Videoteka: %s arhiviran (%s, %.0f MB) i obrisan sa kanala", vid, arh, mp4.stat().st_size / 1e6)
    return f"{vid}: arhiviran u {arh} ({mp4.stat().st_size / 1e6:.0f} MB) i obrisan"


RED = RAD / "red.json"      # ručni nalozi (workflow obradi/ponovo); petlja ih primenjuje, jedini piše stanje


def u_red(vid: str, ponovo: bool, javno: bool):
    red = json.loads(RED.read_text()) if RED.exists() else []
    red.append({"id": vid, "ponovo": ponovo, "javno": javno, "t": time.time()})
    RED.write_text(json.dumps(red))


def primeni_red(st: dict, k: dict) -> bool:
    """Ručni nalog ide kroz petlju (prvi na redu), ne kao poseban proces: ne zavisi od trajanja workflow-a ni
    od SSH veze, ne takmiči se sa petljom za procesor, a posle restarta nastavlja od sačuvanih međurezultata."""
    if not RED.exists():
        return False
    try:
        red = json.loads(RED.read_text())
    except Exception:
        red = []
    RED.unlink(missing_ok=True)
    for n in red:
        x = st["v"].get(n["id"])
        if not x:
            pronadji(st, k)
            x = st["v"].get(n["id"])
        if not x:
            log.warning("Videoteka: ručni nalog %s nije u spisku, preskačem", n["id"])
            continue
        if n.get("ponovo"):
            if x.get("yt"):
                x.setdefault("stare", []).append(x["yt"])
            for kljuc in ("yt", "meta", "prepis"):
                x.pop(kljuc, None)
        x.update(status="ceka", pokusaji=0, prednost=True, javno=bool(n.get("javno")))
        for kljuc in ("rucno", "ponovo_t", "greska"):
            x.pop(kljuc, None)
        log.info("Videoteka: ručni nalog %s%s%s je prvi na redu", n["id"], " (nova verzija)" if n.get("ponovo") else "",
                 ", javno" if n.get("javno") else "")
    return True


def sledeci(st: dict, k: dict) -> dict | None:
    pr = {c["id"]: int(c.get("prioritet", 5)) for c in k["kategorije"]}
    zrelo = sad() - timedelta(minutes=30)          # YouTube treba vremena da obradi snimak prenosa
    kandidati = [x for x in st["v"].values() if x["status"] in ("ceka", "radi", "greska") and x["pokusaji"] < 3
                 and not x.get("rucno")
                 # pravila kategorije važe i za ono što već čeka (npr. pooštrena u međuvremenu); ručni nalog ima prednost
                 and (x.get("prednost") or kategorija(k, x["kanal"], x["naslov"], x["prenos"], x["trajanje"]))
                 and (x.get("prednost") or datetime.fromisoformat(x["kraj"]) < zrelo) and time.time() >= x.get("ponovo_t", 0)]
    kandidati.sort(key=lambda x: (not x.get("prednost"), pr.get(x["kat"], 9), -datetime.fromisoformat(x["kraj"]).timestamp()))
    return kandidati[0] if kandidati else None


def petlja():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    RAD.mkdir(parents=True, exist_ok=True)
    blok_do, pronadjeno = 0.0, 0.0
    log.info("Videoteka radi")
    while True:
        k = konfig()
        if rezim(k) not in PRIVATNOST:
            time.sleep(600)
            continue
        st = ucitaj()
        if primeni_red(st, k):
            sacuvaj(st)
        if time.time() - pronadjeno > 600:
            pronadjeno = time.time()
            pronadji(st, k)
            sacuvaj(st)
        if IT.aktivna():             # izborna tišina: snimci događaja čekaju zatvaranje biračkih mesta
            time.sleep(600)
            continue
        dan = sad().astimezone(TZ).date().isoformat()
        st["dan"] = {d: v for d, v in st["dan"].items() if d >= (sad() - timedelta(days=7)).astimezone(TZ).date().isoformat()}
        x = sledeci(st, k)
        if not x or time.time() < blok_do or st["dan"].get(dan, 0) > 3600 * float(k.get("dnevno_sati", 14)) \
                or not YT().spreman():
            time.sleep(120)
            continue
        try:
            obradi(st, k, x, privatnost="javno" if x.get("javno") else None)
            x.pop("prednost", None)
            st["dan"][dan] = st["dan"].get(dan, 0) + x["trajanje"]
        except BotBlok as e:
            nova = bool(str(e))
            blok_do = time.time() + (60 if nova else 3600)
            x["status"] = "ceka"
            log.warning("Videoteka: YouTube traži potvrdu da nismo bot; %s",
                        "ponovo za 1 min preko druge adrese" if nova else "pauza 1 h")
        except Exception as e:
            x["pokusaji"] += 1
            x["status"], x["greska"], x["ponovo_t"] = "greska", str(e)[:400], time.time() + 1800 * x["pokusaji"]
            log.warning("Videoteka: %s nije uspeo (%d. put): %s", x["id"], x["pokusaji"], str(e)[:300])
            if x["pokusaji"] >= 3:
                shutil.rmtree(RAD / "rad" / x["id"], ignore_errors=True)
            if "quota" in str(e).lower():
                blok_do = time.time() + 6 * 3600
        sacuvaj(st)


def main():
    # Montaža uvek ispod 24/7 programa, i kad se pokrene ručno (docker compose run) bez "nice" u komandi:
    # 19.12. ručno pokrenuta videoteka na prioritetu 0 uzimala je ~2 jezgra i prenos je štucao.
    try:
        if os.nice(0) < 15:
            os.nice(15 - os.nice(0))
    except OSError:
        pass
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    a = sys.argv[1:] or ["petlja"]
    if a[0] == "petlja":
        petlja()
    elif a[0] == "spisak":
        st = ucitaj()
        for x in sorted(st["v"].values(), key=lambda x: x["kraj"], reverse=True):
            print(f"{x['kraj'][:16]}  {x['status']:<12} {x['kat']:<20} {x['id']}  {hms(x['trajanje']):>8}  "
                  f"{('https://youtu.be/' + x['yt']) if x.get('yt') else ''}  {latinica(x['naslov'])[:70]}  {x.get('greska', '')[:80]}")
    elif a[0] == "obradi" and len(a) > 1:
        k, st = konfig(), ucitaj()
        x = st["v"].get(a[1])
        if not x:
            pronadji(st, k)
            x = st["v"].get(a[1])
        if not x:
            sys.exit(f"{a[1]} nije u spisku (kategorija ne odgovara ili je stariji od {k.get('unazad_sati', 36)} h)")
        if "--u-red" in a:           # uobičajeno (workflow): nalog petlji, ona ga radi prvog
            u_red(x["id"], "--ponovo" in a, "--javno" in a)
            print(f"{x['id']}: u redu kao prvi; videoteka ga radi sama (napredak: radnja spisak / logovi)")
            return
        x["pokusaji"] = 0
        if "--ponovo" in a:          # nova završna verzija; stara ostaje dok se ne arhivira i obriše (radnja obrisi)
            if x.get("yt"):
                x.setdefault("stare", []).append(x["yt"])
            for kljuc in ("yt", "meta", "prepis"):
                x.pop(kljuc, None)
        x["rucno"] = os.getpid()     # petlja ga ne uzima dok ga ovde radimo
        sacuvaj(st)
        try:
            print(obradi(st, k, x, otpremi="--bez-otpremanja" not in a,
                         privatnost="javno" if "--javno" in a else None))
        except BotBlok:
            # blokada nije greška videa: petlja ga sama završi čim YouTube pusti, sa traženom privatnošću
            x["status"], x["greska"] = "ceka", "YouTube blokada, petlja ponavlja"
            if "--javno" in a:
                x["javno"] = True
            print(f"{x['id']}: YouTube blokira preuzimanje; videoteka će ga sama napraviti čim blokada prođe")
        except Exception as e:
            x["status"], x["greska"] = "greska_rucno", str(e)[:400]
            raise
        finally:
            x.pop("rucno", None)
            sveze = ucitaj()          # petlja je u međuvremenu možda upisala druge događaje
            sveze["v"][x["id"]] = x
            for kl in ("plejliste",):
                if st.get(kl):
                    sveze[kl] = {**(sveze.get(kl) or {}), **st[kl]}
            sacuvaj(sveze)
    elif a[0] == "obrisi" and len(a) > 1:
        print(arhiviraj_obrisi(re.sub(r"[^A-Za-z0-9_-]", "", a[1])))
    elif a[0] == "javno":
        # posle Danielovog odobrenja: sve završne verzije i plejliste javno, sirovi prenosi neizlistani
        st, yt = ucitaj(), YT()
        for x in st["v"].values():
            if x.get("yt"):
                yt.privatnost(x["yt"], "public")
                sakrij_sirovo(yt, x)
        for pid in (st.get("plejliste") or {}).values():
            j = yt.api("GET", "playlists", params={"part": "snippet,status", "id": pid})
            for it in j.get("items", []):
                yt.api("PUT", "playlists", params={"part": "snippet,status"}, json={
                    "id": pid, "snippet": {"title": it["snippet"]["title"], "description": it["snippet"].get("description", "")},
                    "status": {"privacyStatus": "public"}})
        sacuvaj(st)
        print("javno")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
