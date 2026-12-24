#!/usr/bin/env python3
"""Prestonica TV: režija kanala koji radi 24/7.

Šta radi, svakih 20 sekundi:
  1. Gleda zvanične YouTube kanale iz KANALI (Narodna skupština, Grad Beograd, stranke, predsednik,
     Evropski parlament): da li je neko uživo ili je prenos najavljen u narednih sat vremena.
     Kad je više njih uživo, prednost ima onaj koji je ranije na spisku (Skupština prva).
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
  5. Titlovi uživo: svakih ~12 s snimka ide na prepis sa prepoznavanjem jezika; strani govor Claude
     prevodi na srpski. Program pušta salu KASNJENJE sekundi iza uživo, pa titl stigne na vreme.
  6. Naš glas (ElevenLabs, GLAS_VOICE): najava, ulaz u prenos, vesti u pauzi, rezime i odjava.
  7. Služi stranicu programa, stanje.json, snimak i isečke na http://127.0.0.1:8090/.

Ključevi (promenljive okruženja): YOUTUBE_API_KEY, ANTHROPIC_API_KEY, ELEVENLABS_KEY.
Bez YouTube ključa koristi yt-dlp; bez ElevenLabs/Claude ključa kanal radi, samo bez rezimea i imena govornika.
"""
from __future__ import annotations

import base64
import hashlib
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

import dnevnik as DN
from naslov import Naslov
from dogadjaji import Dogadjaji, REPRIZE as DG_REPRIZE
from x_prenos import XPrenos, obavesti as na_telefon
from x_uzivo import XUzivo
from paralelni import Paralelni
from cuvar_zvuka import CuvarZvuka
import skupstina_prenosi as NS
import tisina as IT
from raspored import Raspored

log = logging.getLogger("tv")
TZ = ZoneInfo("Europe/Belgrade")
OSNOVA = Path(__file__).resolve().parent
PROGRAM = OSNOVA / "program"
PODACI = Path(os.environ.get("PODACI", "/data"))
PORT = int(os.environ.get("PORT", "8090"))
# Zvanični kanali koje prenosimo, po prednosti. Format: id:potpis izvora:kratko ime; odvojeno zarezom.
# Samo kanali koji sami proizvode snimak (institucije, stranke); nikad tuđe televizije (autorska prava).
KANALI_PODRAZUMEVANO = ",".join([
    "UCghngrfQwzJ4aaPZ-UgNIZQ:zvanični prenos Narodne skupštine:Narodna skupština",
    "UCgbZ4CTwTf1JA5oaYFA-I0A:zvanični kanal Grada Beograda:Grad Beograd",
    "UCMcEyUEVMBONmsi-JoQM_eg:zvanični kanal Narodnog pokreta Srbije:Narodni pokret Srbije",
    "UC2pSXNbuQtoYHZFDew5-tgQ:zvanični kanal Miloša Parandilovića:Miloš Parandilović",
    "UCvq_-EH6c3LeBCay5o9LESg:zvanični kanal Aleksandra Vučića:Aleksandar Vučić",
    "UCvU4p_w08osQsrNi_I4ZtDA:European Parliament:Evropski parlament",
])
KANALI = []
for _k in (os.environ.get("KANALI") or KANALI_PODRAZUMEVANO).split(","):
    _d = [x.strip() for x in _k.split(":")]
    if _d[0]:
        KANALI.append((_d[0], _d[1] if len(_d) > 1 else "prenos uživo", _d[2] if len(_d) > 2 else "Uživo"))
# Teren (config/teren.yaml, u kontejneru /config): studenti, zborovi, stranke, institucije koji sami prenose.
# Proveravaju se ređe (TEREN_PERIOD) i samo preko YouTube API-ja, da ne opterete proxy; idu posle KANALI.
TEREN_FAJL = Path(os.environ.get("TEREN", "/config/teren.yaml"))
TEREN_PERIOD = int(os.environ.get("TEREN_PERIOD", "1200"))
TEREN_PO_KRUGU = 8
TITLOVI = os.environ.get("TITLOVI", "1") != "0"
# Prenosi sa sajta Skupštine mimo YouTube-a (skupstina_prenosi.py); SKUPSTINA_SAJT=0 isključuje.
SKUPSTINA_SAJT = os.environ.get("SKUPSTINA_SAJT", "1") != "0"
# Kanali koji prenose skupštinu i druge događaje (Daniel 21.12.): kad su oni uživo a mi nismo, tražimo isti
# zvanični izvor. Njihov signal nikad ne preuzimamo (tuđ kanal, Content ID), samo zvanični izvor koji navode.
KONKURENCIJA = [x.split(":", 1) for x in (os.environ.get("KONKURENCIJA") or
                "UChfdtWKFi2o5XHBpDK7QjjQ:Glas Srbije,UCfKejnj__kfdW089Yp7rywA:Politički Globus Srbije").split(",") if x.strip()]
KONKURENCIJA_PERIOD = int(os.environ.get("KONKURENCIJA_PERIOD", "300"))
SEDNICA = re.compile(r"седниц|sednic|заседањ|zasedanj|одбор|odbor|javno slušanje|јавно слушање", re.I)
KASNJENJE = int(os.environ.get("KASNJENJE", "30"))     # sekundi koliko program kasni za salom (titlovi)
# 15.12.: "Prestonica anker B": stariji i ozbiljniji, izabrao Daniel (stari: anker 1 Y7RCPt1vjS46FIfcW4BF)
GLAS_VOICE = os.environ.get("GLAS_VOICE") or "SNefkZFJLHW1rJcS3FU1"
GLAS_MODEL = os.environ.get("GLAS_MODEL") or "eleven_v4"
VESTI_URL = os.environ.get("VESTI_URL", "https://prestonica.rs/uzivo.json")
MODEL = os.environ.get("MODEL", "claude-sonnet-5-5")
MODEL_BRZI = os.environ.get("MODEL_BRZI", "claude-haiku-5-5")
PAUZA_VESTI_MIN, PAUZA_REZIME_MIN, POSLE_MIN = 20, 8, 45
# Dnevnik Prestonice: premijera u DNEVNIK_VREME, pravi se 25 minuta ranije; reprize svakog neparnog sata u :30
DNEVNIK = os.environ.get("DNEVNIK", "1") != "0"
# Izdanja dnevno (podrazumevano jutarnje i večernje), svako sa najnovijim vestima; između njih se svakog neparnog sata u :30 ponavlja poslednje izdanje.
# Jučerašnje izdanje se posle 04:00 više ne pušta: na ekranu je uvek današnji datum.
DNEVNIK_TERMINI = [tuple(map(int, t.split(":"))) for t in
                   (os.environ.get("DNEVNIK_TERMINI") or os.environ.get("DNEVNIK_VREME") or "07:30,19:30").split(",") if ":" in t]
DNEVNIK_VREME = "%d:%02d" % DNEVNIK_TERMINI[-1]
# Reprize jučerašnjih sednica kad ništa nije uživo
REPRIZE = os.environ.get("REPRIZE", "1") != "0"
TIHO_DB = float(os.environ.get("TIHO_DB", "-45"))   # kad prepis ne radi: sala tiša od ovoga = pauza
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
        for pref in ("/snimak/", "/isecci/", "/glas/", "/dnevnik/"):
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
        if self.path.split("?", 1)[0].endswith((".m3u8", "titlovi.json")):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()


# ---------------------------------------------------------------- izvori: YouTube
def rss(cid: str) -> list[str]:
    try:
        sadrzaj = DN.rss_xml(cid)
        if not sadrzaj:
            return []
        ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
        return [e.findtext("yt:videoId", namespaces=ns) for e in ET.fromstring(sadrzaj).findall("a:entry", ns)][:15]
    except Exception as e:
        log.info("RSS %s: %s", cid, e)
        return []


OBICNI: set[str] = set()      # obični snimci (nisu prenos): ne pitamo API ponovo, da ne trošimo kvotu


def yt_api(ids: list[str]) -> list[dict]:
    key = os.environ.get("YOUTUBE_API_KEY")
    ids = [i for i in ids if i and i not in OBICNI]
    if not key or not ids:
        return []
    r = requests.get("https://www.googleapis.com/youtube/v3/videos", timeout=15, params={
        "part": "snippet,liveStreamingDetails", "id": ",".join(ids[:50]), "key": key})
    items = r.json().get("items", [])
    for it in items:
        if it.get("snippet", {}).get("liveBroadcastContent") == "none":
            OBICNI.add(it["id"])
    return items


def ytdlp_uzivo(cid: str) -> dict | None:
    """Rezerva bez API ključa: yt-dlp čita stranicu /live kanala."""
    try:
        out = subprocess.run(DN.ytdlp("-J", "--no-warnings", f"https://www.youtube.com/channel/{cid}/live"),
                             capture_output=True, text=True, timeout=60).stdout
        j = json.loads(out or "{}") or {}
        if j.get("live_status") in ("is_live", "is_upcoming"):
            pocetak = datetime.fromtimestamp(j["release_timestamp"], timezone.utc) if j.get("release_timestamp") else None
            return {"id": j["id"], "naslov": j.get("title", ""), "opis": j.get("description", ""),
                    "status": "live" if j["live_status"] == "is_live" else "upcoming", "pocetak": pocetak}
    except Exception as e:
        log.info("yt-dlp /live %s: %s", cid, e)
    return None


_RUCNO: dict = {"t": 0.0, "lose": 0}


def _rucno_ziv(url: str) -> bool:
    """Direktan HLS ručnog prenosa: posle 3 uzastopne neuspele provere (po minut) prenos je gotov."""
    if not re.search(r"\.m3u8(\?|$)", url) or time.time() - _RUCNO["t"] < 60:
        return True
    _RUCNO["t"] = time.time()
    try:
        r = requests.get(url, headers=UA, timeout=12)
        ok = r.status_code == 200 and "#EXTM3U" in r.text
    except Exception:
        ok = False
    _RUCNO["lose"] = 0 if ok else _RUCNO["lose"] + 1
    return _RUCNO["lose"] < 3


def rucno() -> dict | None:
    """Ručni prenos za veliki događaj koji nije na zvaničnom YouTube kanalu (konferencija, protest, sednica
    sa drugog izvora): /data/rucno.json {"url": "...m3u8 ili bilo koja stranica koju yt-dlp čita",
    "naslov": "...", "izvor": "..."}. Važi dok fajl postoji; direktan .m3u8 koji prestane da radi
    se sam završi (fajl se preimenuje u rucno-<vreme>.json, ne briše se)."""
    try:
        d = json.loads((PODACI / "rucno.json").read_text())
        if d.get("url") and not _rucno_ziv(d["url"]):
            (PODACI / "rucno.json").rename(PODACI / f"rucno-{sad():%Y%m%d-%H%M}.json")
            log.info("Ručni prenos više ne radi, završen: %s", d.get("naslov", ""))
            return None
        if d.get("url"):
            pocetak = datetime.fromtimestamp((PODACI / "rucno.json").stat().st_mtime, timezone.utc)
            return {"id": "rucno-" + re.sub(r"\W+", "", d["url"])[-24:], "url": d["url"], "naslov": d.get("naslov", "Uživo"),
                    "opis": "", "status": "live", "pocetak": pocetak, "izvor": d.get("izvor", "prenos uživo")}
    except FileNotFoundError:
        pass
    except Exception as e:
        log.info("rucno.json: %s", e)
    return None


SVE_NAJAVE: list[dict] = []   # svi zakazani prenosi zvaničnih kanala (za prenose događaja, dogadjaji.py)


def pogledaj_kanale() -> tuple[dict | None, dict | None]:
    """Vraća (prenos uživo, najava u narednih 60 min); sve zakazane upisuje u SVE_NAJAVE."""
    uzivo = rucno()
    najava = None
    sve = []
    for cid, izvor, kratko in KANALI:
        if IT.aktivna() and kratko not in IT.DOZVOLJENI:
            continue                     # izborna tišina: bez stranačkih kanala
        nadjeni = []
        stavke = []
        ids = rss(cid)
        try:
            stavke = yt_api(ids)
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
        if not ids or not os.environ.get("YOUTUBE_API_KEY"):
            x = ytdlp_uzivo(cid)
            if x:
                nadjeni.append(x)
        for n in nadjeni:
            n["izvor"], n["kratko"] = izvor, kratko
            if n["status"] == "live" and not uzivo:
                uzivo = n
            elif n["status"] == "upcoming" and n["pocetak"]:
                sve.append(n)
                if timedelta(0) < n["pocetak"] - sad() < timedelta(minutes=60) and (not najava or n["pocetak"] < najava["pocetak"]):
                    najava = n
    SVE_NAJAVE[:] = sorted(sve, key=lambda n: n["pocetak"])
    # Zvanični prenosi sa sajta Skupštine (odbori, javna slušanja, predsednik, konferencije): idu odmah
    # posle plenarne sa @ParlamentSrbija, ispred ostalih kanala. Ako sajt ugrađuje YouTube prenos plenarne
    # sa drugog kanala, i on se gleda.
    if SKUPSTINA_SAJT and not (uzivo and (str(uzivo["id"]).startswith("rucno-") or uzivo.get("kratko") == "Narodna skupština")):
        ns = None
        try:
            yt = NS.plenarna_youtube()
            if yt:
                it = yt_api([yt])
                if it and it[0]["snippet"].get("liveBroadcastContent") == "live":
                    ns = {"id": yt, "naslov": it[0]["snippet"].get("title", ""), "opis": it[0]["snippet"].get("description", ""),
                          "status": "live", "pocetak": None, "izvor": NS.IZVOR, "kratko": "Narodna skupština"}
            ns = ns or NS.izaberi()
        except Exception as e:
            log.info("Skupština (sajt): %s", e)
        if ns:
            uzivo = ns
    t = None if IT.aktivna() else teren_uzivo()
    if not uzivo and t:
        uzivo = t
    k = konkurencija(uzivo)
    if k:
        uzivo = k
    return uzivo, najava


_KONK: dict = {"t": 0.0, "uzivo": [], "javljeno": set()}


def konkurencija(nas_uzivo: dict | None) -> dict | None:
    """Glas Srbije, Politički Globus Srbije: ako su uživo, a mi nemamo prenos, (1) odmah ponovo proveri sajt
    Skupštine, (2) pokuša zvanični YouTube prenos koji navode u opisu (ne njihov kanal, ne televizije).
    Svaki takav slučaj ide u dnevnik i u /data/konkurencija.json, da se vidi šta nismo uhvatili."""
    if not KONKURENCIJA or not os.environ.get("YOUTUBE_API_KEY"):
        return None
    if time.time() - _KONK["t"] >= KONKURENCIJA_PERIOD:
        _KONK["t"] = time.time()
        nadjeni = []
        for cid, ime in KONKURENCIJA:
            try:
                for it in yt_api(rss(cid)):
                    if it["snippet"].get("liveBroadcastContent") == "live":
                        nadjeni.append({"kanal": ime, "id": it["id"], "naslov": it["snippet"].get("title", ""),
                                        "opis": it["snippet"].get("description", "")})
            except Exception as e:
                log.info("Konkurencija %s: %s", ime, e)
        _KONK["uzivo"] = nadjeni
    if nas_uzivo or not _KONK["uzivo"]:
        return None
    # 1) skoro uvek je to Skupština: nova provera sajta bez čekanja
    if SKUPSTINA_SAJT:
        try:
            ns = NS.izaberi(odmah=True)
            if ns:
                return ns
        except Exception as e:
            log.info("Skupština (sajt): %s", e)
    if IT.aktivna():
        return None
    # 2) zvanični YouTube prenos naveden u njihovom opisu
    for k in _KONK["uzivo"]:
        ids = [i for i in dict.fromkeys(re.findall(r"(?:youtu\.be/|watch\?v=|/live/|embed/)([A-Za-z0-9_-]{11})", k["opis"]))
               if i != k["id"]]
        try:
            for it in yt_api(ids):
                kanal = it["snippet"].get("channelTitle", "")
                if it["snippet"].get("liveBroadcastContent") == "live" and it["snippet"].get("channelId") not in dict(KONKURENCIJA) \
                        and not DN.TV_KUCE.search(kanal):
                    log.info("Konkurencija %s uživo: zvanični izvor iz opisa %s (%s)", k["kanal"], it["id"], kanal)
                    return {"id": it["id"], "naslov": it["snippet"].get("title", ""), "opis": it["snippet"].get("description", ""),
                            "status": "live", "pocetak": None, "izvor": f"kanal: {kanal}", "kratko": kanal}
        except Exception as e:
            log.info("Konkurencija izvor: %s", e)
    novo = [k for k in _KONK["uzivo"] if k["id"] not in _KONK["javljeno"]]
    for k in novo:
        _KONK["javljeno"].add(k["id"])
        log.warning("Konkurencija uživo, a mi nemamo izvor: %s „%s“ (%s)", k["kanal"], k["naslov"][:120], k["id"])
    if novo:
        try:
            f = PODACI / "konkurencija.json"
            stari = json.loads(f.read_text()) if f.exists() else []
            stari = (stari + [{"vreme": iso(sad()), "kanal": k["kanal"], "id": k["id"], "naslov": k["naslov"]} for k in novo])[-200:]
            f.write_text(json.dumps(stari, ensure_ascii=False, indent=1))
        except Exception as e:
            log.info("konkurencija.json: %s", e)
    return None


_TEREN: list[tuple[str, str, str]] | None = None
_TEREN_T: dict[str, float] = {}
_TEREN_UZIVO: dict = {}


def teren_kanali() -> list[tuple[str, str, str]]:
    """YouTube kanali iz config/teren.yaml sa tv: true, redom iz fajla, bez onih koji su već u KANALI."""
    try:
        import yaml
        d = yaml.safe_load(TEREN_FAJL.read_text()) or {}
    except Exception as e:
        log.info("Teren: %s", e)
        return []
    vec, out = {c for c, _, _ in KANALI}, []
    for lista in d.values():
        for x in lista or []:
            cid = str((x or {}).get("youtube") or "")
            if x.get("tv") is True and re.match(r"^UC[A-Za-z0-9_-]{22}$", cid) and cid not in vec:
                vec.add(cid)
                out.append((cid, f"kanal: {x.get('ime', '')}", str(x.get("ime", "Teren"))))
    log.info("Teren: %d kanala za prenose", len(out))
    return out


def teren_uzivo() -> dict | None:
    """Prenos uživo sa terena: svaki kanal se proveri na TEREN_PERIOD, najviše TEREN_PO_KRUGU kanala po krugu,
    sva videa u jednom API pozivu (bez yt-dlp rezerve). Pronađeni prenos se prati dok traje."""
    global _TEREN
    if os.environ.get("TEREN_TV", "1") == "0" or not os.environ.get("YOUTUBE_API_KEY"):
        return None
    if _TEREN is None:
        _TEREN = teren_kanali()
    if _TEREN_UZIVO:
        try:
            it = yt_api([_TEREN_UZIVO["id"]])
            if it and it[0]["snippet"].get("liveBroadcastContent") == "live":
                return dict(_TEREN_UZIVO)
        except Exception as e:
            log.info("Teren API: %s", e)
            return dict(_TEREN_UZIVO)
        log.info("Teren: prenos %s završen", _TEREN_UZIVO["id"])
        _TEREN_UZIVO.clear()
    sada = time.time()
    na_redu = [k for k in _TEREN if sada - _TEREN_T.get(k[0], 0) >= TEREN_PERIOD][:TEREN_PO_KRUGU]
    if not na_redu:
        return None
    ids, kanal = [], {}
    for cid, izvor, kratko in na_redu:
        _TEREN_T[cid] = sada
        kanal[cid] = (izvor, kratko)
        ids += rss(cid)[:5]
    stavke = []
    for i in range(0, len(ids), 50):
        try:
            stavke += yt_api(ids[i:i + 50])
        except Exception as e:
            log.info("Teren API: %s", e)
    redosled = {c: n for n, (c, _, _) in enumerate(_TEREN)}
    zivi = [it for it in stavke if it["snippet"].get("liveBroadcastContent") == "live" and it["snippet"].get("channelId") in kanal]
    if not zivi:
        return None
    it = min(zivi, key=lambda x: redosled.get(x["snippet"]["channelId"], 999))
    sn, ls = it["snippet"], it.get("liveStreamingDetails") or {}
    t = ls.get("actualStartTime")
    izvor, kratko = kanal[sn["channelId"]]
    _TEREN_UZIVO.update({"id": it["id"], "naslov": sn.get("title", ""), "opis": sn.get("description", ""), "status": "live",
                         "pocetak": datetime.fromisoformat(t.replace("Z", "+00:00")) if t else None,
                         "izvor": izvor, "kratko": kratko, "teren": True})
    log.info("Teren: uživo %s (%s)", kratko, it["id"])
    return dict(_TEREN_UZIVO)


CIR = str.maketrans({**dict(zip("абвгдђежзијклмнопрстћуфхцчшАБВГДЂЕЖЗИЈКЛМНОПРСТЋУФХЦЧШ",
                                "abvgdđežzijklmnoprstćufhcčšABVGDĐEŽZIJKLMNOPRSTĆUFHCČŠ")),
                     "љ": "lj", "њ": "nj", "џ": "dž", "Љ": "Lj", "Њ": "Nj", "Џ": "Dž"})


def latinica(t: str) -> str:
    return (t or "").translate(CIR)


PREVEDENO: dict[str, str] = {}


def na_srpski(naslov: str) -> str:
    """Naslov stranog prenosa (npr. Evropski parlament) prevodi na srpski; srpske naslove ne dira. Pamti prevode."""
    if not naslov or re.search(r"[\u0400-\u04FF]", naslov) or re.search(r"[čćžšđ]", naslov, re.I) and izgleda_srpski(naslov):
        return naslov
    if naslov not in PREVEDENO:
        try:
            j = claude("Prevedi naslov prenosa na srpski jezik, latinicom, ekavski, kratko i prirodno, kao naslov na "
                       "televiziji. Ako je već na srpskom, vrati ga nepromenjenog. Imena ljudi ostavi kako jesu, "
                       "institucije prevedi (European Parliament = Evropski parlament, plenary session = plenarna sednica).\n"
                       f'NASLOV: {naslov}\nVrati JSON {{"naslov": "..."}}', MODEL_BRZI, 300) or {}
            PREVEDENO[naslov] = str(j.get("naslov") or "").strip() or naslov
        except Exception as e:
            log.info("Prevod naslova: %s", e)
            return naslov
    return PREVEDENO[naslov]


def lepo(naslov: str, kratko: str = "") -> tuple[str, str]:
    """Iz naslova zvaničnog snimka pravi (naslov, kratko). Zvanični naslovi su često ćirilicom i sa datumom;
    strani naslovi se prevode na srpski."""
    n = latinica(na_srpski(naslov))
    n = re.sub(r"\s*[-|,]?\s*\d{1,2}\.\s?\d{1,2}\.\s?\d{4}\.?", "", n).strip(" -|")
    if kratko == "Grad Beograd" and re.search(r"skup[sš]tin", n, re.I):
        kratko = "Skupština grada Beograda"
    if not kratko or kratko == "Uživo":
        kratko = "Narodna skupština" if re.search(r"skup[sš]tin|sednic|odbor", n, re.I) else (kratko or "Uživo")
    return n[:110], kratko


# ---------------------------------------------------------------- snimanje izvora
# Izjednačavanje glasnoće: u sali su mikrofoni različito jaki (predsedavajući tih, govornik glasan).
# dynaudnorm diže tihe delove i spušta glasne u hodu, limiter sprečava krčanje; slika ostaje netaknuta.
# blago: samo podiže tihe mikrofone do 4x (12 dB), bez pumpanja šuma sale; highpass skida brum stola
# ulaz sa mreže: ponovno spajanje i posle mrežne greške (YouTube često prekida dugačke veze), za SVAKI -i posebno
VEZA = ["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_on_network_error", "1",
        "-reconnect_on_http_error", "5xx", "-reconnect_delay_max", "20", "-rw_timeout", "30000000"]
# Zvuk sale (merenje 16.12.): stari lanac je podizao pauze ~12 dB (šuškanje papira, udarci u mikrofon postaju glasni),
# a izlaz posle pregledača je imao vrhove iznad 0 dB (pucketanje). Sada: adeclick skida udarce/pucketanja,
# afftdn spušta šum prostorije (~12 dB tiše pauze), dynaudnorm sporije i blaže, limiter sa rezervom 3 dB.
# 16.12. uveče: Daniel i dalje čuje šuškanje u pozadini (postoji već u signalu sale). RNNoise (arnndn, neuronska mreža
# koja propušta samo govor; model somnolent-hogwash = "snimak" šum / "govor" signal, bez autorskih prava) skida šum
# između reči: pauze -63 dB umesto -49 dB kod originala iste jačine. ~5 % jednog jezgra.
RNN_MODEL = Path(__file__).with_name("modeli") / "sh.rnnn"
ZVUK = os.environ.get("ZVUK_FILTER", f"highpass=f=80,arnndn=m={RNN_MODEL},"
                      "dynaudnorm=f=500:g=31:p=0.6:m=4,alimiter=limit=0.7:level=disabled")


class Snimac:
    """Jedan ffmpeg po prenosu: izvor -> lokalni HLS koji se čuva ceo (za isečke i prepis)."""

    def __init__(self):
        self.id = None
        self.p: subprocess.Popen | None = None
        self.dir: Path | None = None
        self.pocetak: datetime | None = None
        self.vod = False

    def url(self, vid: str, izvor_url: str | None = None) -> str | None:
        if izvor_url and re.search(r"\.m3u8(\?|$)|^rtmps?://|^srt://", izvor_url):
            return izvor_url
        r = subprocess.run(DN.ytdlp("-g", "--no-warnings", "-f", "b[protocol^=m3u8][height<=1080]/b",
                            izvor_url or f"https://www.youtube.com/watch?v={vid}"), capture_output=True, text=True, timeout=90)
        u = (r.stdout or "").strip().splitlines()
        return u[0] if u else None

    def pokreni(self, vid: str, izvor_url: str | None = None, od: float = 0.0):
        """od > 0 (ili snimak umesto prenosa): čita se brzinom stvarnog vremena (-re), od te sekunde snimka."""
        if self.id == vid and self.p and self.p.poll() is None:
            return
        self.razlog_kraja(vid)
        # posle „nisi bot“ odgovora YouTube-a čeka se sve duže (2, 4, 8 ... do 30 min), da se adresa ne „spali“ upornim pitanjima
        if time.time() < getattr(self, "blok_do", 0.0):
            return
        self.zaustavi()
        self.vod = izvor_url == "vod"
        if self.vod:
            # snimak: posebno slika (H.264 do 1080p) i zvuk (AAC), oba od iste sekunde, brzinom stvarnog vremena
            r = subprocess.run(DN.ytdlp("-g", "--no-warnings", "-f",
                                "bv*[height<=1080][vcodec^=avc1]+ba[acodec^=mp4a]/b[vcodec^=avc1]/b",
                                f"https://www.youtube.com/watch?v={vid}"), capture_output=True, text=True, timeout=90)
            uu = (r.stdout or "").strip().splitlines()[:2]
            greska = (r.stderr or "").strip().splitlines()[-2:]
            ulaz = sum((["-re", "-ss", f"{od:.1f}", *VEZA, *DN.ff_proxy(x), "-i", x] for x in uu), [])
            mapa = ["-map", "0:v:0", "-map", "1:a:0"] if len(uu) == 2 else []
            u = uu[0] if uu else None
        else:
            u = self.url(vid, izvor_url)
            ulaz, mapa = [*VEZA, *DN.ff_proxy(u), "-i", u], []
            greska = []
        if not u:
            log.warning("Ne mogu da dobijem adresu prenosa %s: %s", vid, DN.maskiraj(" | ".join(greska))[-400:])
            if "not a bot" in " ".join(greska) and DN.rotiraj_proxy():
                self.blok_do = time.time() + 20      # nova kućna adresa: kratak predah pa ponovo
            elif "not a bot" in " ".join(greska):
                self.blok_n = getattr(self, "blok_n", 0) + 1
                pauza = min(1800, 60 * 2 ** self.blok_n)
                self.blok_do = time.time() + pauza
                log.warning("YouTube traži proveru „nisi bot“: sledeći pokušaj za %d min", pauza // 60)
            return
        self.blok_n = 0
        self.id, self.dir = vid, PODACI / "snimak" / vid
        self.dir.mkdir(parents=True, exist_ok=True)
        if not (self.dir / "izvor.m3u8").exists():
            self.pocetak = sad()
            (self.dir / "pocetak.txt").write_text(iso(self.pocetak))
        else:
            self.pocetak = datetime.fromisoformat((self.dir / "pocetak.txt").read_text().strip())
        # Zvuk MONO: hls.js u Chromium-u stereo AAC bez oznake kodeka najavljuje kao HE-AAC (SBR, dvostruka
        # frekvencija); verovatan uzrok zvuka oktavu niže (16.12.). Mono hls.js najavljuje kao običan AAC-LC.
        # Nastavlja isti spisak delova posle prekida (append_list), da isečci i prepis imaju jedan vremenski tok
        lf = self.dir / "ffmpeg.log"
        if lf.exists() and lf.stat().st_size > 5_000_000:
            lf.write_text("")
        self.log = open(lf, "a")
        self.log.write(f"--- {iso(sad())} {vid} od {od:.0f} s\n"); self.log.flush()
        self.p = subprocess.Popen(
            ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "warning"]
            + ulaz + mapa + ["-c:v", "copy", "-af", ZVUK, "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "1", "-f", "hls", "-hls_time", str(SEG), "-hls_list_size", "0",
             "-hls_flags", "append_list+program_date_time+omit_endlist",
             "-hls_segment_filename", str(self.dir / "d%06d.ts"), str(self.dir / "izvor.m3u8")],
            stderr=self.log)
        log.info("Snimam %s %s%s", "snimak" if self.vod else "prenos", vid, f" od {od:.0f} s" if self.vod else "")

    def radi(self) -> bool:
        return bool(self.p and self.p.poll() is None)

    def razlog_kraja(self, vid: str = ""):
        """Kad snimač sam stane, upiše u dnevnik izlazni kod i poslednje redove ffmpeg-a (da se vidi zašto)."""
        if not (self.p and self.p.poll() is not None):
            return
        kod, self.p = self.p.returncode, None
        rep = []
        try:
            rep = [x for x in (self.dir / "ffmpeg.log").read_text(errors="replace").splitlines()
                   if "PPS" not in x and "no frame" not in x and "decode_slice" not in x][-4:]
        except Exception:
            pass
        self._zatvori_log()
        log.warning("Snimač %s stao (kod %s): %s", self.id or vid, kod, " | ".join(rep)[-600:])

    def _zatvori_log(self):
        if getattr(self, "log", None):
            try:
                self.log.close()
            except Exception:
                pass
            self.log = None

    def zaustavi(self):
        self._zatvori_log()
        if self.p and self.p.poll() is None:
            self.p.terminate()
            try:
                self.p.wait(10)
            except Exception:
                self.p.kill()
        self.p = None

    def snimljeno(self) -> float:
        d = self.delovi()
        return d[-1][0] + SEG if d else 0.0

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
    r = requests.post("https://api.anthropic.com/v1/messages", timeout=180 if maks <= 4000 else 600, headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        # Haiku 5.5 inače razmišlja i potroši ceo max_tokens pre odgovora (stop max_tokens, prazan odgovor)
        json={**({"thinking": {"type": "disabled"}} if "haiku" in model else {}),
              "model": model, "max_tokens": max(maks, 1024), "messages": [{"role": "user", "content": prompt + "\n\nCeo odgovor predaj isključivo pozivom alata odgovor."}],
              # odgovor kao poziv alata: API vraća već raščlanjen objekat, pa navodnik u tekstu ne može da pokvari JSON
              "tools": [{"name": "odgovor", "description": "Ceo odgovor, tačno u traženom JSON obliku.",
                         "input_schema": {"type": "object", "additionalProperties": True}}],
              "tool_choice": {"type": "auto"}})       # prinudni izbor alata ovi modeli odbijaju (400)
    r.raise_for_status()
    for b in r.json().get("content", []):
        if b.get("type") == "tool_use" and isinstance(b.get("input"), dict) and b["input"]:
            return b["input"]
    t = "".join(b.get("text", "") for b in r.json().get("content", []))
    m = re.search(r"\{.*\}", t, re.S)
    if not m:
        # bez ovoga prazan odgovor (npr. razmišljanje potrošilo max_tokens) prolazi tiho
        j = r.json()
        log.info("Claude bez odgovora: model %s, stop %s, izlaz %s tokena, tekst %d znakova",
                 model, j.get("stop_reason"), (j.get("usage") or {}).get("output_tokens"), len(t))
        return None
    try:
        return json.loads(m.group(0), strict=False)
    except json.JSONDecodeError:
        return json.loads(popravi_json(m.group(0)), strict=False)


def popravi_json(t: str) -> str:
    """Navodnik unutar teksta (npr. "Jadar" umesto „Jadar”) kvari JSON: takav navodnik se escape-uje.
    Navodnik zatvara string samo ako posle njega (bez razmaka) dolazi , : } ] ili kraj."""
    out, u_stringu, i = [], False, 0
    while i < len(t):
        c = t[i]
        if c == "\\" and u_stringu:
            out.append(t[i:i + 2]); i += 2; continue
        if c == '"':
            if not u_stringu:
                u_stringu = True
            else:
                j = i + 1
                while j < len(t) and t[j] in " \t\r\n":
                    j += 1
                if j >= len(t) or t[j] in ",:}]":
                    u_stringu = False
                else:
                    out.append('\\"'); i += 1; continue
        out.append(c); i += 1
    return "".join(out)


SRPSKI_RECI = set("je i da u na se za od su ne što sa kao ali smo ćemo bi biti koji koja koje ovo ova taj sve još već kada "
                  "hvala reč ima gospodin gospođo poslanik predsednik odbor".split())
STRANE_RECI = set("the and of is are we that this for you have will with our thank they not be it was "
                  "der die das und ist wir nicht für mit ein eine auch "
                  "le la les et est nous pour des une que dans pas "
                  "il che di per sono non della "
                  "el los que para por una con".split())


def izgleda_srpski(tekst: str) -> bool:
    """Grubo: ima li više srpskih nego stranih reči (za blokove gde prepoznavanje jezika pogreši ili
    govore dvojica na različitim jezicima). Bez ijednog znaka smatra se srpskim."""
    w = re.findall(r"[a-zčćžšđàâäéèêëîïôöùûüßñ]+", latinica(tekst).lower())
    srp = sum(x in SRPSKI_RECI or bool(re.search(r"[čćžšđ]", x)) for x in w)
    return srp >= sum(x in STRANE_RECI for x in w)


SRPSKI = {"srp", "hrv", "bos", "cnr", "sr", "hr", "bs", "sh", "hbs", "slv", "mkd"}   # slv/mkd: Scribe tako ponekad označi srpski govor


def stt(mp3: Path, jezik: str | None = None) -> tuple[list[dict], str]:
    """Prepis sa prepoznavanjem jezika: (reči sa vremenom, kod jezika). jezik: zadati jezik umesto prepoznavanja."""
    key = os.environ.get("ELEVENLABS_KEY")
    if not key:
        return [], ""
    with open(mp3, "rb") as f:
        r = requests.post("https://api.elevenlabs.io/v1/speech-to-text", headers={"xi-api-key": key},
                          data={"model_id": os.environ.get("STT_MODEL", "scribe_v1"),
                                "timestamps_granularity": "word", "tag_audio_events": "false",
                                **({"language_code": jezik} if jezik else {})},
                          files={"file": f}, timeout=120)
    r.raise_for_status()
    j = r.json()
    jez = (j.get("language_code") or "").lower()
    if not jezik and jez and jez not in SRPSKI and float(j.get("language_probability") or 1) < 0.8:
        jez += "?"                                   # nesiguran strani jezik: pozivalac odlučuje da li da ponovi na srpskom
    return [w for w in j.get("words", []) if w.get("type") == "word"], jez


def dopuni_rupe(mp3: Path, reci: list[dict], jezik: str, kraj_bloka: float, najvise: int = 3) -> list[dict]:
    """Scribe na bloku od 12 s ponekad preskoči ceo deo govora (npr. kad dvojica pričaju u isto vreme).
    Svaka tišina u prepisu duža od 2 s u kojoj se zvuk čuje kao govor prepisuje se ponovo, sama,
    i nađene reči se ubacuju na svoje mesto. Vremena su u sekundama od početka mp3 bloka."""
    import numpy as np
    try:
        raw = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(mp3), "-f", "s16le", "-ac", "1",
                              "-ar", "8000", "-"], capture_output=True, timeout=30).stdout
        x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
    except Exception:
        return reci
    if len(x) < 8000:
        return reci
    def db(a, b):
        y = x[int(max(a, 0) * 8000):int(b * 8000)]
        return 20 * np.log10(np.sqrt(np.mean(y * y)) + 1e-9) if len(y) > 800 else -99.0
    # nivo govora: srednji nivo pod rečima koje je Scribe čuo
    pod = [db(w["start"], w["end"]) for w in reci if w["end"] - w["start"] > 0.15]
    govor = float(np.median(pod)) if pod else -26.0
    granice = [0.0] + [t for w in reci for t in (w["start"], w["end"])] + [min(kraj_bloka, len(x) / 8000)]
    rupe = [(granice[i], granice[i + 1]) for i in range(0, len(granice) - 1, 2)
            if granice[i + 1] - granice[i] > 2.0 and db(granice[i], granice[i + 1]) > max(govor - 10, -40)]
    rupe.sort(key=lambda r: r[0] - r[1])
    dodato = []
    for a, b in rupe[:najvise]:
        a0 = max(a - 0.3, 0.0)
        deo = mp3.with_name("rupa.mp3")
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{a0:.2f}", "-t", f"{b - a0 + 0.3:.2f}",
                        "-i", str(mp3), "-ac", "1", "-ar", "16000", "-b:a", "48k", str(deo)], timeout=30)
        try:
            nove, _ = stt(deo, "srp" if (not jezik or jezik in SRPSKI) else None)
        except Exception as e:
            log.info("Titl rupa: %s", e)
            continue
        for w in nove:
            w["start"], w["end"] = w.get("start", 0) + a0, w.get("end", 0) + a0
            if a - 0.1 <= w["start"] and w["end"] <= b + 0.15:
                dodato.append(w)
    if dodato:
        log.info("Titl: dopunjeno %d reči u %d rupa", len(dodato), len(rupe[:najvise]))
    return sorted(reci + dodato, key=lambda w: w["start"])


def u_titlove(reci: list[dict]) -> list[dict]:
    """Reči -> redovi titla: najviše ~84 znaka, novi red na pauzi u govoru ili kraju rečenice."""
    out, cur = [], []
    for w in reci:
        if cur:
            duz = sum(len(x["text"]) + 1 for x in cur)
            if w["start"] - cur[-1]["end"] > 0.7 or duz + len(w["text"]) > 84 or (duz > 40 and cur[-1]["text"][-1:] in ".?!"):
                out.append(cur)
                cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    cues = []
    for c in out:
        r = [(x["text"].strip(), x["start"], x["end"]) for x in c]
        t = latinica(" ".join(x[0] for x in r)).strip()
        # "w": vreme svake reči (za žutu reč koja se upravo izgovara); "_r" ostaje dok se titl ne prevede
        cues.append({"od": round(c[0]["start"], 2), "do": round(max(c[-1]["end"], c[0]["start"] + 1.2), 2),
                     "t": t, "w": DN.vreme_reci(t, r), "_r": r})
    return cues


class Titlovi:
    """Titlovi uživo na srpskom. Snimak se prepisuje u blokovima od ~12 s, jezik se prepoznaje sam;
    strani govor Claude prevodi na srpski. /snimak/<id>/titlovi.json: {"cues": [{od, do, t, jezik}]},
    vreme u sekundama od početka snimka (isto kao vreme u plejeru programa)."""
    BLOK = 12

    def __init__(self, sn: Snimac):
        self.sn = sn
        self.vid = None
        self.blokovi: list[dict] = []
        self.cues: list[dict] = []
        self.gotovo = 0.0

    def za(self, vid: str):
        if vid == self.vid:
            return
        d = PODACI / "snimak" / vid
        self.vid, self.fr, self.ft = vid, d / "reci.jsonl", d / "titlovi.json"
        self.blokovi = [json.loads(x) for x in self.fr.read_text().splitlines() if x.strip()] if self.fr.exists() else []
        try:
            self.cues = json.loads(self.ft.read_text())["cues"]
        except Exception:
            self.cues = []
        self.gotovo = self.blokovi[-1]["do"] if self.blokovi else 0.0

    def korak(self) -> bool:
        if not os.environ.get("ELEVENLABS_KEY") or not self.vid or self.sn.id != self.vid:
            return False
        delovi = self.sn.delovi()
        if len(delovi) < 2:
            return False
        # posle prekida ne vraćamo se daleko unazad: titl iza slike nikome ne treba
        if delovi[-1][0] - self.gotovo > KASNJENJE * 4:
            log.info("Titl: preskačem %.0f s (zaostatak)", delovi[-1][0] - self.BLOK - self.gotovo)
            self.gotovo = delovi[-1][0] - self.BLOK
        # Blok kreće jedan deo (4 s) PRE mesta gde smo stali: reč koja je bila presečena granicom bloka
        # sada se čuje cela, sa kontekstom. Zadržavamo samo reči od mesta gde smo stali.
        izabrani, t0, do = [], None, None
        for i, (t, f) in enumerate(delovi[:-1]):
            if t + SEG + 0.01 < self.gotovo - 1.0:
                continue
            if t0 is None:
                t0 = t
            izabrani.append(f)
            if delovi[i + 1][0] - self.gotovo >= self.BLOK:
                do = delovi[i + 1][0]
                break
        if not do:
            return False
        od = self.gotovo
        mp3 = self.fr.parent / "tit.mp3"
        lista = self.fr.parent / "tit.txt"
        lista.write_text("".join(f"file '{f}'\n" for f in izabrani))
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lista),
                        "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", str(mp3)], timeout=60)
        reci, jezik, ok = [], "", False
        for pokusaj in range(3):
            try:
                reci, jezik = stt(mp3)
                # Scribe na kratkom bloku ponekad "čuje" hrvatski/engleski u srpskom govoru i tada piše pogrešan tekst;
                # nesiguran strani jezik usred srpske sednice -> isti blok ponovo, zadato na srpskom
                if jezik.endswith("?"):
                    jezik = jezik[:-1]
                    skoro = [b["jezik"] for b in self.blokovi[-3:]]
                    if skoro and all(x in SRPSKI for x in skoro):
                        reci, jezik = stt(mp3, "srp")
                ok = True
                break
            except Exception as e:
                log.info("Titl (pokušaj %d): %s", pokusaj + 1, e)
                time.sleep(2 + 3 * pokusaj)
        if not ok and delovi[-1][0] - od < KASNJENJE:
            return False                       # ima vremena: isti blok ponovo u sledećem krugu, ništa se ne gubi
        if ok:
            reci = dopuni_rupe(mp3, reci, jezik, do - t0)
        for w in reci:
            w["start"] = w.get("start", 0) + t0
            w["end"] = w.get("end", 0) + t0
        # kraj bloka: poslednja pauza u govoru pred kraj snimka; reči posle nje idu u sledeći blok (cele)
        kraj = min(do, reci[-1]["end"] + 0.02) if reci else do   # reč presečena krajem snimka nije u prepisu: ide u sledeći blok
        if reci and do - reci[-1]["end"] < 0.4:
            kraj = do - 1.5
            for a, b in zip(reci[-2::-1], reci[:0:-1]):
                if b["start"] < do - 4:
                    break
                if b["start"] - a["end"] >= 0.25:
                    kraj = b["start"] - 0.01
                    break
        reci = [w for w in reci if od - 0.2 <= w["start"] < kraj]
        # ista reč na samoj granici prepoznata u oba bloka (vremena se razlikuju za delić sekunde): samo jednom
        pre = self.blokovi[-1]["reci"][-1] if self.blokovi and self.blokovi[-1]["reci"] else None
        if pre and reci and reci[0]["text"].strip(" ,.?!").lower() == pre["t"].strip(" ,.?!").lower() \
                and abs(reci[0]["start"] - pre["s"]) < 0.5:
            reci = reci[1:]
        do = max(kraj, od + 1.0)
        novi = u_titlove(reci)
        # svaki strani govornik dobija srpski titl: i kad je ceo blok na stranom jeziku, i kad u bloku
        # govore dvojica (npr. predsedavajući na srpskom, gost na engleskom) pa je jezik bloka prepoznat kao srpski
        if novi and ((jezik and jezik not in SRPSKI) or not all(izgleda_srpski(c["t"]) for c in novi)):
            try:
                j = claude("Prevedi ove redove titla na srpski jezik, latinicom, ekavski, prirodno i tačno, kao titl na "
                           "televiziji. Redove koji su već na srpskom ostavi kako jesu (samo latinicom). "
                           "Imena ljudi i institucija ostavi kako jesu. Isti broj redova, istim redom.\n"
                           'Vrati JSON: {"t": ["...", "..."]}\n\n' + json.dumps([c["t"] for c in novi], ensure_ascii=False),
                           MODEL_BRZI, 1500)
                if j and len(j.get("t", [])) == len(novi):
                    for c, t in zip(novi, j["t"]):
                        c["t"], c["jezik"] = str(t), jezik
                        c["w"] = DN.vreme_reci(c["t"], c["_r"])   # prevod: reči raspoređene preko stvarnog govora
            except Exception as e:
                log.info("Prevod titla: %s", e)
        blok = {"od": od, "do": do, "jezik": jezik, "ok": ok, "reci": [{"t": w["text"], "s": round(w["start"], 2), "e": round(w["end"], 2)} for w in reci]}
        self.blokovi.append(blok)
        with open(self.fr, "a") as fh:
            fh.write(json.dumps(blok, ensure_ascii=False) + "\n")
        for c in novi:
            c.pop("_r", None)
        self.cues = (self.cues + novi)[-300:]
        tmp = self.ft.with_suffix(".tmp")
        tmp.write_text(json.dumps({"cues": self.cues}, ensure_ascii=False))
        tmp.replace(self.ft)
        self.gotovo = do
        return True

    def tekst(self, od: float, do: float) -> str | None:
        """Tekst prepisa za [od, do), ili None ako titlovi još nisu stigli dotle."""
        if self.gotovo < do:
            return None
        return latinica(" ".join(w["t"] for b in self.blokovi if b["do"] > od and b["od"] < do
                                 for w in b["reci"] if od <= w["s"] < do)).strip()

    def bez_prepisa(self, od: float, do: float) -> bool:
        """True ako prepis za [od, do) nije uspeo (npr. ElevenLabs 401 / nema kredita): prazan tekst tada NIJE tišina."""
        return any(b.get("ok") is False for b in self.blokovi if b["do"] > od and b["od"] < do)


def titlovi_petlja(tit: Titlovi):
    while True:
        try:
            if tit.sn.radi() and tit.sn.id:
                tit.za(tit.sn.id)
                if tit.korak():
                    continue
        except Exception as e:
            log.info("Titlovi: %s", e)
        time.sleep(2)


def glas(tekst: str) -> str | None:
    """Naš voditelj: tekst -> /glas/<hash>.mp3 (ElevenLabs). Isti tekst se pravi samo jednom."""
    key = os.environ.get("ELEVENLABS_KEY")
    tekst = re.sub(r"\s+", " ", tekst or "").strip()
    if not key or not GLAS_VOICE or not tekst:
        return None
    h = hashlib.sha1(f"{GLAS_VOICE}|{GLAS_MODEL}|{tekst}".encode()).hexdigest()[:16]
    f = PODACI / "glas" / (h + ".mp3")
    if not f.exists():
        # sa vremenom svakog slova, da program može da prikaže titlove onoga što voditelj čita
        for model in dict.fromkeys([GLAS_MODEL, "eleven_v3", "eleven_multilingual_v2"]):
            try:
                r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{GLAS_VOICE}/with-timestamps", timeout=180,
                                  params={"output_format": "mp3_44100_128"}, headers={"xi-api-key": key},
                                  json={"text": tekst[:2500], "model_id": model})
                r.raise_for_status()
                j = r.json()
                f.write_bytes(base64.b64decode(j["audio_base64"]))
                al = j.get("alignment") or {}
                try:
                    cues = DN.natpisi(al.get("characters") or [], al.get("character_start_times_seconds") or [],
                                      al.get("character_end_times_seconds") or [])
                    f.with_suffix(".json").write_text(json.dumps({"cues": cues}, ensure_ascii=False))
                except Exception as e:
                    log.info("Titlovi glasa: %s", e)
                break
            except Exception as e:
                log.info("Glas (%s): %s", model, e)
        if not f.exists():
            return None
    return f"/glas/{h}.mp3"


def prva_recenica(t: str) -> str:
    m = re.match(r"(.{30,220}?[.!?])(\s|$)", t or "")
    return m.group(1) if m else (t or "")[:200]


class Prepis:
    """Prepis prenosa po delovima od 2 minuta, sa vremenom od početka snimka.
    Kad rade titlovi, prepis se sastavlja iz njih (jedan prepis, jedan trošak)."""

    def __init__(self, sn: Snimac, tit: Titlovi | None = None):
        self.sn = sn
        self.tit = tit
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
        if self.tit and TITLOVI and os.environ.get("ELEVENLABS_KEY"):
            if self.tit.vid != self.f.parent.name:
                return False
            tekst = self.tit.tekst(od, do)
            if tekst is None:
                return False
            if self.tit.bez_prepisa(od, do):
                return self._zapisi(od, do, tekst, self._tiho([f for t, f in delovi if od <= t < do]))
            return self._zapisi(od, do, tekst)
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
            return self._zapisi(od, do, tekst, self._tiho(izabrani))
        return self._zapisi(od, do, tekst)

    @staticmethod
    def _tiho(delovi: list) -> bool:
        """Kad prepis ne radi, tišinu u sali merimo jačinom zvuka: pauza = prosečno ispod TIHO_DB.
        Ako ni merenje ne uspe, smatramo da se govori: bolje sala uživo nego vesti preko živog govornika."""
        if not delovi:
            return False
        try:
            r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", "concat:" + "|".join(str(f) for f in delovi),
                                "-vn", "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True, timeout=60)
            m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr)
            if not m:
                return False
            db = float(m.group(1))
            log.info("Prepis ne radi: jačina sale %.1f dB (%s)", db, "tišina" if db < TIHO_DB else "govor")
            return db < TIHO_DB
        except Exception as e:
            log.info("Merenje jačine: %s", e)
            return False

    def _zapisi(self, od: float, do: float, tekst: str, tiho: bool | None = None) -> bool:
        red = {"od": od, "do": do, "tekst": tekst}
        self.redovi.append(red)
        with open(self.f, "a") as fh:
            fh.write(json.dumps(red, ensure_ascii=False) + "\n")
        self.gotovo = do
        if tiho is not None:                      # prepis nije uspeo: odlučuje jačina zvuka, ne prazan tekst
            self.tihi = self.tihi + 1 if tiho else 0
        elif os.environ.get("ELEVENLABS_KEY"):    # bez prepisa nema ni prepoznavanja tišine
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
        "Ovo je prepis poslednjih minuta prenosa uživo (sednica, konferencija ili obraćanje).\n"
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
        f"Prenos: {naslov}\nOvo je prepis prenosa uživo, sa vremenom (po Beogradu) na početku "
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
class Dnevnik:
    """Pravi dnevnik jednom dnevno (u pozadini) i kaže kad je na programu."""

    def __init__(self):
        self.dn, self.traje, self.radi, self.pokusaj = None, 0.0, False, 0.0
        for f in sorted((PODACI / "dnevnik").glob("*/dnevnik.json"), reverse=True)[:1]:
            try:
                self.dn = json.loads(f.read_text())
                self.traje = DN.trajanje(self.dn, PODACI)
            except Exception:
                pass

    def napravljen(self) -> datetime | None:
        try:
            return datetime.fromisoformat(self.dn["napravljen"])
        except Exception:
            return None

    def korak(self):
        if not DNEVNIK or self.radi or time.time() - self.pokusaj < 1200:
            return
        n, s = self.napravljen(), sad().astimezone(TZ)
        novi_glas = (self.dn or {}).get("glas") != GLAS_VOICE      # promenjen voditelj: novo izdanje odmah
        termin = self.tekuci_termin(s)
        if not termin:
            return
        priprema = termin - timedelta(minutes=25)
        if n and n >= priprema and not novi_glas:
            return
        self.radi, self.pokusaj = True, time.time()
        threading.Thread(target=self._napravi, args=(termin,), daemon=True).start()

    @staticmethod
    def tekuci_termin(s: datetime) -> datetime | None:
        """Poslednje izdanje čija je priprema (25 min ranije) već počela danas."""
        za = [s.replace(hour=h, minute=m, second=0, microsecond=0) for h, m in DNEVNIK_TERMINI]
        za = [t for t in za if t - timedelta(minutes=25) <= s]
        return max(za) if za else None

    def _napravi(self, termin: datetime):
        try:
            izlaz = PODACI / "dnevnik" / termin.strftime("%Y-%m-%d-%H%M")
            sled = [(h, m) for h, m in DNEVNIK_TERMINI if (h, m) > (termin.hour, termin.minute)]
            sledeci = "%d:%02d" % sled[0] if sled else "sutra %d:%02d" % DNEVNIK_TERMINI[0]
            log.info("Dnevnik %s: pravim izdanje (%s)", termin.strftime("%H:%M"), MODEL)
            kanali = [k for k in KANALI if not IT.aktivna() or k[2] in IT.DOZVOLJENI]
            dn = DN.napravi(claude, glas, kanali, VESTI_URL, MODEL, izlaz, sledeci)
            if dn:
                dn["glas"] = GLAS_VOICE
                dn["izdanje"] = termin.strftime("%H:%M")
                (izlaz / "dnevnik.json").write_text(json.dumps(dn, ensure_ascii=False, indent=1))
                self.traje = DN.trajanje(dn, PODACI)
                self.dn = dn
                log.info("Dnevnik %s napravljen: %d priča, %.0f s", dn["izdanje"], len(dn["price"]), self.traje)
            else:
                log.warning("Dnevnik %s nije napravljen, pokušavam ponovo kasnije", termin.strftime("%H:%M"))
        except Exception as e:
            log.warning("Dnevnik: %s", e)
        finally:
            self.radi = False

    def na_programu(self) -> datetime | None:
        """Početak tekućeg emitovanja, ako je dnevnik sada na programu."""
        n = self.napravljen()
        if not n or not self.traje or IT.pre_tisine(n):
            return None
        s = sad().astimezone(TZ)
        # samo današnje izdanje (a večernje još do 04:00): nikad stari datum na ekranu
        if n.astimezone(TZ).date() != s.date() and not (s.hour < 4 and s - n < timedelta(hours=10)):
            return None
        termini = {s.replace(hour=h, minute=m, second=0, microsecond=0) for h, m in DNEVNIK_TERMINI}
        for k in (0, 1):
            t = (s - timedelta(hours=k)).replace(minute=30, second=0, microsecond=0)
            if t.hour % 2:
                termini.add(t)
        for t in sorted(termini):
            if t >= n and t <= s < t + timedelta(seconds=self.traje):
                return t
        return None


class Reprize:
    """Kad ništa nije uživo: snimci jučerašnjih sednica (odbori, plenum, Skupština grada) sa zvaničnih kanala,
    jedan po jedan, od najnovijeg. Isti program kao prenos (titlovi, ime govornika), ali sa oznakom SNIMAK.
    Urađeni se pamte u /data/reprize.json; dnevnik u :30 ih prekida, posle se nastavlja od iste sekunde."""
    SATI = 48

    def __init__(self):
        self.f = PODACI / "reprize.json"
        try:
            self.d = json.loads(self.f.read_text())
        except Exception:
            self.d = {"gotovo": [], "red": [], "osvezeno": 0, "pokusaji": {}}
        # posle restarta (npr. novi kolačići) svaki snimak dobija nove pokušaje
        self.d["pokusaji"] = {}
        try:
            self.d["red"] = self._poredaj(self.d.get("red", []))
        except Exception:
            pass
        self.pauza_od = 0.0
        self.tekuci = None

    @staticmethod
    def _poredaj(red) -> list:
        return sorted(red, key=lambda x: (not SEDNICA.search(x["naslov"]),
                                          -datetime.fromisoformat(x["kad"]).timestamp()))

    def _sacuvaj(self):
        self.f.write_text(json.dumps(self.d, ensure_ascii=False))

    def osvezi(self):
        if time.time() - self.d.get("osvezeno", 0) < (900 if self.d.get("red") else 300):
            return
        if time.time() < self.d.get("blok_do", 0):
            return                       # YouTube je tražio "nisam bot": ne kucamo dok ne prođe pauza
        self.d["osvezeno"] = time.time()
        neusp = {k: v for k, v in self.d.get("neuspeh", {}).items() if time.time() - v < 6 * 3600}
        self.d["neuspeh"] = neusp
        ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
              "media": "http://search.yahoo.com/mrss/"}
        granica = sad() - timedelta(hours=self.SATI)
        red = {r["id"]: r for r in self.d.get("red", [])}
        for cid, potpis, kratko in KANALI[:2]:            # Narodna skupština, Grad Beograd
            if time.time() < self.d.get("blok_do", 0):
                break
            try:
                sadrzaj = DN.rss_xml(cid)
                if not sadrzaj:
                    continue
                for e in ET.fromstring(sadrzaj).findall("a:entry", ns):
                    vid, nas = e.findtext("yt:videoId", namespaces=ns), e.findtext("a:title", namespaces=ns) or ""
                    op = latinica(e.findtext("media:group/media:description", namespaces=ns) or "")
                    kad = datetime.fromisoformat(e.findtext("a:published", namespaces=ns))
                    if kad < granica or vid in red or vid in self.d["gotovo"] or vid in neusp:
                        continue
                    if not re.search(r"седниц|sednic|одбор|odbor|скупштин|skup[sš]tin|заседањ|zasedanj", nas, re.I):
                        continue
                    o = subprocess.run(DN.ytdlp("--no-warnings", "--skip-download", "--print",
                                        "%(duration)s|%(live_status)s|%(timestamp)s", f"https://www.youtube.com/watch?v={vid}"),
                                       capture_output=True, text=True, timeout=90)
                    dur, ls, ts = ((o.stdout or "").strip().splitlines() or ["||"])[-1].split("|")[:3]
                    if o.returncode or not re.fullmatch(r"[\d.]+", dur or ""):
                        greska = (o.stderr or "").strip()
                        log.info("Reprize: %s nema trajanje (%s)", vid, DN.maskiraj(greska)[-160:])
                        if re.search(r"not a bot|cookies", greska, re.I) and DN.rotiraj_proxy():
                            log.warning("Reprize: YouTube traži potvrdu da nismo bot, nastavljam preko druge adrese")
                            break
                        if re.search(r"not a bot|cookies", greska, re.I):
                            # svaki novi pokušaj samo produžava blokadu IP adrese: pauza 1 h za sve snimke
                            self.d["blok_do"] = time.time() + 3600
                            log.warning("Reprize: YouTube traži potvrdu da nismo bot, pauza 1 h")
                            break
                        neusp[vid] = time.time()
                        continue
                    if ls in ("is_live", "is_upcoming") or float(dur) < 300:
                        continue
                    j = {"duration": float(dur), "timestamp": int(ts) if ts.isdigit() else None}
                    n, k = lepo(nas, kratko)
                    dan = datetime.fromtimestamp(j.get("release_timestamp") or j.get("timestamp") or kad.timestamp(), TZ)
                    red[vid] = {"id": vid, "naslov": n, "kratko": k, "izvor": potpis, "trajanje": float(j["duration"]),
                                "kad": dan.isoformat(), "datum": DN.datum_tekst(dan), "opis": op[:2500],
                                "datum_broj": f"{dan.day}. {dan.month}. {dan.year}."}
            except Exception as e:
                log.info("Reprize %s: %s", cid, e)
        # prvo sednice (odbori, plenum), pa ostalo (sastanci, konferencije); u okviru grupe OD NAJNOVIJE:
        # današnja sednica ide pre jučerašnje i prekida je (jučerašnja se kasnije nastavlja od iste sekunde)
        self.d["red"] = self._poredaj(red.values())
        self._sacuvaj()

    def sledeca(self) -> dict | None:
        for r in self.d.get("red", []):
            if r["id"] not in self.d["gotovo"] and self.d["pokusaji"].get(r["id"], 0) < 10:
                self.pauza_od = 0.0
                return r
        # svi snimci su pali (npr. YouTube privremeno odbija): posle 30 min pokušaj ponovo
        if self.d.get("pokusaji"):
            if not self.pauza_od:
                self.pauza_od = time.time()
                log.warning("Reprize: nijedan snimak ne može da se otvori, ponovo za 30 min")
            elif time.time() - self.pauza_od > 1800:
                self.d["pokusaji"], self.pauza_od = {}, 0.0
        return None

    def korak(self, sn: "Snimac") -> dict | None:
        """Pokreće/nastavlja tekuću reprizu; vraća je dok traje."""
        if IT.aktivna():                 # izborna tišina: snimci sednica čekaju, prekinuti se nastavlja od iste sekunde
            if sn.id and sn.id == self.tekuci and sn.radi():
                sn.zaustavi()
            return None
        if not REPRIZE:
            return None
        try:
            self.osvezi()
        except Exception as e:
            log.info("Reprize: %s", e)
        r = self.sledeca()
        if not r:
            return None
        if sn.id == r["id"] and sn.radi():
            return r
        # ffmpeg je stao: kraj snimka, prekid (dnevnik) ili greška
        dir_ = PODACI / "snimak" / r["id"]
        if sn.id != r["id"]:
            sn.id, sn.dir = r["id"], dir_
        bilo = sn.snimljeno() if dir_.exists() else 0.0
        if bilo >= r["trajanje"] - 20:
            self.d["gotovo"].append(r["id"])
            self._sacuvaj()
            log.info("Repriza gotova: %s", r["naslov"])
            return self.korak(sn) if self.sledeca() else None
        self.d["pokusaji"][r["id"]] = self.d["pokusaji"].get(r["id"], 0) + (1 if self.tekuci == r["id"] else 0)
        self.tekuci = r["id"]
        self._sacuvaj()
        sn.id = None
        sn.pokreni(r["id"], "vod", od=bilo)
        return r if sn.radi() else None


VREME_IKONE = {0: "vedro", 1: "vedro", 2: "oblacno", 3: "oblacno", 45: "magla", 48: "magla"}


def osvezi_ugao():
    """Ugao programa kao na pravim vestima: temperatura u Beogradu (Open-Meteo) i srednji kurs evra (NBS)."""
    u = {}
    try:
        c = requests.get("https://api.open-meteo.com/v1/forecast", timeout=15, params={
            "latitude": 44.82, "longitude": 20.46, "current": "temperature_2m,weather_code"}).json()["current"]
        kod = int(c.get("weather_code", 0))
        u["temp"] = round(float(c["temperature_2m"]))
        u["nebo"] = VREME_IKONE.get(kod) or ("sneg" if 70 <= kod <= 77 or kod in (85, 86) else "kisa" if kod >= 51 else "oblacno")
    except Exception as e:
        log.info("Vreme: %s", e)
    try:
        k = requests.get("https://kurs.resenje.org/api/v1/currencies/eur/rates/today", timeout=15).json()
        u["eur"] = f"{float(k['exchange_middle']):.2f}".replace(".", ",")
    except Exception as e:
        log.info("Kurs: %s", e)
    if u:
        ST.postavi(ugao=u)


def osvezi_vesti():
    try:
        d = requests.get(VESTI_URL, headers=UA, timeout=20).json()
        v = [{"t": x["t"], "l": x.get("l", ""), "s": x.get("s", ""), "i": x.get("i", ""), "u": x.get("u", "")}
             for x in d.get("items", []) if x.get("k", "vest") == "vest" and x.get("t")][:14]
        for a in v:                       # glava se ne seče: lica i odnos stranica naslovne slike (tv/fokus.py)
            if a["i"]:
                i = a["i"]
                f = DN.fokus(i if i.startswith("http") else str(Path(__file__).parent / "program" / i)
                             if i.startswith("slike/") else "https://prestonica.rs/" + i.lstrip("/"))
                if f:
                    a.update(f)
        # Vesti se čitaju samo u stanju "vesti" (pauza sednice). Van pauze ih niko ne čuje, a glas se plaća
        # po znaku (24.12.2026: oko 500 snimaka dnevno koji nisu išli u program), pa se tada ne prave.
        for a in v[:8] if ST.d["stanje"] == "vesti" else []:
            g = glas(f"{a['t']}. {prva_recenica(a['l'])}")
            if g:
                a["g"] = g
        if v:
            ST.postavi(vesti=v)
    except Exception as e:
        log.info("Vesti: %s", e)


# ---------------------------------------------------------------- raspored grafike prema kadru
RASPORED = os.environ.get("RASPORED", "1") != "0"
RASPORED_IZVOR: list = [None]     # folder snimka koji je sada na programu (postavlja glavna petlja)


def raspored_petlja():
    """Natpisi se sklanjaju sa glava ljudi u kadru (raspored.py); radi u svojoj niti, da ne koči režiju."""
    rs = Raspored()
    while True:
        try:
            r = rs.korak(RASPORED_IZVOR[0])
            if r is not None:
                ST.postavi(raspored=r)
        except Exception as e:
            log.info("Raspored: %s", e)
        time.sleep(3)


# ---------------------------------------------------------------- glavna petlja
def glavna():
    sn = Snimac()
    tit = Titlovi(sn)
    pr = Prepis(sn, tit)
    if TITLOVI:
        threading.Thread(target=titlovi_petlja, args=(tit,), daemon=True).start()
    if RASPORED:
        threading.Thread(target=raspored_petlja, daemon=True, name="raspored").start()
    prenos = None                 # poslednji viđen prenos
    kraj_t = None                 # kad je prenos nestao
    pauza_od = None
    rezime_t = 0.0
    vesti_t = ugao_t = 0.0
    vesti_glas = False            # da li je glas za vesti u ovoj pauzi već tražen
    gov_t = 0.0
    rez = ST.d.get("rezime")
    status = "traje"
    dnv = Dnevnik()
    rpz = Reprize()
    rp = None                     # repriza koja je sada na programu
    nsl = Naslov(claude)          # naslov i opis prenosa na YouTube-u prate temu
    xu = XUzivo(na_telefon).pokreni_nit()   # X prenosi kreću, menjaju naziv i završavaju se sami
    xp = XPrenos(xu)   # isti prenos i na X (@Prestonicars), samo Skupština i Grad
    dg = Dogadjaji(nsl, claude)   # poseban zakazani prenos za svaki događaj, pored 24/7 kanala
    cz = CuvarZvuka()             # meri izlazni zvuk; ako pregledač pusti salu oktavu niže, restartuje ga
    par = Paralelni(dg, xu)           # do 3 istovremena prenosa odbora (kao Glas Srbije)
    nsl.iskljuci = lambda: dg.ids() | par.ids()

    while True:
        try:
            u_pauzi = ST.d["stanje"] == "vesti"
            if time.time() - vesti_t > 300 or (u_pauzi and not vesti_glas):   # ulazak u pauzu: odmah napravi glas
                osvezi_vesti()
                vesti_t = time.time()
            vesti_glas = u_pauzi
            if time.time() - ugao_t > 1800:
                osvezi_ugao()
                ugao_t = time.time()

            dnv.korak()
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

            if IT.aktivna() and not uz and prenos:      # rezime prenosa završenog pre tišine se više ne pušta
                prenos, kraj_t, rez = None, None, None

            # prepis: koliko god je spremno, ali ne duže od jednog kruga
            for _ in range(3):
                if not ((prenos or rp) and pr.korak()):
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
                        ev = (novi.get("dogadjaji") or [])[:4]
                        novi["g"] = glas("Do sada: " + " ".join(f"U {e.get('t', '')}, {e.get('naslov', '')}." for e in ev)
                                         + (f" Nastavak u {novi['nastavak']}." if nt else ""))
                        if kraj_t:
                            novi["g_posle"] = glas(f"{novi['kraj_tekst']}. " + " ".join(
                                (["Odlučeno: " + "; ".join(novi.get("odluke")[:2]) + "."] if novi.get("odluke") else [])
                                + (["Sledi: " + "; ".join(novi.get("sledi")[:2]) + "."] if novi.get("sledi") else []))
                                + " Hvala što ste bili uz Prestonicu.")
                        ST.postavi(rezime=novi, nastavak=iso(nt))
                except Exception as e:
                    log.warning("Rezime: %s", e)
                rezime_t = time.time()

            # šta je na programu
            naslov, kratko = lepo(prenos["naslov"], prenos.get("kratko", "")) if prenos else ("", "")
            dog = {"naslov": naslov, "kratko": kratko, "izvor": prenos.get("izvor") if prenos else "",
                   "opis": latinica(prenos.get("opis", ""))[:2500] if prenos else "",
                   "g": glas(f"Uživo. {kratko}. {naslov}.") if uz else None,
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
                n, k = lepo(naj["naslov"], naj.get("kratko", ""))
                dog = {"naslov": n, "kratko": k, "najava": f"Uskoro uživo: {k}", "opis": latinica(naj.get("opis", ""))[:2500],
                       "g": glas(f"Uskoro uživo: {k}. {n}. Prenos počinje u {hm(naj['pocetak'])}. Ostanite uz Prestonicu."),
                       "pocetak": iso(naj["pocetak"]), "dnevni_red": dnevni_red(naj.get("opis", ""))}
            elif dnv.na_programu():
                stanje = "dnevnik"
                if rp and sn.id == rp["id"]:
                    sn.zaustavi()               # dnevnik prekida reprizu; posle se nastavlja od iste sekunde
                rp = None
            elif not prenos and not naj and (rp := rpz.korak(sn)):
                stanje = "uzivo"
                tit.za(rp["id"])
                pr.za(rp["id"])
                dog = {"naslov": rp["naslov"], "kratko": rp["kratko"], "izvor": rp["izvor"], "snimak": True,
                       "datum": rp["datum"], "datum_broj": rp.get("datum_broj") or (lambda t: f"{t.day}. {t.month}. {t.year}.")(datetime.fromisoformat(rp["kad"])), "opis": rp.get("opis", ""), "g": glas(f"Sledi snimak. {rp['kratko']}, {rp['datum']}. {rp['naslov']}.")}
            else:
                stanje = "petlja"
                if kraj_t and sad() - kraj_t > timedelta(hours=6):
                    prenos, kraj_t, rez = None, None, None
            if rp and (stanje != "uzivo" or uz):
                if not uz and sn.id == rp["id"]:
                    sn.zaustavi()               # druga emisija preuzima program; repriza se nastavlja kasnije
                rp = None
            sledeci = {"naslov": lepo(naj["naslov"])[0], "kada": iso(naj["pocetak"])} if naj else None
            ST.postavi(stanje=stanje, dogadjaj=dog if (prenos or naj or rp) else None, sledeci=sledeci,
                       video=f"/snimak/{sn.id}/izvor.m3u8" if (uz or rp) and sn.radi() else None,
                       titlovi=f"/snimak/{sn.id}/titlovi.json" if (uz or rp) and sn.radi() and TITLOVI else None,
                       kasnjenje=KASNJENJE if TITLOVI else 0,
                       dnevnik=dnv.dn, dnevnik_od=iso(dnv.na_programu()) if stanje == "dnevnik" else None,
                       **({} if stanje == "uzivo" else {"govornik": None}))
            try:
                # i u pauzi sednice signal ide dalje, da se X prenos ne prekine
                xp.korak({**uz, "naslov": naslov or uz.get("naslov"), "kratko": kratko or uz.get("kratko")} if uz else None)
            except Exception as e:
                log.info("X prenos: %s", e)
            RASPORED_IZVOR[0] = sn.dir if stanje == "uzivo" and (uz or rp) and sn.radi() else None
            # snimak ulazi u naslov tek kad se stvarno pušta; ako ne može da se otvori, naslov ostaje 24/7
            nsl.korak(stanje, dog if (prenos or naj or (rp and sn.radi())) else None, sledeci, rpz.d.get("red", []), sad())
            # za prenose sa terena se ne otvara poseban YouTube prenos događaja (samo na glavnom programu)
            # snimak sednice na programu dobija i svoj poseban prenos na kanalu (kao Glas Srbije), označen kao PRENOS
            rp_dog = ({"id": rp["id"], "naslov": rp["naslov"], "kratko": rp["kratko"], "izvor": rp["izvor"],
                       "opis": rp.get("opis", ""), "snimak": True, "kad": rp.get("kad")}
                      if rp and not uz and sn.id == rp["id"] and sn.radi() and SEDNICA.search(rp["naslov"]) else None)
            dg.korak(SVE_NAJAVE, None if (uz or {}).get("teren") else (uz or (rp_dog if DG_REPRIZE else None)), dnevni_red,
                     gotovi=set(rpz.d.get("gotovo", [])))
            try:
                par.korak(uz if uz and not uz.get("teren") else None)
            except Exception as e:
                log.info("Paralelni: %s", e)
            cz.korak(sn.dir if (uz or rp) and sn.radi() and sn.dir else None)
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
            for f in list((PODACI / "glas").glob("*.mp3")) + list((PODACI / "glas").glob("*.json")):
                if f.stat().st_mtime < time.time() - 7 * 86400:
                    f.unlink(missing_ok=True)
            for d in (PODACI / "dnevnik").glob("*"):
                if d.is_dir() and d.stat().st_mtime < time.time() - 7 * 86400:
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
    for p in ("snimak", "isecci", "glas", "dnevnik"):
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
