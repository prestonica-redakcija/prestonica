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

Ručno (u kontejneru):  python3 /tv/videoteka.py petlja | spisak | obradi <id> [--bez-otpremanja] [--ponovo] | javno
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

# kadar: snimak u okviru 1664x936 (tačno 16:9, parne mere) na 128,28; ispod linija i traka 964..1080
W, H = 1920, 1080
VX, VY, VW, VH = 128, 28, 1664, 936
TRAKA_Y = VY + VH          # odavde (linija + traka) se preko okvira stavlja ploča sa imenom
UVOD_S, PAUZA_S, KRAJ_S, IME_S = 5.0, 3.0, 6.0, 8.0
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
        if not izv.exists() or not (rd / "lokalni").exists():
            r = ff("-i", str(d / "izvor.m3u8"), "-map", "0:v:0", "-map", "0:a:0", "-c", "copy", "-movflags", "+faststart", str(izv))
            if r.returncode:
                raise RuntimeError("remux našeg snimka: " + r.stderr[-300:])
            (rd / "lokalni").write_text(str(d))
        return izv, True
    if izv.exists() and trajanje_fajla(izv) >= 0.97 * x["trajanje"]:
        return izv, False
    slobodno = shutil.disk_usage(PODACI).free
    potrebno = x["trajanje"] * 1.2e6        # ~1 MB/s za 1080p izvor + montažu
    if slobodno < potrebno + 15e9:
        raise RuntimeError(f"malo mesta na disku ({slobodno / 1e9:.0f} GB slobodno)")
    r = subprocess.run(DN.ytdlp("--no-warnings", "--no-progress", "-f",
                                "bv*[height<=1080][vcodec^=avc1]+ba[acodec^=mp4a]/b[height<=1080]/b",
                                "--merge-output-format", "mp4", "-o", str(izv),
                                f"https://www.youtube.com/watch?v={x['id']}"),
                       capture_output=True, text=True, timeout=4 * 3600)
    if r.returncode or not izv.exists():
        greska = (r.stderr or "").strip()
        if re.search(r"not a bot|cookies", greska, re.I):
            raise BotBlok()
        raise RuntimeError("preuzimanje: " + DN_maskiraj(greska)[-300:])
    return izv, False


def DN_maskiraj(s: str) -> str:
    s = re.sub(r"://[^/\s@]+@", "://***@", s or "")
    return s.replace(DN.PROXY, "***") if DN.PROXY else s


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
    subprocess.run(DN.ytdlp("--no-warnings", "--skip-download", "--write-auto-subs", "--write-subs", "--sub-langs",
                            "sr,sr-Latn,sr-orig,hr,bs,en", "--sub-format", "json3", "-o", str(rd / "titl"),
                            f"https://www.youtube.com/watch?v={vid}"), capture_output=True, text=True, timeout=300)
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


def reci_whisper(izv: Path, rd: Path) -> list[tuple[float, float, str]]:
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
    model = WhisperModel(os.environ.get("VIDEOTEKA_WHISPER", "small"), device="cpu", compute_type="int8",
                         cpu_threads=int(NITI), download_root=str(PODACI / "modeli" / "whisper"))
    KOMAD = 1200.0
    while od < kraj - 1:
        r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-ss", f"{od:.1f}", "-t", f"{KOMAD:.0f}", "-i", str(izv),
                            "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True, timeout=900)
        zvuk = np.frombuffer(r.stdout, dtype=np.float32)
        reci = []
        if len(zvuk) > 16000:
            seg, _ = model.transcribe(zvuk, language="sr", word_timestamps=True, vad_filter=True,
                                      vad_parameters={"min_silence_duration_ms": 1500}, beam_size=1,
                                      condition_on_previous_text=False)
            for sg in seg:
                for w in sg.words or []:
                    reci.append([round(float(od + w.start), 2), round(float(od + w.end), 2), latinica(w.word.strip())])
        do = min(kraj, od + KOMAD)
        with open(f, "a") as fh:
            fh.write(json.dumps({"od": od, "do": do, "reci": reci}, ensure_ascii=False) + "\n")
        out += [tuple(w) for w in reci]
        log.info("Videoteka: prepis %s / %s", hms(do), hms(kraj))
        od = do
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


def opisi(x: dict, kat: dict, reci, bl) -> dict:
    from rezija import claude          # isti poziv kao TV (alat „odgovor“, popravka JSON-a)
    tekst = prepis_tekst(reci, bl) or "(prepis nije dostupan: koristi samo zvaničan naslov i opis; poglavlja i govornici prazni)"
    if len(tekst) > 380_000:          # ~95k tokena: ravnomerno proređeno
        korak_r = -(-len(tekst) // 380_000)
        tekst = "\n".join(tekst.splitlines()[::korak_r])
    poc = datetime.fromisoformat(x["pocetak"]).astimezone(TZ)
    j = None
    try:
        j = claude(
            f"Zvanični snimak: {latinica(x['naslov'])}\nKanal: {x['izvor']}\nKategorija videoteke: {kat['naziv']}\n"
            f"Datum: {datum(poc)}\nZvaničan opis: {latinica(x.get('opis', ''))[:2000]}\n\n"
            "Ispod je prepis snimka po delovima od 20 s; broj u zagradi je sekunda od početka snimka.\n"
            "Pravi završnu verziju za videoteku YouTube kanala Prestonica (vesti iz Beograda i Srbije). "
            "Sve na srpskom, latinicom, ekavski. Samo činjenice iz prepisa i zvaničnog naslova, bez ocena i bez "
            "izmišljanja. Ime osobe samo ako je izgovoreno u prepisu (predsedavajući daje reč, govornik se "
            "predstavi); funkcija samo ako je izgovorena ili je u zvaničnom naslovu. Ne pogađaj po glasu.\n"
            "Vrati JSON:\n"
            '{"tema": "do 60 znakova, najvažnija konkretna stvar (zakon, budžet, ime, broj), npr. Budžet Beograda za 2027.",'
            ' "dogadjaj": "do 55 znakova, šta je događaj, npr. Sednica Skupštine grada Beograda ili Odbor za finansije",'
            ' "red1": "1 do 2 reči za sličicu, npr. Budžet", "red2": "do 16 znakova, npr. Beograda 2027",'
            ' "opis": "3 do 5 rečenica: o čemu se radilo, ko je govorio, šta je odlučeno",'
            ' "poglavlja": [{"t": sekunda, "naslov": "do 60 znakova: ime i tema, npr. Aleksandar Šapić o budžetu"}]'
            ' (svaka promena govornika ili tačke dnevnog reda, hronološki, najviše 60),'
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
/* okvir oko snimka */
.okvir{background:linear-gradient(180deg,#0d1730 0,#0a1226 100%)}
.okvir::after{display:none}
.rupa{position:absolute;left:@VX@px;top:@VY@px;width:@VW@px;height:@VH@px;background:#000}
.lin{position:absolute;left:@VX@px;top:@LY@px;width:@VW@px;height:4px;background:linear-gradient(90deg,#fff 0 72%,#d62638 72% 100%)}
.tr{position:absolute;left:@VX@px;right:@VX@px;top:@TY@px;bottom:0;display:flex;align-items:center;gap:26px}
.tr .mk{width:66px;height:66px}
.tr .wm b{font-size:30px}.tr .wm{gap:0}
.tr .sep{width:2px;height:52px;background:#283a66;flex:none}
.tr .ev{flex:1;min-width:0;display:flex;flex-direction:column;gap:8px}
.tr .ev em{font:800 19px/1 "Inter Tight";letter-spacing:.2em;color:#ff5468;font-style:normal;text-transform:uppercase;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tr .ev b{font:700 31px/1.05 "Inter Tight";white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tr .ev.ime b{font-size:34px}.tr .ev.ime em{color:#96a8ce;letter-spacing:.08em;text-transform:none;font:600 22px/1 "Inter Tight"}
.tr .bar{width:8px;height:62px;background:#d62638;flex:none}
.tr .d{font:700 22px/1 "Inter Tight";letter-spacing:.18em;color:#96a8ce;white-space:nowrap}
"""
for _k, _v in {"VX": VX, "VY": VY, "VW": VW, "VH": VH, "LY": VY + VH, "TY": VY + VH + 4}.items():
    CSS = CSS.replace(f"@{_k}@", str(_v))


def crtaj(telo: str, png: Path, klasa: str = ""):
    stranica = (f'<!DOCTYPE html><html><head><meta charset="utf-8"><link rel="stylesheet" href="{FONTOVI.as_uri()}">'
                f'<style>{CSS}</style></head><body><div class="s {klasa}">{telo}</div></body></html>')
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "s.html"
        f.write_text(stranica)
        subprocess.run([os.environ.get("CHROMIUM", "chromium"), "--headless=new", "--no-sandbox", "--disable-gpu",
                        "--hide-scrollbars", "--force-device-scale-factor=1", "--window-size=1920,1080",
                        "--allow-file-access-from-files", "--virtual-time-budget=4000",
                        f"--user-data-dir={d}/p", f"--screenshot={png}", f.as_uri()], capture_output=True, timeout=90)
    if not png.exists():
        raise RuntimeError("Chromium nije nacrtao " + png.name)


def lock(tv: str = "VIDEOTEKA") -> str:
    return f'<div class="lock">{ZNAK}<div class="wm"><b>PRESTONICA<i>.</i></b><span>{tv}<i class="ul"></i></span></div></div>'


def grafika(rd: Path, kat: dict, meta: dict, dan: str, govornici: list[dict], pauze: list[str],
            kadar: Path | None = None) -> dict:
    e = html.escape
    g = rd / "grafika"
    g.mkdir(exist_ok=True)
    out = {}
    # uvod i odjava: kadar iz sale, zamućen i zatamnjen, ispod teksta (isti motiv kao sličica)
    poz = (f'<div style="position:absolute;inset:-40px;background:url({kadar.as_uri()}) center/cover;filter:blur(18px) '
           f'brightness(.55)"></div><div style="position:absolute;inset:0;background:linear-gradient(90deg,rgba(6,11,26,.97) 0,'
           f'rgba(13,23,48,.86) 55%,rgba(13,23,48,.55) 100%)"></div>') if kadar and kadar.exists() else ""
    out["uvod"] = g / "uvod.png"
    crtaj(f"""{poz}{lock()}<div style="position:absolute;left:120px;top:330px;width:1500px">
<div class="chip">{e(kat['naziv'])}</div>
<div class="big" style="margin-top:44px">{e(meta['tema'])}</div>
<div class="mid" style="margin-top:30px">{e(meta['dogadjaj'])}</div></div>
<div class="dt" style="position:absolute;left:120px;bottom:96px">{e(dan)} · ceo snimak, bez pauza</div>""", out["uvod"])
    out["kraj"] = g / "kraj.png"
    crtaj(f"""{poz}{lock()}<div style="position:absolute;left:120px;top:360px;width:1500px">
<div class="big">Hvala što ste uz Prestonicu</div>
<div class="mid" style="margin-top:34px">Svi događaji na jednom mestu: Videoteka · {e(kat['naziv'])}</div>
<div class="chip" style="margin-top:56px">Pretplatite se · prestonica.rs</div></div>""", out["kraj"])

    def traka(ev: str) -> str:
        return (f'<div class="rupa"></div><div class="lin"></div><div class="tr">{ZNAK}<div class="wm"><b>PRESTONICA<i>.</i></b></div>'
                f'<div class="sep"></div>{ev}<div class="d">{e(dan.upper())}</div></div>')
    out["okvir"] = g / "okvir.png"
    crtaj(traka(f'<div class="ev"><em>{e(kat["naziv"])}</em><b>{e(meta["dogadjaj"])} · {e(meta["tema"])}</b></div>'),
          out["okvir"], "okvir")
    for i, gv in enumerate(govornici):
        p = g / f"ime{i:03d}.png"
        crtaj(traka(f'<div class="bar"></div><div class="ev ime"><b>{e(gv["ime"])}</b>'
                    f'<em>{e(gv.get("uloga") or kat["naziv"])}</em></div>'), p, "okvir")
        t = p.with_name(p.stem + "-traka.png")
        ff("-i", str(p), "-vf", f"crop={W}:{H - TRAKA_Y}:0:{TRAKA_Y}", str(t), timeout=60)
        gv["traka"] = str(t)
    for i, t in enumerate(pauze):
        p = g / f"pauza{i:03d}.png"
        crtaj(f"""{lock()}<div style="position:absolute;left:120px;top:410px;width:1600px">
<div class="chip">Pauza u radu</div><div class="big" style="margin-top:40px">{e(t)}</div></div>""", p)
        out[f"pauza{i}"] = p
    return out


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


def deo_snimak(izv: Path, a: float, b: float, okvir: Path, imena: list[dict], ociscen: bool, uspravan: bool, izlaz: Path):
    """Jedan deo izvornika [a, b] u okviru; imena govornika (8 s) preko trake, u vremenu dela.
    Slike se dekodiraju jednom i ponavljaju u filteru (loop); imena se pojavljuju tek kad dođe njihovo vreme,
    pa ni sednica od 5 sati sa stotinu govornika ne drži slike u memoriji unapred."""
    ul = ["-ss", f"{a:.2f}", "-t", f"{b - a:.2f}", "-i", str(izv), "-i", str(okvir)]
    fc = []
    if uspravan:   # uspravan snimak: cela visina, sa strane isti snimak zamućen (BREND 4)
        fc.append(f"[0:v]split[s1][s2];[s1]scale={VW // 4}:{VH // 4}:force_original_aspect_ratio=increase,crop={VW // 4}:{VH // 4},"
                  f"boxblur=10,scale={VW}:{VH},eq=brightness=-0.12[bg];[s2]scale={VW}:{VH}:force_original_aspect_ratio=decrease:force_divisible_by=2[fg];"
                  f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,fps=30[vid]")
    else:
        fc.append(f"[0:v]scale={VW}:{VH}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={VW}:{VH}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30[vid]")
    fc.append(f"[1:v]format=yuv420p,loop=loop=-1:size=1,setpts=N/30/TB[ok];[ok][vid]overlay={VX}:{VY}:shortest=1[v0]")
    zadnji = "v0"
    n_okvira = int(IME_S * 30)
    for i, gv in enumerate(imena):
        n = i + 2
        ul += ["-i", gv["traka"]]
        t0 = gv["t_deo"]
        fc.append(f"[{n}:v]format=yuva420p,loop=loop={n_okvira - 1}:size=1,setpts=N/30/TB+{t0:.2f}/TB,"
                  f"fade=t=in:st={t0:.2f}:d=0.35:alpha=1,fade=t=out:st={t0 + IME_S - 0.35:.2f}:d=0.35:alpha=1[i{i}];"
                  f"[{zadnji}][i{i}]overlay=0:{TRAKA_Y}:eof_action=pass[v{i + 1}]")
        zadnji = f"v{i + 1}"
    d = b - a
    zv = (ZVUK + "," if not ociscen else "") + f"aformat=sample_rates=48000:channel_layouts=stereo,afade=t=in:d=0.5,afade=t=out:st={max(0, d - 0.8):.2f}:d=0.8"
    fc.append(f"[0:a]{zv}[a]")
    r = ff(*ul, "-filter_complex", ";".join(fc), "-map", f"[{zadnji}]", "-map", "[a]", "-t", f"{d:.2f}",
           "-threads", NITI, *KODIRANJE, "-f", "mpegts", str(izlaz), timeout=int(d * 6) + 600)
    if r.returncode:
        raise RuntimeError("deo snimka: " + r.stderr[-400:])


def montiraj(izv: Path, rd: Path, bl, mapa: Mapa, gr: dict, govornici: list[dict], ociscen: bool) -> Path:
    # delovi zavise od plana (granice, imena): novi plan posle prekida ne sme da pokupi stare delove
    import hashlib
    otisak = hashlib.md5(json.dumps([bl, [(g["t"], g["ime"]) for g in govornici], sorted(str(v) for v in gr.values())],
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
            imena = []
            for gv in govornici:
                if a <= gv["t"] < b - 3:
                    gg = dict(gv, t_deo=gv["t"] - a)
                    if not imena or gg["t_deo"] - imena[-1]["t_deo"] >= IME_S:
                        imena.append(gg)
            tmp = f.with_suffix(".tmp")
            deo_snimak(izv, a, b, gr["okvir"], imena, ociscen, uspravan, tmp)
            tmp.replace(f)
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
    delovi.append(f"Ceo snimak, montiran bez pauza i praznog hoda. Videoteka · {kat['naziv']}.")
    if len(pog) >= 3:
        delovi.append("POGLAVLJA\n" + "\n".join(f"{hms(t)} {n}" for t, n in pog))
    delovi += [f"Izvor: zvaničan snimak, kanal {x['izvor']} (https://www.youtube.com/watch?v={x['id']}). "
               "Snimak je skraćen samo za pauze; dodati su naša grafika, imena govornika i poglavlja. "
               "Izjave učesnika su njihovi stavovi, ne stavovi Prestonice.",
               "Prestonica TV uživo 24/7: https://www.youtube.com/@prestonica/live\nSve vesti: https://prestonica.rs",
               "#Prestonica #Videoteka #" + re.sub(r"[^A-Za-zčćžšđČĆŽŠĐ]", "", kat["naziv"].split("·")[0].title())]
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


def obradi(st: dict, k: dict, x: dict, otpremi: bool = True) -> str:
    kat = next(c for c in k["kategorije"] if c["id"] == x["kat"])
    rd = RAD / "rad" / x["id"]
    rd.mkdir(parents=True, exist_ok=True)
    x["status"] = "radi"
    sacuvaj(st)
    t0 = time.time()
    izv, nas = pripremi_izvor(x, rd)
    kraj = trajanje_fajla(izv)
    reci = reci_lokalne(lokalni_snimak(x["id"])[0]) if nas else []
    if len(reci) < kraj / 20:              # manje od jedne reči na 20 s: titlovi nisu pratili ceo snimak
        reci = reci_youtube(x["id"], rd) or reci
    if len(reci) >= kraj / 20:
        x["prepis"] = "titl" if nas else "youtube"
    else:
        reci = reci_whisper(izv, rd)
        x["prepis"] = "whisper"
    if len(reci) >= kraj / 60:
        govor = [(a, b) for a, b, _ in reci]
    else:
        govor = govor_iz_tisine(izv)
        x["prepis"] = "tišina"
    bl = blokovi(govor, float(k.get("pauza_s", 60)), kraj)
    if sum(b - a for a, b in bl) < 120:
        x["status"], x["razlog"] = "preskoceno", "manje od 2 minuta govora"
        shutil.rmtree(rd, ignore_errors=True)
        return x["status"]
    mapa = Mapa(bl)
    poc = datetime.fromisoformat(x["pocetak"])
    dan = datum(poc)
    meta = x.get("meta") or opisi(x, kat, reci, bl)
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
    # pauze: koliko je trajala i kad se nastavlja (vreme po Beogradu, ako je snimak prenosa)
    pauze = []
    for i in range(1, len(bl)):
        nast = (poc + timedelta(seconds=bl[i][0])).astimezone(TZ)
        pauze.append(f"Nastavak u {nast:%H:%M}" if x.get("prenos") else "Nastavak")
    kadar = rd / "kadar.jpg"
    a0, b0 = max(bl, key=lambda p: p[1] - p[0])
    ff("-ss", f"{a0 + (b0 - a0) * 0.3:.1f}", "-i", str(izv), "-frames:v", "1", "-vf", "scale=1280:-2", str(kadar), timeout=120)
    gr = grafika(rd, kat, meta, dan, gov, pauze, kadar)
    mp4 = montiraj(izv, rd, bl, mapa, gr, gov, nas)
    trajalo = time.time() - t0
    plan = {"id": x["id"], "kat": kat["id"], "izvor_s": kraj, "zavrsno_s": mapa.ukupno, "delovi": bl, "meta": meta,
            "prepis": x["prepis"], "montaza_s": round(trajalo)}
    (rd / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1))
    log.info("Videoteka: %s montiran (%s od %s izvornika, %d delova, %s rada)", x["id"], hms(mapa.ukupno), hms(kraj),
             len(bl), hms(trajalo))
    if not otpremi:
        x["status"] = "montirano"
        return x["status"]
    priv = PRIVATNOST.get(rezim(k), "unlisted")
    yt = YT()
    naslov = f"{meta['tema']} | {meta['dogadjaj']}, {dan}"
    if len(naslov) > 100:
        naslov = f"{skrati(meta['tema'], 100 - len(meta['dogadjaj']) - len(dan) - 6)} | {meta['dogadjaj']}, {dan}"[:100]
    oznake = [str(o)[:30] for o in (meta.get("oznake") or [])][:10] + ["prestonica", "videoteka", kat["naziv"].split("·")[0].strip().lower()]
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


def sledeci(st: dict, k: dict) -> dict | None:
    pr = {c["id"]: int(c.get("prioritet", 5)) for c in k["kategorije"]}
    zrelo = sad() - timedelta(minutes=30)          # YouTube treba vremena da obradi snimak prenosa
    kandidati = [x for x in st["v"].values() if x["status"] in ("ceka", "radi", "greska") and x["pokusaji"] < 3
                 and datetime.fromisoformat(x["kraj"]) < zrelo and time.time() >= x.get("ponovo_t", 0)]
    kandidati.sort(key=lambda x: (pr.get(x["kat"], 9), -datetime.fromisoformat(x["kraj"]).timestamp()))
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
        if time.time() - pronadjeno > 600:
            pronadjeno = time.time()
            pronadji(st, k)
            sacuvaj(st)
        dan = sad().astimezone(TZ).date().isoformat()
        st["dan"] = {d: v for d, v in st["dan"].items() if d >= (sad() - timedelta(days=7)).astimezone(TZ).date().isoformat()}
        x = sledeci(st, k)
        if not x or time.time() < blok_do or st["dan"].get(dan, 0) > 3600 * float(k.get("dnevno_sati", 14)) \
                or not YT().spreman():
            time.sleep(120)
            continue
        try:
            obradi(st, k, x)
            st["dan"][dan] = st["dan"].get(dan, 0) + x["trajanje"]
        except BotBlok:
            blok_do = time.time() + 3600
            x["status"] = "ceka"
            log.warning("Videoteka: YouTube traži potvrdu da nismo bot; pauza 1 h")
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
        x["pokusaji"] = 0
        if "--ponovo" in a:          # nova završna verzija; stara ostaje na kanalu (ništa se ne briše)
            for kljuc in ("yt", "meta", "prepis"):
                x.pop(kljuc, None)
        print(obradi(st, k, x, otpremi="--bez-otpremanja" not in a))
        sacuvaj(st)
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
