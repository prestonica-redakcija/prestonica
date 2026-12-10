#!/usr/bin/env python3
"""Prestonica TV: režija kanala koji radi 24/7.

Šta radi, svakih 20 sekundi:
  1. Gleda zvanične YouTube kanale iz KANALI (podrazumevano Narodna skupština, @ParlamentSrbija):
     da li je neko uživo ili je prenos najavljen u narednih sat vremena.
  2. Dok traje prenos, ffmpeg prepisuje izvor u lokalni HLS (/data/snimak/<id>/), koji program
     pušta i iz kog se seku isečci za rezime.
  3. Svaka 2 minuta novi deo zvuka ide na prepis (ElevenLabs Scribe). Iz prepisa Claude prepoznaje
     ko govori (samo kad ga predsedavajući imenuje) i pravi rezime: tok sednice, ključne trenutke,
     odluke, da li je pauza ili kraj i kad je nastavak.
  4. Bira šta je na programu i piše /stanje.json, koji čita program/index.html:
       najava  -> prenos je najavljen u narednih 60 minuta
       uzivo   -> prenos traje i u sali se govori
       vesti / rezime -> pauza: 20 minuta vesti dana, pa 8 minuta rezimea prvog dela, i tako u krug
       posle   -> 45 minuta posle kraja: odluke, ključni trenuci sa isečcima, šta sledi
       petlja  -> sve ostalo vreme: najnovije vesti sa prestonica.rs, 24/7
  5. Služi stranicu programa, stanje.json, snimak i isečke na http://127.0.0.1:8090/.

Ključevi (promenljive okruženja): YOUTUBE_API_KEY, ANTHROPIC_API_KEY, ELEVENLABS_KEY.
Bez YouTube ključa koristi yt-dlp; bez ElevenLabs/Claude ključa kanal radi, samo bez rezimea i imena govornika.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

log = logging.getLogger("tv")
TZ = ZoneInfo("Europe/Belgrade")
OSNOVA = Path(__file__).resolve().parent
PROGRAM = OSNOVA / "program"
PODACI = Path(os.environ.get("PODACI", "/data"))
PORT = int(os.environ.get("PORT", "8090"))
# Kanali koje kanal prenosi. Format: id:ime izvora; više kanala odvojeno zarezom.
KANALI = [k.split(":", 1) for k in os.environ.get(
    "KANALI", "UCghngrfQwzJ4aaPZ-UgNIZQ:zvanični prenos Narodne skupštine").split(",") if k.strip()]
VESTI_URL = os.environ.get("VESTI_URL", "https://prestonica.rs/uzivo.json")
MODEL = os.environ.get("MODEL", "claude-sonnet-5-5")
MODEL_BRZI = os.environ.get("MODEL_BRZI", "claude-haiku-5-5")
PAUZA_VESTI_MIN, PAUZA_REZIME_MIN, POSLE_MIN = 20, 8, 45
TISINA_ZA_PAUZU = 2          # toliko uzastopnih delova prepisa (po 2 min) bez reči = pauza u sali
SEG = 4                      # sekundi po HLS delu

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) PrestonicaTV/1.0"}


def sad() -> datetime:
    return datetime.now(timezone.utc)


def iso(t: datetime | None) -> str | None:
    return t.astimezone(timezone.utc).isoformat() if t else None


def hm(t: datetime) -> str:
    return t.astimezone(TZ).strftime("%H:%M")


# ---------------------------------------------------------------- stanje koje čita program
class Stanje:
    def __init__(self):
        self.lock = threading.Lock()
        self.d = {"v": 0, "stanje": "petlja", "vesti": [], "dogadjaj": None, "govornik": None,
                  "nastavak": None, "rezime": None, "sledeci": None, "video": None}
        self.f = PODACI / "stanje.json"
        try:
            stari = json.loads(self.f.read_text())
            for k in ("vesti", "rezime", "sledeci"):
                self.d[k] = stari.get(k) or self.d[k]
        except Exception:
            pass

    def postavi(self, **kw):
        with self.lock:
            promena = any(self.d.get(k) != v for k, v in kw.items())
            if promena:
                self.d.update(kw)
                self.d["v"] += 1
                tmp = self.f.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.d, ensure_ascii=False))
                tmp.replace(self.f)

    def json(self) -> bytes:
        with self.lock:
            return json.dumps(self.d, ensure_ascii=False).encode()


ST: Stanje


class Server(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(PROGRAM), **kw)

    def log_message(self, *a):
        pass

    def translate_path(self, path):
        p = path.split("?", 1)[0]
        for pref in ("/snimak/", "/isecci/"):
            if p.startswith(pref):
                return str(PODACI / p.lstrip("/"))
        return super().translate_path(path)

    def do_GET(self):
        if self.path.split("?", 1)[0] == "/stanje.json":
            b = ST.json()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
            return
        return super().do_GET()

    def end_headers(self):
        if self.path.endswith(".m3u8"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()


# ---------------------------------------------------------------- izvori: YouTube
def rss(cid: str) -> list[str]:
    try:
        r = requests.get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}", headers=UA, timeout=15)
        ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
        return [e.findtext("yt:videoId", namespaces=ns) for e in ET.fromstring(r.content).findall("a:entry", ns)][:15]
    except Exception as e:
        log.info("RSS %s: %s", cid, e)
        return []


def yt_api(ids: list[str]) -> list[dict]:
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key or not ids:
        return []
    r = requests.get("https://www.googleapis.com/youtube/v3/videos", timeout=15, params={
        "part": "snippet,liveStreamingDetails", "id": ",".join(ids[:50]), "key": key})
    return r.json().get("items", [])


def ytdlp_uzivo(cid: str) -> dict | None:
    """Rezerva bez API ključa: yt-dlp čita stranicu /live kanala."""
    try:
        out = subprocess.run(["yt-dlp", "-J", "--no-warnings", f"https://www.youtube.com/channel/{cid}/live"],
                             capture_output=True, text=True, timeout=60).stdout
        j = json.loads(out or "{}") or {}
        if j.get("live_status") in ("is_live", "is_upcoming"):
            pocetak = datetime.fromtimestamp(j["release_timestamp"], timezone.utc) if j.get("release_timestamp") else None
            return {"id": j["id"], "naslov": j.get("title", ""), "opis": j.get("description", ""),
                    "status": "live" if j["live_status"] == "is_live" else "upcoming", "pocetak": pocetak}
    except Exception as e:
        log.info("yt-dlp /live %s: %s", cid, e)
    return None


def rucno() -> dict | None:
    """Ručni prenos za veliki događaj koji nije na zvaničnom YouTube kanalu (konferencija, protest, sednica
    sa drugog izvora): /data/rucno.json {"url": "...m3u8 ili bilo koja stranica koju yt-dlp čita",
    "naslov": "...", "izvor": "..."}. Važi dok fajl postoji; obriši ga kad je kraj."""
    try:
        d = json.loads((PODACI / "rucno.json").read_text())
        if d.get("url"):
            pocetak = datetime.fromtimestamp((PODACI / "rucno.json").stat().st_mtime, timezone.utc)
            return {"id": "rucno-" + re.sub(r"\W+", "", d["url"])[-24:], "url": d["url"], "naslov": d.get("naslov", "Uživo"),
                    "opis": "", "status": "live", "pocetak": pocetak, "izvor": d.get("izvor", "prenos uživo")}
    except FileNotFoundError:
        pass
    except Exception as e:
        log.info("rucno.json: %s", e)
    return None


def pogledaj_kanale() -> tuple[dict | None, dict | None]:
    """Vraća (prenos uživo, najava u narednih 60 min)."""
    uzivo = rucno()
    najava = None
    for cid, izvor in KANALI:
        nadjeni = []
        stavke = []
        try:
            stavke = yt_api(rss(cid))
        except Exception as e:
            log.info("YouTube API: %s", e)
        for it in stavke:
            sn, ls = it["snippet"], it.get("liveStreamingDetails") or {}
            st = sn.get("liveBroadcastContent")
            if st not in ("live", "upcoming"):
                continue
            t = ls.get("actualStartTime") or ls.get("scheduledStartTime")
            nadjeni.append({"id": it["id"], "naslov": sn.get("title", ""), "opis": sn.get("description", ""),
                            "status": st, "pocetak": datetime.fromisoformat(t.replace("Z", "+00:00")) if t else None})
        if not stavke and not os.environ.get("YOUTUBE_API_KEY"):
            x = ytdlp_uzivo(cid)
            if x:
                nadjeni.append(x)
        for n in nadjeni:
            n["izvor"] = izvor
            if n["status"] == "live" and not uzivo:
                uzivo = n
            elif n["status"] == "upcoming" and n["pocetak"] and timedelta(0) < n["pocetak"] - sad() < timedelta(minutes=60):
                if not najava or n["pocetak"] < najava["pocetak"]:
                    najava = n
    return uzivo, najava


def lepo(naslov: str) -> tuple[str, str]:
    """Iz naslova zvaničnog snimka pravi (naslov, kratko). Zvanični naslovi su često ćirilicom i sa datumom."""
    from_cir = str.maketrans({**dict(zip("абвгдђежзијклмнопрстћуфхцчшАБВГДЂЕЖЗИЈКЛМНОПРСТЋУФХЦЧШ",
                                         "abvgdđežzijklmnoprstćufhcčšABVGDĐEŽZIJKLMNOPRSTĆUFHCČŠ")),
                              "љ": "lj", "њ": "nj", "џ": "dž", "Љ": "Lj", "Њ": "Nj", "Џ": "Dž"})
    n = naslov.translate(from_cir)
    n = re.sub(r"\s*[-|,]?\s*\d{1,2}\.\s?\d{1,2}\.\s?\d{4}\.?", "", n).strip(" -|")
    kratko = "Skupština" if re.search(r"skup[sš]tin|sednic|odbor", n, re.I) else "Uživo"
    return n[:110], kratko


# ---------------------------------------------------------------- snimanje izvora
class Snimac:
    """Jedan ffmpeg po prenosu: izvor -> lokalni HLS koji se čuva ceo (za isečke i prepis)."""

    def __init__(self):
        self.id = None
        self.p: subprocess.Popen | None = None
        self.dir: Path | None = None
        self.pocetak: datetime | None = None

    def url(self, vid: str, izvor_url: str | None = None) -> str | None:
        if izvor_url and re.search(r"\.m3u8(\?|$)|^rtmps?://|^srt://", izvor_url):
            return izvor_url
        r = subprocess.run(["yt-dlp", "-g", "--no-warnings", "-f", "b[protocol^=m3u8][height<=1080]/b",
                            izvor_url or f"https://www.youtube.com/watch?v={vid}"], capture_output=True, text=True, timeout=90)
        u = (r.stdout or "").strip().splitlines()
        return u[0] if u else None

    def pokreni(self, vid: str, izvor_url: str | None = None):
        if self.id == vid and self.p and self.p.poll() is None:
            return
        self.zaustavi()
        u = self.url(vid, izvor_url)
        if not u:
            log.warning("Ne mogu da dobijem adresu prenosa %s", vid)
            return
        self.id, self.dir = vid, PODACI / "snimak" / vid
        self.dir.mkdir(parents=True, exist_ok=True)
        if not (self.dir / "izvor.m3u8").exists():
            self.pocetak = sad()
            (self.dir / "pocetak.txt").write_text(iso(self.pocetak))
        else:
            self.pocetak = datetime.fromisoformat((self.dir / "pocetak.txt").read_text().strip())
        # Nastavlja isti spisak delova posle prekida (append_list), da isečci i prepis imaju jedan vremenski tok
        self.p = subprocess.Popen(
            ["ffmpeg", "-nostdin", "-loglevel", "error", "-reconnect", "1", "-reconnect_streamed", "1",
             "-i", u, "-c", "copy", "-f", "hls", "-hls_time", str(SEG), "-hls_list_size", "0",
             "-hls_flags", "append_list+program_date_time+omit_endlist",
             "-hls_segment_filename", str(self.dir / "d%06d.ts"), str(self.dir / "izvor.m3u8")])
        log.info("Snimam prenos %s", vid)

    def radi(self) -> bool:
        return bool(self.p and self.p.poll() is None)

    def zaustavi(self):
        if self.p and self.p.poll() is None:
            self.p.terminate()
            try:
                self.p.wait(10)
            except Exception:
                self.p.kill()
        self.p = None

    def delovi(self) -> list[tuple[float, Path]]:
        """(sekunda od početka snimka, fajl) za svaki deo."""
        if not self.dir or not (self.dir / "izvor.m3u8").exists():
            return []
        out, t = [], 0.0
        for line in (self.dir / "izvor.m3u8").read_text().splitlines():
            if line.startswith("#EXTINF:"):
                dur = float(line[8:].split(",")[0])
            elif line and not line.startswith("#"):
                out.append((t, self.dir / line))
                t += dur
        return out


def iseci(sn: Snimac, od: float, do: float, ime: str) -> str | None:
    """Isečak od-do (sekunde od početka snimka) u /data/isecci/ime.mp4."""
    delovi = [(t, f) for t, f in sn.delovi() if t + SEG >= od and t <= do]
    if not delovi:
        return None
    lista = PODACI / "isecci" / (ime + ".txt")
    lista.parent.mkdir(parents=True, exist_ok=True)
    lista.write_text("".join(f"file '{f}'\n" for _, f in delovi))
    izlaz = PODACI / "isecci" / (ime + ".mp4")
    r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lista),
                        "-ss", str(max(0, od - delovi[0][0])), "-t", str(min(do - od, 120)),
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-c:a", "aac", "-movflags", "+faststart",
                        str(izlaz)], timeout=300)
    lista.unlink(missing_ok=True)
    return f"/isecci/{ime}.mp4" if r.returncode == 0 else None


# ---------------------------------------------------------------- prepis i Claude
def prepisi(mp3: Path) -> list[dict]:
    key = os.environ.get("ELEVENLABS_KEY")
    if not key:
        return []
    with open(mp3, "rb") as f:
        r = requests.post("https://api.elevenlabs.io/v1/speech-to-text", headers={"xi-api-key": key},
                          data={"model_id": os.environ.get("STT_MODEL", "scribe_v1"), "language_code": "srp",
                                "timestamps_granularity": "word", "tag_audio_events": "false"},
                          files={"file": f}, timeout=300)
    r.raise_for_status()
    return [w for w in r.json().get("words", []) if w.get("type") == "word"]


def claude(prompt: str, model: str, maks: int = 2000) -> dict | None:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    r = requests.post("https://api.anthropic.com/v1/messages", timeout=180, headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        json={"model": model, "max_tokens": maks, "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    t = "".join(b.get("text", "") for b in r.json().get("content", []))
    m = re.search(r"\{.*\}", t, re.S)
    return json.loads(m.group(0)) if m else None


class Prepis:
    """Prepis prenosa po delovima od 2 minuta, sa vremenom od početka snimka."""

    def __init__(self, sn: Snimac):
        self.sn = sn
        self.f: Path | None = None
        self.gotovo = 0.0          # do koje sekunde je prepisano
        self.tihi = 0              # uzastopni delovi bez reči
        self.redovi: list[dict] = []

    def za(self, vid: str):
        f = PODACI / "snimak" / vid / "prepis.jsonl"
        if self.f != f:
            self.f, self.redovi, self.tihi = f, [], 0
            if f.exists():
                self.redovi = [json.loads(x) for x in f.read_text().splitlines() if x.strip()]
            self.gotovo = self.redovi[-1]["do"] if self.redovi else 0.0

    def korak(self) -> bool:
        """Prepiše sledeća 2 minuta ako su snimljena. Vraća True ako je nešto urađeno."""
        delovi = self.sn.delovi()
        if not delovi or not self.f:
            return False
        kraj = delovi[-1][0] + SEG
        if kraj - self.gotovo < 120:
            return False
        od, do = self.gotovo, self.gotovo + 120
        izabrani = [f for t, f in delovi if od <= t < do]
        mp3 = self.f.parent / "deo.mp3"
        lista = self.f.parent / "deo.txt"
        lista.write_text("".join(f"file '{f}'\n" for f in izabrani))
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lista),
                        "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", str(mp3)], timeout=120)
        tekst = ""
        try:
            reci = prepisi(mp3)
            tekst = " ".join(w["text"] for w in reci).strip()
        except Exception as e:
            log.info("Prepis nije uspeo: %s", e)
        red = {"od": od, "do": do, "tekst": tekst}
        self.redovi.append(red)
        with open(self.f, "a") as fh:
            fh.write(json.dumps(red, ensure_ascii=False) + "\n")
        self.gotovo = do
        if os.environ.get("ELEVENLABS_KEY"):      # bez prepisa nema ni prepoznavanja tišine
            self.tihi = self.tihi + 1 if len(tekst.split()) < 8 else 0
        return True

    def tekst(self, pocetak: datetime, poslednjih: int | None = None) -> str:
        redovi = self.redovi[-poslednjih:] if poslednjih else self.redovi
        return "\n".join(f"[{hm(pocetak + timedelta(seconds=r['od']))}] {r['tekst']}" for r in redovi if r["tekst"])


def govornik(pr: Prepis, pocetak: datetime) -> dict | None:
    t = pr.tekst(pocetak, 3)
    if not t:
        return None
    j = claude(
        "Ovo je prepis poslednjih minuta prenosa sednice Narodne skupštine Srbije.\n"
        "Ko govori na samom kraju prepisa? Odgovori SAMO ako je ime izričito izgovoreno u prepisu (predsedavajući "
        "daje reč, ili se govornik sam predstavi). Ne pogađaj po glasu ili temi. Uloga samo ako je izgovorena "
        "(npr. narodni poslanik, ministar ...), inače prazno.\n"
        'Vrati JSON: {"ime": "..." ili null, "uloga": "..."}\n\n' + t[-6000:], MODEL_BRZI, 200)
    if j and j.get("ime"):
        return {"ime": str(j["ime"])[:40], "uloga": str(j.get("uloga") or "")[:70]}
    return None


def napravi_rezime(pr: Prepis, sn: Snimac, naslov: str) -> dict | None:
    t = pr.tekst(sn.pocetak)
    if len(t) < 400:
        return None
    j = claude(
        f"Prenos: {naslov}\nOvo je prepis prenosa iz Narodne skupštine Srbije, sa vremenom (po Beogradu) na početku "
        "svakog dela. Napravi rezime za ekran TV kanala, na srpskom latinici.\n"
        "Pravila: samo ono što stoji u prepisu; bez ocena, bez pridevа koji vrednuju; imena samo ako su izgovorena; "
        "brojevi samo ako su izgovoreni. Ako prepis nešto ne kaže, izostavi to.\n"
        "Vrati JSON:\n"
        '{"naslov": "kratak naslov, do 40 znakova, npr. Prva tri sata u Skupštini",'
        ' "dogadjaji": [{"t": "HH:MM", "naslov": "do 45 znakova", "opis": "do 60 znakova"}] (4 do 5, hronološki),'
        ' "kljucni": [{"od": "HH:MM:SS", "do": "HH:MM:SS", "naslov": "do 40 znakova"}] (3 najvažnija trenutka, svaki 40 do 90 sekundi),'
        ' "odluke": ["..."] (samo ako je bilo glasanja ili zaključaka; inače prazna lista),'
        ' "sledi": ["..."] (šta je najavljeno da sledi, ako je rečeno),'
        ' "status": "pauza" ili "kraj" ili "traje" (prema poslednjim minutima),'
        ' "nastavak": "HH:MM" ili null (samo ako je izgovoreno kad se nastavlja)}\n\n' + t[-180000:],
        MODEL, 3000)
    if not j:
        return None
    # isečci ključnih trenutaka
    isecci = []
    for n, k in enumerate((j.get("kljucni") or [])[:3]):
        try:
            od = _sek(k["od"], sn.pocetak)
            do = _sek(k["do"], sn.pocetak)
            if do <= od:
                do = od + 60
            src = iseci(sn, od, do, f"{sn.id}-{int(time.time())}-{n}")
            if src:
                isecci.append({"t": k["od"][:5], "naslov": k.get("naslov", ""), "src": src})
        except Exception as e:
            log.info("Isečak nije napravljen: %s", e)
    j["isecci"] = isecci
    return j


def _sek(hhmmss: str, pocetak: datetime) -> float:
    """HH:MM(:SS) po Beogradu -> sekunde od početka snimka."""
    p = [int(x) for x in hhmmss.split(":")]
    lok = pocetak.astimezone(TZ)
    t = lok.replace(hour=p[0], minute=p[1], second=p[2] if len(p) > 2 else 0, microsecond=0)
    return (t - lok).total_seconds()


def nastavak_vreme(hhmm: str | None) -> datetime | None:
    if not hhmm or not re.match(r"^\d{1,2}:\d{2}$", hhmm):
        return None
    h, m = map(int, hhmm.split(":"))
    t = sad().astimezone(TZ).replace(hour=h, minute=m, second=0, microsecond=0)
    return t if t > sad() else None


# ---------------------------------------------------------------- vesti
def osvezi_vesti():
    try:
        d = requests.get(VESTI_URL, headers=UA, timeout=20).json()
        v = [{"t": x["t"], "l": x.get("l", ""), "s": x.get("s", ""), "i": x.get("i", "")}
             for x in d.get("items", []) if x.get("k", "vest") == "vest" and x.get("t")][:14]
        if v:
            ST.postavi(vesti=v)
    except Exception as e:
        log.info("Vesti: %s", e)


# ---------------------------------------------------------------- glavna petlja
def glavna():
    sn = Snimac()
    pr = Prepis(sn)
    prenos = None                 # poslednji viđen prenos
    kraj_t = None                 # kad je prenos nestao
    pauza_od = None
    rezime_t = 0.0
    vesti_t = 0.0
    gov_t = 0.0
    rez = ST.d.get("rezime")
    status = "traje"

    while True:
        try:
            if time.time() - vesti_t > 300:
                osvezi_vesti()
                vesti_t = time.time()

            uz, naj = pogledaj_kanale()
            if uz:
                if not prenos or prenos["id"] != uz["id"]:
                    rez, status = None, "traje"
                prenos, kraj_t = uz, None
                sn.pokreni(uz["id"], uz.get("url"))
                pr.za(uz["id"])
            elif prenos and not kraj_t:
                kraj_t = sad()
                sn.zaustavi()
                log.info("Prenos %s više nije uživo", prenos["id"])

            # prepis: koliko god je spremno, ali ne duže od jednog kruga
            for _ in range(3):
                if not (prenos and pr.korak()):
                    break
                if sn.pocetak and time.time() - gov_t > 100:
                    try:
                        g = govornik(pr, sn.pocetak)
                        ST.postavi(govornik=g)
                    except Exception as e:
                        log.info("Govornik: %s", e)
                    gov_t = time.time()

            tisina = bool(uz) and pr.tihi >= TISINA_ZA_PAUZU
            # rezime: na ulasku u pauzu/kraj, i svakih 30 minuta dok prenos traje
            treba = prenos and sn.pocetak and (
                (not uz or tisina) and (not rez or time.time() - rezime_t > 900)
                or uz and time.time() - rezime_t > 1800)
            if treba:
                try:
                    novi = napravi_rezime(pr, sn, prenos["naslov"])
                    if novi:
                        rez = novi
                        status = novi.get("status") or status
                        nt = nastavak_vreme(novi.get("nastavak"))
                        if kraj_t:
                            novi["kraj_tekst"] = f"Prenos je završen u {hm(kraj_t)}"
                        ST.postavi(rezime=novi, nastavak=iso(nt))
                except Exception as e:
                    log.warning("Rezime: %s", e)
                rezime_t = time.time()

            # šta je na programu
            naslov, kratko = lepo(prenos["naslov"]) if prenos else ("", "")
            dog = {"naslov": naslov, "kratko": kratko, "izvor": prenos.get("izvor") if prenos else "",
                   "pocetak_prenosa": iso(prenos.get("pocetak")) if prenos else None,
                   "tema": ((rez or {}).get("dogadjaji") or [{}])[-1].get("naslov", "") if prenos else ""}
            if uz and not tisina:
                stanje, pauza_od = "uzivo", None
            elif (uz and tisina) or (kraj_t and status == "pauza" and sad() - kraj_t < timedelta(hours=4)):
                pauza_od = pauza_od or sad()
                krug = ((sad() - pauza_od).total_seconds() / 60) % (PAUZA_VESTI_MIN + PAUZA_REZIME_MIN)
                stanje = "rezime" if rez and rez.get("dogadjaji") and krug >= PAUZA_VESTI_MIN else "vesti"
            elif kraj_t and sad() - kraj_t < timedelta(minutes=POSLE_MIN) and rez:
                stanje = "posle"
            elif naj:
                stanje = "najava"
                n, k = lepo(naj["naslov"])
                dog = {"naslov": n, "kratko": k, "najava": f"Uskoro uživo: {naj['izvor']}",
                       "pocetak": iso(naj["pocetak"]), "dnevni_red": dnevni_red(naj.get("opis", ""))}
            else:
                stanje = "petlja"
                if kraj_t and sad() - kraj_t > timedelta(hours=6):
                    prenos, kraj_t, rez = None, None, None
            sledeci = {"naslov": lepo(naj["naslov"])[0], "kada": iso(naj["pocetak"])} if naj else None
            ST.postavi(stanje=stanje, dogadjaj=dog if (prenos or naj) else None, sledeci=sledeci,
                       video=f"/snimak/{sn.id}/izvor.m3u8" if uz and sn.radi() else None,
                       **({} if stanje == "uzivo" else {"govornik": None}))
        except Exception as e:
            log.exception("Greška u krugu: %s", e)
        time.sleep(20)


def dnevni_red(opis: str) -> list[str]:
    redovi = [re.sub(r"^\s*(\d+[.)]|[-•*])\s*", "", r).strip() for r in (opis or "").splitlines()]
    return [r[:80] for r in redovi if 8 < len(r) < 160][:4]


def pocisti():
    """Briše snimke starije od 3 dana."""
    while True:
        try:
            granica = time.time() - 3 * 86400
            for d in (PODACI / "snimak").glob("*"):
                if d.is_dir() and d.stat().st_mtime < granica:
                    shutil.rmtree(d, ignore_errors=True)
            for f in (PODACI / "isecci").glob("*.mp4"):
                if f.stat().st_mtime < granica:
                    f.unlink(missing_ok=True)
        except Exception:
            pass
        time.sleep(3600)


def main():
    global ST
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for p in ("snimak", "isecci"):
        (PODACI / p).mkdir(parents=True, exist_ok=True)
    ST = Stanje()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Server)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=pocisti, daemon=True).start()
    log.info("Program na http://127.0.0.1:%d/", PORT)
    if os.environ.get("PROBA"):
        # probni režim: stanje se zadaje ručno kroz /data/stanje.json, bez gledanja kanala
        while True:
            try:
                d = json.loads((PODACI / "proba.json").read_text())
                ST.postavi(**d)
            except Exception:
                pass
            time.sleep(2)
    glavna()


if __name__ == "__main__":
    main()
