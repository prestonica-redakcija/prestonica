"""Dnevnik Prestonice: dnevna informativna emisija koju čita naš glas.

Kako nastaje (svakog dana u DNEVNIK_VREME, a pravi se 25 minuta ranije):
  1. Uzme vesti sa prestonica.rs iz poslednja 24 sata, sa celim tekstom, fotografijom i potpisom fotografije.
  2. Uzme snimke koje su zvanični kanali (Skupština, Grad, stranke, predsednik...) objavili poslednjih 36 sati.
  3. Claude bira 6-8 najvažnijih tema i piše tekst za čitanje, isključivo iz tih vesti.
     Svaka priča ima dva oblika: "tekst" (za ekran) i "govor" (za čitanje: brojevi i skraćenice slovima).
  4. Drugi prolaz proverava svaku rečenicu prema izvoru i izbacuje sve što u izvoru ne piše.
  5. Rečnik izgovora (IZGOVOR) se primenjuje na "govor", da voditelj uvek kaže "Eps", "Es-en-es" i slično.
  6. Glas (ElevenLabs) za svaki deo; za priče sa zvaničnim snimkom iseče se 30 sekundi slike (bez zvuka).
Rezultat: /data/dnevnik/<datum>/dnevnik.json, koji program pušta kao stanje "dnevnik".
"""
from __future__ import annotations

import html
import json
import os
import logging
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

import tisina as IT

from fokus import fokus

# Prijava na YouTube (kolačići posebnog naloga), jer YouTube blokira servere iz data centara kao „robote”
KOLACICI = Path(os.environ.get("YT_COOKIES", "/data/yt-cookies.txt"))


# Kućne (ISP) adrese za YouTube, jer YouTube sumnjiči adrese data centara. YT_PROXY može imati više adresa
# (jedna po redu ili odvojene zarezom), svaka http://korisnik:lozinka@ip:port ili IPRoyal "Copy list" HOST:PORT:USER:PASS.
# Kad YouTube jednu blokira („nisi bot“), rotiraj_proxy() prelazi na sledeću. Vrednosti se nikad ne ispisuju.
PROXY_STANJE = Path(os.environ.get("PROXY_STANJE", "/data/proxy-stanje.json"))
PROXY_BLOK = 2 * 3600          # blokiranu adresu ne koristi ponovo ovoliko sekundi


def _proxy_lista(sirovo: str) -> list[str]:
    out = []
    for p in re.split(r"[,;\s]+", sirovo or ""):
        p = p.strip()
        if not p:
            continue
        if "://" not in p and p.count(":") == 3:
            _h, _p, _u, _l = p.split(":")
            p = f"http://{_u}:{_l}@{_h}:{_p}"
        if re.match(r"^(https?|socks5h?)://([^@/\s]+@)?[A-Za-z0-9.-]*[.][A-Za-z0-9.-]+:\d{2,5}/?$", p):
            if p not in out:
                out.append(p)
        else:
            logging.getLogger(__name__).warning("YT_PROXY: jedna stavka nije ispravna adresa proxy-ja (sadržaj se ne ispisuje), preskačem je")
    return out


PROXIES = _proxy_lista(os.environ.get("YT_PROXY", ""))
PROXY = PROXIES[0] if PROXIES else ""
# Rezervne kućne adrese koje se smenjuju (npr. IPRoyal Residential, plaća se po GB): koristi ih SAMO preuzimanje
# snimaka (videoteka, arhiva) kad YouTube blokira YT_PROXY. Prenos uživo i režija ih nikad ne koriste (troše GB).
REZERVA = _proxy_lista(os.environ.get("YT_PROXY_REZERVA", ""))


def rezerva_proxy() -> str:
    """Rezervna adresa sa „lepljivom“ sesijom: ceo jedan yt-dlp poziv (link + preuzimanje) ide preko iste kućne
    adrese, jer YouTube link za preuzimanje važi samo za adresu koja ga je dobila. Svaki poziv dobija novu sesiju."""
    if not REZERVA:
        return ""
    import secrets as _s
    px = REZERVA[int(time.time()) % len(REZERVA)]
    m = re.match(r"^([a-z0-9]+://)([^:@/]+):([^@/]+)@(.+)$", px)
    if m and "iproyal" in m.group(4).lower() and "_session-" not in m.group(3):
        px = f"{m.group(1)}{m.group(2)}:{m.group(3)}_session-{_s.token_hex(4)}_lifetime-3h@{m.group(4)}"
    return px


def _pstanje() -> dict:
    try:
        d = json.loads(PROXY_STANJE.read_text())
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def aktivni_proxy() -> str:
    """Trenutna adresa (deljena preko /data između procesa: režija, videoteka, objave)."""
    global PROXY
    if PROXIES:
        PROXY = PROXIES[int(_pstanje().get("i", 0)) % len(PROXIES)]
    return PROXY


def rotiraj_proxy() -> bool:
    """YouTube je blokirao trenutnu adresu: pređi na sledeću koja nije blokirana u poslednja 2 h.
    Vraća False ako nema druge slobodne adrese (tada važe stare pauze)."""
    global PROXY
    if len(PROXIES) < 2:
        return False
    d = _pstanje()
    sada = time.time()
    i = int(d.get("i", 0)) % len(PROXIES)
    blok = {k: v for k, v in (d.get("blok") or {}).items() if sada - float(v) < PROXY_BLOK}
    blok[str(i)] = sada
    for k in range(1, len(PROXIES)):
        j = (i + k) % len(PROXIES)
        if str(j) not in blok:
            d.update(i=j, blok=blok, promena=sada)
            try:
                PROXY_STANJE.write_text(json.dumps(d))
            except Exception as e:
                logging.getLogger(__name__).warning("Proxy stanje se ne može sačuvati: %s", e)
            PROXY = PROXIES[j]
            logging.getLogger(__name__).warning("YouTube je blokirao adresu %d od %d: prelazim na adresu %d",
                                                i + 1, len(PROXIES), j + 1)
            return True
    d["blok"] = blok
    try:
        PROXY_STANJE.write_text(json.dumps(d))
    except Exception:
        pass
    logging.getLogger(__name__).warning("YouTube je blokirao svih %d adresa (poslednja 2 h): čekam", len(PROXIES))
    return False


def maskiraj(s: str) -> str:
    s = re.sub(r"://[^/\s@]+@", "://***@", s or "")
    for p in PROXIES + REZERVA:
        s = s.replace(p, "***")
    return s


def ytdlp(*a: str, px: str | None = None) -> list[str]:
    # Sa kućnom adresom kolačići samo štete: Google ih je već vezao za adresu data centra i traži „nisi bot“.
    px = aktivni_proxy() if px is None else px
    kol = KOLACICI.exists() and not px
    return ["yt-dlp", *(["--cookies", str(KOLACICI)] if kol else []),
            *(["--proxy", px] if px else []), *a]


def ff_proxy(url: str) -> list[str]:
    """ffmpeg ulaz sa YouTube servera mora ići preko iste adrese preko koje je yt-dlp dobio link."""
    px = aktivni_proxy() if "googlevideo.com" in (url or "") else ""
    return ["-http_proxy", px] if px else []


log = logging.getLogger("tv.dnevnik")
TZ = ZoneInfo("Europe/Belgrade")
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) PrestonicaTV/1.0"}

_RSS: dict[str, tuple[float, bytes]] = {}     # kanal -> (vreme, sadržaj): RSS se pita najviše jednom u 5 min
_RSS_BLOK = [0.0, 0]                          # posle odbijanja (503/HTML umesto XML-a): pauza do, broj odbijanja


def _rss_iz_api(cid: str) -> bytes:
    """Rezerva kad YouTube RSS ne radi: poslednjih 15 snimaka kanala iz YouTube Data API-ja (1 jedinica kvote),
    složeno u isti oblik kao RSS, da ostatak koda ne mora da se menja."""
    from xml.sax.saxutils import escape
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key or not cid.startswith("UC"):
        return b""
    r = requests.get("https://www.googleapis.com/youtube/v3/playlistItems", timeout=15, params={
        "part": "snippet", "playlistId": "UU" + cid[2:], "maxResults": 15, "key": key})
    if r.status_code != 200:
        log.info("RSS %s preko API-ja: odgovor %s", cid, r.status_code)
        return b""
    st = []
    for it in r.json().get("items", []):
        sn = it.get("snippet", {})
        vid = (sn.get("resourceId") or {}).get("videoId")
        if not vid:
            continue
        st.append(f"<entry><yt:videoId>{escape(vid)}</yt:videoId><title>{escape(sn.get('title', ''))}</title>"
                  f"<published>{escape(sn.get('publishedAt', '').replace('Z', '+00:00'))}</published>"
                  f"<media:group><media:description>{escape(sn.get('description', ''))}</media:description></media:group></entry>")
    return ('<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom" '
            'xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/">'
            + "".join(st) + "</feed>").encode()


def rss_xml(cid: str) -> bytes:
    """Spisak snimaka kanala u obliku YouTube RSS-a, sa kešom od 5 min. Ako YouTube RSS ne radi (od 16.12. vraća 503),
    uzima se iz YouTube Data API-ja; posle odbijanja RSS se ne pita neko vreme. Vraća b"" kad nema ničeg."""
    import time
    sada = time.time()
    if cid in _RSS and sada - _RSS[cid][0] < 300:
        return _RSS[cid][1]
    sadrzaj = b""
    if sada >= _RSS_BLOK[0]:
        try:
            r = requests.get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}", headers=UA, timeout=15)
            if r.status_code == 200 and r.content.lstrip().startswith(b"<?xml"):
                sadrzaj, _RSS_BLOK[1] = r.content, 0
            else:
                kod = r.status_code
        except Exception as e:
            kod = type(e).__name__
        if not sadrzaj:
            _RSS_BLOK[1] += 1
            pauza = min(3600, 120 * 2 ** (_RSS_BLOK[1] - 1))
            _RSS_BLOK[0] = sada + pauza
            log.warning("YouTube RSS odgovara %s: koristim API, RSS ponovo za %d min", kod, pauza // 60)
    if not sadrzaj:
        try:
            sadrzaj = _rss_iz_api(cid)
        except Exception as e:
            log.info("RSS %s preko API-ja: %s", cid, e)
    if sadrzaj:
        _RSS[cid] = (sada, sadrzaj)
        return sadrzaj
    return _RSS.get(cid, (0, b""))[1]
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
    px = aktivni_proxy()
    putevi = [{}] + ([{"http": px, "https": px}] if px else [])
    for px in putevi:
        try:
            r = requests.get(url, headers=UA, timeout=15, proxies=px or None)
            if r.status_code == 200 and r.content.lstrip().startswith(b"<?xml"):
                _RSS[cid] = (sada, r.content)
                _RSS_BLOK[1] = 0
                return r.content
            kod = r.status_code
        except Exception as e:
            kod = type(e).__name__
        log.info("RSS %s %s: odgovor %s", cid, "preko proxy-ja" if px else "direktno", kod)
    _RSS_BLOK[1] += 1
    pauza = min(1800, 120 * 2 ** (_RSS_BLOK[1] - 1))
    _RSS_BLOK[0] = sada + pauza
    log.warning("YouTube RSS ne odgovara: sledeći pokušaj za %d min", pauza // 60)
    return _RSS.get(cid, (0, b""))[1]

# Kako se skraćenice IZGOVARAJU. Na ekranu ostaje original, ovo važi samo za ono što glas čita.
# Pravilo: skraćenica koja se u srpskom čita kao reč piše se kao reč (EPS -> Eps),
# a ona koja se sriče piše se slovo po slovo (SNS -> Es-en-es).
IZGOVOR = {
    "EPS": "Eps", "NIS": "Nis", "MUP": "Mup", "BIA": "Bia", "RIK": "Rik", "REM": "Rem", "NATO": "Nato",
    "OEBS": "Oebs", "ODIHR": "Odihr", "UNICEF": "Unicef", "UNESCO": "Unesko", "FIFA": "Fifa", "UEFA": "Uefa",
    "SNS": "Es-en-es", "SPS": "Es-pe-es", "NPS": "En-pe-es", "SSP": "Es-es-pe", "DSS": "De-es-es",
    "SRS": "Es-er-es", "ZLF": "Ze-el-ef", "PSG": "Pe-es-ge", "SPC": "Es-pe-ce", "NBS": "En-be-es",
    "RTS": "Er-te-es", "RTV": "Er-te-ve", "MMF": "Em-em-ef", "EU": "E-U", "SAD": "Es-a-de",
    "GSP": "Ge-es-pe", "JKP": "Je-ka-pe", "KCS": "Ka-ce-es", "UKC": "U-ka-ce", "VMA": "Ve-em-a",
    "VBS": "Ve-be-es", "VSS": "Ve-es-es", "OJ": "O-je", "BG": "Beograd", "PDV": "Pe-de-ve",
    "SBB": "Es-be-be", "SKS": "Es-ka-es", "FK": "Ef-ka", "KK": "Ka-ka", "ABA": "Aba", "NBA": "En-be-a",
    "DIS": "Dis", "ETF": "E-te-ef", "SANU": "Sanu", "MSP": "Em-es-pe", "UN": "Ujedinjene nacije",
    "dr": "doktor", "prof.": "profesor", "mr": "magistar", "km/h": "kilometara na sat", "%": " odsto",
}
_IZG = sorted(IZGOVOR, key=len, reverse=True)
_IZG_RE = re.compile("|".join(
    (r"(?<![\w-])" + re.escape(k) + r"(?!\w)") if k[0].isalpha() and k[-1].isalpha() else re.escape(k)
    for k in _IZG))


def za_govor(t: str) -> str:
    t = _IZG_RE.sub(lambda m: IZGOVOR[m.group(0)], t or "")
    t = re.sub(r"[«»„“”\"]", "", t)
    return re.sub(r"\s+", " ", t).strip()


DANI = ["ponedeljak", "utorak", "sreda", "četvrtak", "petak", "subota", "nedelja"]
MESECI = ["januar", "februar", "mart", "april", "maj", "jun", "jul", "avgust", "septembar", "oktobar", "novembar", "decembar"]


def datum_tekst(d: datetime) -> str:
    return f"{DANI[d.weekday()]}, {d.day}. {MESECI[d.month - 1]}"


# ---------------------------------------------------------------- izvori
def vesti_dana(url: str, sati: int = 24) -> list[dict]:
    d = requests.get(url, headers=UA, timeout=20).json()
    granica = datetime.now(timezone.utc) - timedelta(hours=sati)
    out = []
    for x in d.get("items", []):
        if x.get("k", "vest") != "vest" or not x.get("t"):
            continue
        try:
            if datetime.fromisoformat(x["d"]) < granica:
                continue
        except Exception:
            pass
        out.append(x)
    return out


def clanak(u: str) -> dict:
    """Ceo tekst vesti (uvod + telo), fotografija i njen potpis sa stranice članka."""
    try:
        t = requests.get("https://prestonica.rs/" + u.lstrip("/"), headers=UA, timeout=20).text
    except Exception:
        return {}
    cist = lambda x: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x or ""))).strip()
    lead = re.search(r'<p class="art-lead">(.*?)</p>', t, re.S)
    telo = re.search(r'<div class="art-body">(.*?)<div class="share-box"', t, re.S)
    pas = [cist(lead.group(1))] if lead else []
    pas += [cist(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", telo.group(1) if telo else "", re.S)]
    fig = re.search(r'<figure class="art-fig">\s*<img src="([^"]+)".*?<figcaption>(.*?)</figcaption>', t, re.S)
    og = re.search(r'<meta property="og:image" content="([^"]+)"', t)
    return {"tekst": " ".join(p for p in pas if p)[:1800],
            "slika": html.unescape(fig.group(1)) if fig else (og.group(1) if og else ""),
            "foto": potpis(cist(fig.group(2))) if fig else ""}


def potpis(f: str) -> str:
    """Potpis fotografije za ekran: "Foto: Wikimedia Commons / ..." ili "Ilustracija · Unsplash / ..."."""
    f = re.sub(r"\s+", " ", f or "").strip()
    m = re.match(r"(?i)ilustracija\W*(?:foto:)?\s*(.*)", f)
    if m:
        return "Ilustracija" + (" · " + m.group(1) if m.group(1) else "")
    return "Foto: " + re.sub(r"(?i)^foto:\s*", "", f) if f else ""


# Stranke na svoje kanale otpremaju i TV gostovanja, bez naznake u naslovu: njihovi klipovi ne idu iza voditelja
# (Daniel 28.12.: bez TV snimaka). Kadrovi iz vizuali() ostaju, jer njih oceni_snimke pregleda na logo televizije.
STRANKE = {"UCMcEyUEVMBONmsi-JoQM_eg", "UC2pSXNbuQtoYHZFDew5-tgQ"}


def snimci_kanala(kanali: list[tuple], sati: int = 36) -> list[dict]:
    """Najnoviji snimci sa zvaničnih kanala (naslov, id, kanal), iz RSS-a."""
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    granica = datetime.now(timezone.utc) - timedelta(hours=sati)
    out = []
    for cid, potpis, kratko in kanali:
        try:
            sadrzaj = rss_xml(cid)
            if not sadrzaj:
                continue
            for e in ET.fromstring(sadrzaj).findall("a:entry", ns)[:12]:
                kad = datetime.fromisoformat(e.findtext("a:published", namespaces=ns))
                if kad >= granica:
                    out.append({"id": e.findtext("yt:videoId", namespaces=ns), "naslov": e.findtext("a:title", namespaces=ns),
                                "kanal": kratko, "potpis": potpis})
        except Exception as ex:
            log.info("RSS %s: %s", cid, ex)
    return out


def isecak(vid: str, cilj: Path, gde: float = 0.2, duzina: int = 16) -> bool:
    """Isečak slike sa zvaničnog snimka (bez zvuka: preko njega govori voditelj). gde = deo snimka (0-1)."""
    if cilj.exists():
        return True
    try:
        j = json.loads(subprocess.run(ytdlp("-J", "--no-warnings", f"https://www.youtube.com/watch?v={vid}"),
                                      capture_output=True, text=True, timeout=90).stdout or "{}")
        trajanje = float(j.get("duration") or 0)
        if trajanje < 20 or j.get("live_status") in ("is_live", "is_upcoming"):
            return False
        od = max(0.0, min(trajanje * gde, trajanje - duzina - 5, 3600))
        sirov = cilj.with_suffix(".sirov.mp4")
        subprocess.run(ytdlp("--no-warnings", "-q", "-f", "bv*[height<=1080][ext=mp4]/bv*[height<=1080]/b[height<=1080]",
                        "--download-sections", f"*{od:.0f}-{od + duzina:.0f}", "--force-keyframes-at-cuts",
                        "-o", str(sirov), f"https://www.youtube.com/watch?v={vid}"), timeout=300, check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(sirov), "-an", "-t", str(duzina),
                        "-vf", "scale=1920:-2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(cilj)], timeout=300, check=True)
        sirov.unlink(missing_ok=True)
        return cilj.exists()
    except Exception as e:
        log.info("Isečak %s: %s", vid, e)
        return False


WM_UA = {"User-Agent": "PrestonicaTV/1.0 (https://prestonica.rs; redakcija)"}


def wm_get(url: str, params: dict) -> requests.Response:
    """Wikimedia API sa jednim ponovnim pokušajem posle odbijanja zbog prečestih upita (429)."""
    r = requests.get(url, headers=WM_UA, timeout=20, params=params)
    if r.status_code == 429:
        time.sleep(4)
        r = requests.get(url, headers=WM_UA, timeout=20, params=params)
    return r


def commons(upit: str, vrsta: str = "bitmap", n: int = 2) -> list[dict]:
    """Slike (bitmap) ili snimci (video) sa Wikimedia Commons, sa autorom i licencom za potpis."""
    try:
        r = wm_get("https://commons.wikimedia.org/w/api.php", params={
            "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 8,
            "gsrsearch": f"{upit} filetype:{vrsta}", "prop": "imageinfo", "iiprop": "url|extmetadata|mime|size",
            "iiurlwidth": 1280})
        out = []
        for pg in sorted((r.json().get("query") or {}).get("pages", {}).values(), key=lambda x: x.get("index", 99)):
            ii = (pg.get("imageinfo") or [{}])[0]
            em = ii.get("extmetadata") or {}
            cist = lambda k: re.sub(r"<[^>]+>", "", html.unescape((em.get(k) or {}).get("value", ""))).strip()
            if vrsta == "bitmap" and (ii.get("width", 0) < 1000 or "svg" in ii.get("mime", "")):
                continue
            if vrsta == "video" and float(ii.get("duration") or 0) and float(ii.get("duration")) < 8:
                continue
            autor = re.sub(r"\s+", " ", cist("Artist"))[:60] or "Wikimedia Commons"
            out.append({"url": ii.get("thumburl") if vrsta == "bitmap" else ii.get("url"), "naslov": pg.get("title", ""),
                        "uspravna": ii.get("height", 0) > ii.get("width", 1) * 0.9,
                        "potpis": f"Wikimedia Commons / {autor} / {cist('LicenseShortName') or 'slobodna licenca'}"})
            if len(out) >= n:
                break
        return out
    except Exception as e:
        log.info("Commons %s: %s", upit, e)
        return []


def commons_snimak(url: str, cilj: Path, duzina: int = 14) -> bool:
    if cilj.exists():
        return True
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "2", "-t", str(duzina), "-i", url, "-an",
                        "-vf", "scale=1920:-2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(cilj)], timeout=240, check=True)
        return cilj.exists() and cilj.stat().st_size > 50000
    except Exception as e:
        log.info("Commons snimak: %s", e)
        cilj.unlink(missing_ok=True)
        return False


# Zvanični kanali koji ne prenose uživo, ali objavljuju snimke korisne za priče (samo slika, bez zvuka)
SNIMCI_DODATNO = [("UCI107ssP0hWe97m4b376KfQ", "zvanični kanal Vojske Srbije", "Vojska Srbije"),
                  ("UC8NwF3XrCUk9-FwICpY-vNA", "zvanični kanal Delegacije EU u Srbiji", "EU u Srbiji")]


def trajanje_mp3(f: Path) -> float:
    try:
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                                    capture_output=True, text=True, timeout=30).stdout.strip())
    except Exception:
        return 0.0


# ---------------------------------------------------------------- scenario
PRAVILA = """Pravila (strogo):
- Piši isključivo ono što piše u priloženim vestima. Ništa ne dodaj iz svog znanja: ni imena, ni funkcije, ni brojeve, ni datume.
- Ekavica, književni srpski, latinica, kao iskusan spiker javnog servisa: kratke jasne rečenice, prirodan red reči, bez floskula.
- Bez mišljenja i ocena. Tuđe tvrdnje uvek pripiši: "rekao je", "navodi", "prema podacima".
- Uvek navedi izvor u priči ("kako prenosi Tanjug").
- Imena stranih ljudi piši fonetski, kao u izvoru (Tramp, Makron).
- U polju "govor" sve brojeve, iznose, procente, datume i sate piši SLOVIMA, u ispravnom padežu i rodu
  ("dvadeset dva odsto", "petnaestog decembra", "u devetnaest časova", "četiri milijarde dolara").
- U polju "govor" skraćenice piši kako se izgovaraju: {izgovor}. Ostale skraćenice koje se sriču piši slovo po slovo sa crticama.
- Ne koristi navodnike, zagrade, crte ni emodžije u polju "govor". U poljima za ekran koristi samo srpske navodnike „ovako“, nikad znak ".
- Bez pozdrava po dobu dana ("dobro veče", "dobro jutro"): emisija se reprizira u različito vreme.
"""

ZADATAK = """Ti si glavni urednik i spiker Dnevnika Prestonice, informativne emisije na kanalu Prestonica TV.
Danas je {datum}. Napravi današnji dnevnik od 6 do 8 priča, ukupno oko 900 do 1100 reči za čitanje (oko 8 minuta).

Kako biraš:
- Najvažnije teme dana za građane Srbije i Beograda: politika, Skupština, Vlada, policija i pravosuđe, ekonomija, Beograd.
  Velike svetske teme samo ako su zaista dana. Najviše jedna sportska vest, na kraju.
- Ako više vesti govori o istoj temi, spoji ih u jednu priču.
- Redosled: najvažnije prvo.
- Slika iza voditelja mora da bude što stvarnija. Ako se neki od priloženih zvaničnih snimaka sigurno odnosi na priču
  (ista sednica, isti događaj, ista osoba i tema), stavi njegov id u "video" (najviše dva). Ako nisi siguran, ne stavljaj.
  Nikad ne povezuj snimak sa pričom samo po imenu osobe.
- U "arhiva" napiši 1-2 kratka upita za Wikimedia Commons (na engleskom), za stvarne snimke i fotografije onoga o čemu priča
  govori: konkretno mesto, zgrada, institucija ili javna ličnost (npr. "National Assembly of Serbia", "Belgrade Slavija square",
  "Ana Brnabić"). Nikad apstraktno ("economy", "tragedy").
- U "osobe" navedi do tri osobe koje se POMINJU u priči (ime i funkcija tačno kako piše u vesti). U "wiki" upiši tačan naslov
  njenog članka na engleskoj Vikipediji samo ako si potpuno siguran da je to ista osoba; inače "". Za "rec" upiši osnovu
  prezimena kako se izgovara u polju "govor" (npr. "Bocan" za Bocan-Harčenka).
- U "mesta" do dva konkretna mesta iz priče, kao upit za Wikimedia Commons na engleskom (npr. "Gracanica monastery",
  "Ibar bridge Mitrovica", "Palace of Serbia"). Ne ponavljaj ono što je već u "arhiva".
- U "trazi" napiši kratak upit na srpskom (3-6 reči) za pretragu zvaničnih YouTube snimaka o istoj temi, i ranijih
  (npr. "Odbor za Kosovo ambasador Rusije").
- "citat": ako vest navodi doslovnu izjavu imenovane osobe, prepiši je TAČNO kako piše u vesti (najviše 180 znakova,
  skrati na celu rečenicu), sa imenom i funkcijom iz vesti; inače null. Nikad ne prepričavaj u citat.
- "broj": ako je u vesti jedan ključan broj (iznos, procenat, broj ljudi), napiši ga za ekran ("22%", "4,2 milijarde €")
  i kratko šta znači (do 60 znakova); inače null.
- "mapa": naziv mesta gde se događaj desio, ako je to važno za priču (npr. "Kosovska Mitrovica", "Brisel"); inače "".

{pravila}

Vrati SAMO JSON:
{{"najava": {{"tekst": "...", "govor": "..."}},
  "price": [{{"vest": [indeksi vesti koje koristiš], "rub": "politika|ekonomija|drustvo|svet|hronika|kultura|sport|beograd",
             "naslov": "kratak naslov za ekran, do 70 znakova", "tekst": "2-4 rečenice za ekran", "govor": "isto, za čitanje, 60-160 reči",
             "izvor": "mediji iz vesti, npr. Tanjug, N1", "video": ["id"], "arhiva": ["upit"],
             "osobe": [{{"ime": "...", "uloga": "...", "wiki": "", "rec": "..."}}], "mesta": ["upit"], "trazi": "upit",
             "citat": {{"ko": "...", "uloga": "...", "tekst": "..."}}, "broj": {{"vrednost": "...", "opis": "..."}}, "mapa": ""}}],
  "odjava": {{"tekst": "...", "govor": "..."}}}}
Najava: "Ovo je Dnevnik Prestonice za {datum_govor}." i jednom rečenicom najavi dve-tri glavne teme.
Odjava: kratko, da se ceo tekst svih vesti nalazi na prestonica.rs i da je sledeći Dnevnik {vreme_govor}.

VESTI:
{vesti}

ZVANIČNI SNIMCI (poslednja 72 sata):
{snimci}"""

PROVERA = """Proveri scenario dnevnika rečenicu po rečenicu prema izvornim vestima.
- Svaku tvrdnju (ime, funkcija, broj, datum, mesto, ko je šta rekao) koje NEMA u izvoru izbaci ili ispravi prema izvoru.
- Proveri da "govor" i "tekst" kažu isto, da je ekavica, da su u "govor" svi brojevi slovima, padeži ispravni.
- Proveri da svaki "video" stvarno odgovara priči; ako nije sigurno, izbaci ga.
- Ne skraćuj bez potrebe i ne menjaj stil.
{pravila}
Vrati SAMO ispravljen JSON istog oblika.

IZVORNE VESTI:
{vesti}

ZVANIČNI SNIMCI:
{snimci}

SCENARIO:
{scenario}"""

BROJ_SLOVIMA = {"7:30": "sedam i trideset", "13:30": "trinaest i trideset", "19:30": "devetnaest i trideset", "20:00": "dvadeset časova", "19:00": "devetnaest časova", "21:00": "dvadeset jedan čas"}


def _sledeci_govor(vreme: str) -> str:
    """vreme = "sutra 7:30" ili "13:30" (sledeće izdanje danas) -> kako voditelj to izgovara."""
    dan, _, hm = vreme.rpartition(" ")
    return f"{'sutra' if dan == 'sutra' else 'danas'} u {BROJ_SLOVIMA.get(hm, hm)}"


def _pitaj(claude, prompt: str, model: str, maks: int) -> dict | None:
    """Claude ponekad vrati neispravan JSON (npr. navodnik u tekstu): pokušaj još jednom."""
    for pokusaj in range(3):
        try:
            d = claude(prompt, model, maks)
            if d and d.get("price"):
                return d
            log.info("Dnevnik, pokušaj %d: odgovor bez priča (%s)", pokusaj + 1, ", ".join(list(d or {})[:5]) or "prazno")
        except Exception as e:
            log.info("Dnevnik, pokušaj %d: %s", pokusaj + 1, e)
    return None


def napravi(claude, glas, kanali: list[tuple], vesti_url: str, model: str, izlaz: Path, vreme: str) -> dict | None:
    """Pravi dnevnik. claude(prompt, model, maks) -> dict; glas(tekst) -> url ili None."""
    sad = datetime.now(TZ)
    V = vesti_dana(vesti_url)[:30]
    if len(V) < 4:
        log.info("Dnevnik: premalo vesti (%d)", len(V))
        return None
    for v in V:
        v.update({k: c for k, c in clanak(v["u"]).items() if c})
    S = snimci_kanala([x for x in kanali if x[0] not in STRANKE] + SNIMCI_DODATNO, sati=72)
    vt = "\n\n".join(f"[{i}] ({v.get('s', '')}; izvori: {', '.join(v.get('src') or [])})\nNASLOV: {v['t']}\n{v.get('tekst') or v.get('l', '')}"
                     for i, v in enumerate(V))
    st = "\n".join(f"{s['id']} | {s['kanal']} | {s['naslov']}" for s in S) or "(nema)"
    izg = ", ".join(f"{k} -> {v}" for k, v in IZGOVOR.items() if k.isupper())
    pr = PRAVILA.format(izgovor=izg) + (IT.PRAVILO if IT.aktivna() else "")
    sc = _pitaj(claude, ZADATAK.format(datum=datum_tekst(sad), datum_govor=datum_tekst(sad), pravila=pr, vesti=vt, snimci=st,
                               vreme_govor=_sledeci_govor(vreme)), model, 16000)
    if not sc or not sc.get("price"):
        return None
    p2 = _pitaj(claude, PROVERA.format(pravila=pr, vesti=vt, snimci=st, scenario=json.dumps(sc, ensure_ascii=False)), model, 16000)
    if p2:
        sc = p2
    else:
        log.warning("Dnevnik: provera nije uspela ni iz drugog pokušaja")

    izlaz.mkdir(parents=True, exist_ok=True)
    ids = {s["id"]: s for s in S}
    for cid, _, potpis in list(kanali) + SNIMCI_DODATNO:
        ZVANICNI.setdefault(cid, potpis)
    price, vidjeno = [], set()        # isti snimak ili slika ne ide u dve priče
    for i, p in enumerate(sc["price"][:8]):
        izv = [V[j] for j in (p.get("vest") or []) if isinstance(j, int) and 0 <= j < len(V)]
        glavna = izv[0] if izv else {}
        stavka = {"naslov": p.get("naslov", ""), "tekst": p.get("tekst", ""), "rub": p.get("rub") or glavna.get("s", ""),
                  "izvor": p.get("izvor", ""), "u": glavna.get("u", ""),
                  "slika": glavna.get("slika") or glavna.get("i", ""), "foto": glavna.get("foto", "")}
        stavka["vizuali"] = vizuali(p, glavna, ids, izlaz, i, vidjeno)
        stavka["g"] = glas(za_govor(p.get("govor") or p.get("tekst", "")))
        price.append(stavka)
    dn = {"datum": sad.date().isoformat(), "napravljen": sad.isoformat(), "naslov": "Dnevnik Prestonice",
          "datum_tekst": datum_tekst(sad), "vreme": vreme,
          "najava": {"tekst": (sc.get("najava") or {}).get("tekst", ""),
                     "g": glas(za_govor((sc.get("najava") or {}).get("govor", "")))},
          "price": price,
          "odjava": {"tekst": (sc.get("odjava") or {}).get("tekst", ""),
                     "g": glas(za_govor((sc.get("odjava") or {}).get("govor", "")))}}
    (izlaz / "dnevnik.json").write_text(json.dumps(dn, ensure_ascii=False, indent=1))
    return dn


# Zvanični kanali čiji se snimci i kadrovi smeju koristiti iza voditelja (id -> potpis). Popunjava napravi();
# dodatni preko env SLIKE_KANALI="UC..:Potpis,UC..:Potpis". Nikad TV kuće (Content ID).
ZVANICNI: dict[str, str] = {"UCT3PvQ98S7yEEhFko77HEKg": "MUP Republike Srbije"}
for _k in (os.environ.get("SLIKE_KANALI") or "").split(","):
    if ":" in _k:
        ZVANICNI[_k.split(":")[0].strip()] = _k.split(":", 1)[1].strip()


def yt_zvanicni(upit: str, n: int = 3) -> list[dict]:
    """Snimci sa zvaničnih kanala o istoj temi (i stariji, npr. ranije posete), preko YouTube pretrage (100 jedinica)."""
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key or not upit:
        return []
    try:
        r = requests.get("https://www.googleapis.com/youtube/v3/search", timeout=15, params={
            "part": "snippet", "q": upit, "type": "video", "maxResults": 50, "regionCode": "RS",
            "relevanceLanguage": "sr", "safeSearch": "strict", "key": key})
        out = []
        for it in r.json().get("items", []):
            sn = it.get("snippet", {})
            cid, vid = sn.get("channelId"), (it.get("id") or {}).get("videoId")
            if vid and cid in ZVANICNI and sn.get("liveBroadcastContent") == "none":
                out.append({"id": vid, "naslov": html.unescape(sn.get("title", "")), "potpis": ZVANICNI[cid],
                            "datum": (sn.get("publishedAt") or "")[:10]})
            if len(out) >= n:
                break
        return out
    except Exception as e:
        log.info("YouTube pretraga %s: %s", upit, e)
        return []


def yt_kadrovi(vid: str) -> list[str]:
    """Kadrovi snimka u punoj veličini koje YouTube sam pravi (početak, sredina, kraj); bez preuzimanja snimka."""
    out = []
    for ime in ("maxresdefault", "maxres1", "maxres2", "maxres3"):
        u = f"https://i.ytimg.com/vi/{vid}/{ime}.jpg"
        try:
            r = requests.head(u, timeout=8)
            if r.status_code == 200 and int(r.headers.get("content-length") or 0) > 15000:
                out.append(u)
        except Exception:
            pass
    return out


# TV kuće i njihovi kanali: njihov snimak nikad (Content ID gasi kanal). Ime kanala se proverava i ovim rečima.
TV_KUCE = re.compile(r"\b(rts|n1|nova|pink|informer|prva|b92|happy|k1|euronews|bbc|telegraf|kurir|blic|glas srbije|insajder|"
                     r"al jazeera|cnn|studio b|televizij\w*|tv|radio|rtv|tanjug|beta|newsmax|hayat|face|nedeljnik|espreso|alo|nova s|"
                     r"mondo|danas|vreme|politika|novosti|sputnik|reuters|ap|afp|dw)\b", re.I)


def yt_svi(upit: str, n: int = 8) -> list[dict]:
    """Snimci o temi sa ostalih kanala na YouTube-u (ne zvaničnih i ne TV kuća), najnoviji među relevantnim."""
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key or not upit:
        return []
    try:
        r = requests.get("https://www.googleapis.com/youtube/v3/search", timeout=15, params={
            "part": "snippet", "q": upit, "type": "video", "maxResults": 25, "regionCode": "RS", "relevanceLanguage": "sr",
            "safeSearch": "strict", "videoEmbeddable": "true", "key": key,
            "publishedAfter": (datetime.now(timezone.utc) - timedelta(days=730)).strftime("%Y-%m-%dT%H:%M:%SZ")})
        out = []
        for it in r.json().get("items", []):
            sn = it.get("snippet", {})
            vid, kanal = (it.get("id") or {}).get("videoId"), sn.get("channelTitle", "")
            if not vid or sn.get("channelId") in ZVANICNI or TV_KUCE.search(kanal) or sn.get("liveBroadcastContent") != "none":
                continue
            out.append({"id": vid, "naslov": html.unescape(sn.get("title", "")), "kanal": kanal, "datum": (sn.get("publishedAt") or "")[:10]})
        out.sort(key=lambda x: x["datum"], reverse=True)       # najnoviji prvi
        return out[:n]
    except Exception as e:
        log.info("YouTube pretraga (svi) %s: %s", upit, e)
        return []


def oceni_snimke(prica: str, kandidati: list[dict]) -> list[dict]:
    """Claude gleda po jedan kadar iz sredine svakog snimka i ocenjuje: da li prikazuje baš ono o čemu priča govori,
    bez logoa TV kuće, bez natpisa preko slike, bez crteža i veštačke slike. Vraća dobre (ocena 7+), najbolji prvi."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key or not kandidati:
        return []
    kandidati = [dict(x, kadrovi=yt_kadrovi(x["id"])) for x in kandidati]
    kandidati = [x for x in kandidati if x["kadrovi"]]   # samo snimci čiji se kadar sigurno može otvoriti
    if not kandidati:
        return []
    sadrzaj = [{"type": "text", "text": f"Priča iz vesti:\n{prica[:1200]}\n\nSledi po jedan kadar iz svakog snimka sa YouTube-a."}]
    for k, x in enumerate(kandidati):
        sredina = next((u for u in x["kadrovi"] if "maxres2" in u), x["kadrovi"][-1])
        sadrzaj += [{"type": "text", "text": f"Snimak {k}: „{x['naslov']}” (kanal {x['kanal']}, {x['datum']})"},
                    {"type": "image", "source": {"type": "url", "url": sredina}}]
    sadrzaj.append({"type": "text", "text": (
        "Oceni svaki snimak od 0 do 10: koliko kadar stvarno prikazuje ljude, mesto ili događaj iz priče, da bi stajao iza "
        "voditelja dok je čita. 9-10: ista osoba ili isti događaj iz priče (može i ranija prilika, npr. ista osoba na drugom "
        "sastanku). 7-8: tačno mesto ili institucija iz priče. Ispod 7: sve ostalo, i kad samo naslov odgovara a kadar ne. Daj 0 ako se vidi logo ili natpis televizije (RTS, N1, Nova, Pink, Informer, Prva, K1, "
        "Euronews...), traka sa vestima, veliki tekst preko slike, crtež, karikatura, veštačka (AI) slika, mim, ili ako je "
        "kadar crn ili zamućen. Vrati SAMO JSON: {\"ocene\": [{\"snimak\": broj, \"ocena\": broj}]}")})
    try:
        r = requests.post("https://api.anthropic.com/v1/messages", timeout=120, headers={
            "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": os.environ.get("MODEL_SLIKE", "claude-sonnet-5-5"), "max_tokens": 4096,
                  "messages": [{"role": "user", "content": sadrzaj}]})
        if r.status_code != 200:
            log.info("Ocena snimaka: %s %s", r.status_code, r.text[:300])
            return []
        t = "".join(b.get("text", "") for b in r.json().get("content", []))
        oc = json.loads(re.search(r"\{.*\}", t, re.S).group(0)).get("ocene", [])
        dobri = sorted([(int(o["ocena"]), int(o["snimak"])) for o in oc
                        if isinstance(o, dict) and str(o.get("snimak", "")).isdigit() and int(o["snimak"]) < len(kandidati)
                        and float(o.get("ocena", 0)) >= 7], reverse=True)
        return [kandidati[k] for _, k in dobri]
    except Exception as e:
        log.info("Ocena snimaka: %s", e)
        return []


def mapa(mesto: str) -> dict | None:
    """Koordinate mesta (OpenStreetMap Nominatim, najviše jedan upit u sekundi) za kadar sa mapom."""
    if not mesto:
        return None
    try:
        time.sleep(1.1)
        r = requests.get("https://nominatim.openstreetmap.org/search", headers=WM_UA, timeout=15,
                         params={"q": mesto, "format": "json", "limit": 1, "accept-language": "sr-Latn"})
        j = r.json()
        if not j:
            return None
        return {"lat": round(float(j[0]["lat"]), 4), "lon": round(float(j[0]["lon"]), 4), "naziv": mesto[:40]}
    except Exception as e:
        log.info("Mapa %s: %s", mesto, e)
        return None


def portret(wiki: str) -> dict | None:
    """Fotografija osobe sa njenog članka na Vikipediji, samo ako je slobodna (na Wikimedia Commons), sa autorom."""
    if not wiki:
        return None
    try:
        r = wm_get("https://en.wikipedia.org/w/api.php", params={
            "action": "query", "format": "json", "titles": wiki, "redirects": 1, "prop": "pageimages", "piprop": "name"})
        pg = next(iter((r.json().get("query") or {}).get("pages", {}).values()), {})
        fajl = pg.get("pageimage")
        if not fajl:
            return None
        r = wm_get("https://commons.wikimedia.org/w/api.php", params={
            "action": "query", "format": "json", "titles": "File:" + fajl, "prop": "imageinfo",
            "iiprop": "url|extmetadata|size", "iiurlwidth": 1280})
        pg = next(iter((r.json().get("query") or {}).get("pages", {}).values()), {})
        ii = (pg.get("imageinfo") or [{}])[0]
        if not ii.get("thumburl") or ii.get("width", 0) < 800:
            return None                    # nije na Commons (npr. neslobodna slika sa en.wiki) ili premala (mutna na ekranu)
        em = ii.get("extmetadata") or {}
        cist = lambda k: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html.unescape((em.get(k) or {}).get("value", "")))).strip()
        return {"url": ii["thumburl"], "uspravna": ii.get("height", 0) > ii.get("width", 1) * 0.9,
                "potpis": f"Foto: {cist('Artist')[:50] or 'Wikimedia Commons'} / {cist('LicenseShortName') or 'slobodna licenca'}"}
    except Exception as e:
        log.info("Portret %s: %s", wiki, e)
        return None


def vizuali(p: dict, glavna: dict, ids: dict, izlaz: Path, i: int, vidjeno: set | None = None) -> list[dict]:
    """Šta ide na veliki ekran dok voditelj čita, redom: današnji zvanični snimci, fotografija iz vesti, osobe koje se
    pominju (sa imenom i funkcijom), mesta, kadrovi zvaničnih snimaka o istoj temi (i ranijih), arhiva sa Commons.
    Najviše 10; ista slika ili snimak se ne ponavlja ni u priči ni u celom dnevniku. Stavka osobe ima "rec": kad voditelj
    izgovori to prezime, program prebacuje na njenu fotografiju."""
    vidjeno = set() if vidjeno is None else vidjeno
    out = []

    def dodaj(x: dict) -> bool:
        k = (x.get("src") or json.dumps(x, ensure_ascii=False, sort_keys=True)).split("?")[0]
        if k in vidjeno or len(out) >= 10:
            return False
        vidjeno.add(k)
        if x.get("t") == "slika":
            # glava se nikad ne seče: lica i odnos stranica; uspravna slika ide cela preko zamućene iste slike
            f = fokus(x.get("src", ""))
            if not f and str(x.get("src", "")).startswith("http"):
                return False                 # slika se ne otvara: ne ide na ekran
            if f:
                # samo oštro na 1920x1080: položena slika bar 1200 px širine, uspravna (cela preko zamućene) bar 900 px visine
                if f.get("w") and not (f["w"] >= 1200 or (f["ar"] < 0.9 and f.get("h", 0) >= 900)):
                    log.info("Vizual premali (%sx%s): %s", f.get("w"), f.get("h"), str(x.get("src"))[:90])
                    return False
                x.update({k: v for k, v in f.items() if k not in ("w", "h")})
                if f["ar"] < 0.9:
                    x["fit"] = "contain"
        out.append(x)
        return True

    vids = p.get("video") or []
    vids = [vids] if isinstance(vids, str) else vids
    for vid in [v for v in vids if v in ids][:2]:
        delovi = [0.15, 0.55] if len(vids) == 1 else [0.25]
        for j, gde in enumerate(delovi):
            f = izlaz / f"{i}-{vid}-{j}.mp4"
            if isecak(vid, f, gde):
                dodaj({"t": "video", "src": f"/dnevnik/{izlaz.name}/{f.name}", "potpis": "Snimak: " + ids[vid]["potpis"]})
    foto = glavna.get("slika") or glavna.get("i", "")
    ilustr = "unsplash" in foto or (glavna.get("foto", "").startswith("Ilustracija"))
    if foto and not ilustr:
        dodaj({"t": "slika", "src": foto, "potpis": glavna.get("foto") or "Foto: Prestonica"})
    for o in (p.get("osobe") or [])[:3]:
        if not isinstance(o, dict) or not o.get("ime"):
            continue
        f = portret(o.get("wiki", ""))
        if f:
            dodaj({"t": "slika", "src": f["url"], "potpis": f["potpis"], "fit": "contain" if f["uspravna"] else "",
                   "ime": o["ime"], "uloga": o.get("uloga", ""), "rec": (o.get("rec") or o["ime"].split()[-1])[:5].lower()})
    br = p.get("broj")
    if isinstance(br, dict) and br.get("vrednost"):
        out.insert(min(1, len(out)), {"t": "broj", "vrednost": str(br["vrednost"])[:16], "opis": str(br.get("opis", ""))[:70],
                                      "potpis": "Izvor: " + (p.get("izvor") or "vest")})
    ct = p.get("citat")
    if isinstance(ct, dict) and ct.get("tekst") and ct.get("ko"):
        lik = next((x["src"] for x in out if x.get("ime") and x["ime"].split()[-1][:4].lower() in ct["ko"].lower()), "")
        dodaj({"t": "citat", "ko": ct["ko"], "uloga": ct.get("uloga", ""), "tekst": str(ct["tekst"]).strip(" „“”\"")[:200],
               "lik": lik, "potpis": "Izjava prema: " + (p.get("izvor") or "vesti")})
    mp = mapa(p.get("mapa", ""))
    if mp:
        dodaj({"t": "mapa", **mp, "potpis": "Mapa: Prestonica, Natural Earth"})
    for upit in (p.get("mesta") or [])[:2]:
        for v in commons(upit, "bitmap", 2):
            dodaj({"t": "slika", "src": v["url"], "potpis": v["potpis"], "fit": "contain" if v.get("uspravna") else ""})
    # zvanični snimci o istoj temi: i njih Claude prvo pogleda, da kadar zaista prikazuje ono o čemu priča govori
    zv = [dict(v, kanal=v["potpis"]) for v in yt_zvanicni(p.get("trazi", ""), 4)]
    for v in oceni_snimke(p.get("govor") or p.get("tekst", ""), zv)[:2]:
        for u in v["kadrovi"][:3]:
            dodaj({"t": "slika", "src": u, "potpis": f"Snimak: {v['potpis']}" + (f", {v['datum'][8:10]}.{v['datum'][5:7]}.{v['datum'][:4]}." if v["datum"] else "")})
    if len(out) < 8:
        # ostali kanali (ne TV kuće): samo kadrovi koje YouTube sam pravi, i samo snimci koje je Claude pregledao i odobrio
        for v in oceni_snimke(p.get("govor") or p.get("tekst", ""), yt_svi(p.get("trazi", "")))[:2]:
            for u in [u for u in v["kadrovi"] if "maxresdefault" not in u][:2]:
                dodaj({"t": "slika", "src": u, "potpis": f"Snimak: YouTube / {v['kanal']}"})
    for k, upit in enumerate((p.get("arhiva") or [])[:2]):
        if len(out) >= 8:
            break
        for v in commons(upit, "video", 1):
            f = izlaz / f"{i}-c{k}.mp4"
            if commons_snimak(v["url"], f):
                dodaj({"t": "video", "src": f"/dnevnik/{izlaz.name}/{f.name}", "potpis": "Arhiva: " + v["potpis"]})
        for v in commons(upit, "bitmap", 2):
            dodaj({"t": "slika", "src": v["url"], "potpis": "Arhiva: " + v["potpis"], "fit": "contain" if v.get("uspravna") else ""})
    if foto and ilustr and len(out) < 3:
        dodaj({"t": "slika", "src": foto, "potpis": glavna.get("foto") or "Ilustracija"})
    return out


# ---------------------------------------------------------------- titlovi glasa
VEZNICI = {"i", "a", "ali", "da", "koji", "koja", "koje", "što", "kako", "jer", "dok", "kada", "kad", "ali", "ili", "nego", "ako", "pa", "te", "zbog", "posle", "pre"}
_EKRAN = {v: k for k, v in IZGOVOR.items() if k.isupper()}
_EKRAN_RE = re.compile("|".join(r"(?<![\w-])" + re.escape(k) + r"(?!\w)" for k in sorted(_EKRAN, key=len, reverse=True)))


def za_ekran(t: str) -> str:
    """Obrnuto od za_govor: u titlu piše SNS, a ne Es-en-es."""
    return _EKRAN_RE.sub(lambda m: _EKRAN[m.group(0)], t)


def vreme_reci(tekst: str, reci: list) -> list[list[float]]:
    """Vreme [početak, kraj] za svaku reč teksta titla (tekst.split()), da program može da oboji reč koja se
    upravo izgovara. reci = [(reč, početak, kraj), ...] kako su stvarno izgovorene. Kad se broj reči slaže,
    vreme je tačno; kad je titl preveden ili prepravljen, reči se raspoređuju po dužini preko stvarnog
    govora (pauze ostaju pauze)."""
    tok = tekst.split()
    reci = [(str(w[0]), float(w[1]), float(w[2])) for w in reci if str(w[0]).strip()]
    if not tok or not reci:
        return []
    if len(tok) == len(reci):
        return [[round(s, 2), round(max(e, s), 2)] for _, s, e in reci]
    # raspon slova -> vreme iz stvarnog govora; ono što padne u pauzu kreće sa sledećom izgovorenom reči
    delovi, poz = [], 0
    for w, s, e in reci:
        delovi.append((poz, poz + len(w), s, max(e, s)))
        poz += len(w) + 1
    def t_od(f: float) -> float:
        x = f * delovi[-1][1]
        for x0, x1, t0, t1 in delovi:
            if x < x0:
                return t0
            if x <= x1:
                return t0 if x1 == x0 else t0 + (t1 - t0) * (x - x0) / (x1 - x0)
        return delovi[-1][3]
    # svaka reč kreće tačno kad počinje neka stvarno izgovorena reč (najbliža po proceni, redom),
    # da žuta reč skače u ritmu glasa, a ne usred reči ili tokom pauze
    ukupno, out, poz, j = len(" ".join(tok)), [], 0, -1
    for w in tok:
        t = t_od(poz / ukupno)
        if len(tok) <= len(reci):
            j = min(range(j + 1, len(reci) - (len(tok) - len(out) - 1)), key=lambda k: abs(reci[k][1] - t))
            t = reci[j][1]
        elif out:   # prevod duži od govora: po proceni, samo redom
            t = max(t, out[-1][0])
        out.append([round(t, 2), 0.0])
        poz += len(w) + 1
    for a, b in zip(out, out[1:]):
        a[1] = b[0]
    out[-1][1] = round(max(reci[-1][2], out[-1][0]), 2)
    return out


def natpisi(znakovi: list[str], pocetak: list[float], kraj: list[float], maks: int = 86) -> list[dict]:
    """Od vremena svakog slova (ElevenLabs with-timestamps) pravi titlove: do dva reda, cela misao,
    sečeno na kraju rečenice, pa na zarezu, pa ispred veznika; nikad jedna-dve reči same."""
    reci, rec, od = [], "", None
    for z, a, b in zip(znakovi, pocetak, kraj):
        if z.isspace():
            if rec:
                reci.append([rec, od, b_pre])
            rec, od = "", None
        else:
            if od is None:
                od = a
            rec += z
            b_pre = b
    if rec:
        reci.append([rec, od, b_pre])
    cues, cur = [], []
    def zatvori():
        if cur:
            cues.append({"od": round(cur[0][1], 2), "do": round(cur[-1][2], 2), "t": za_ekran(" ".join(w[0] for w in cur)), "_r": list(cur)})
    for k, w in enumerate(reci):
        cur.append(w)
        duz = len(" ".join(x[0] for x in cur))
        ostalo = len(" ".join(x[0] for x in reci[k + 1:k + 4]))
        kraj_rec = w[0][-1] in ".!?"
        zarez = w[0][-1] in ",;:"
        sledeca = reci[k + 1][0].lower() if k + 1 < len(reci) else ""
        if kraj_rec and (duz > 24 or not ostalo):
            zatvori(); cur = []
        elif zarez and duz > 44:
            zatvori(); cur = []
        elif duz > maks - 14 and sledeca in VEZNICI:
            zatvori(); cur = []
        elif duz > maks:
            zatvori(); cur = []
    zatvori()
    # spoji prekratke (jedna-dve reči) sa susednim, ako stanu
    sp = []
    for c in cues:
        if sp and (len(c["t"].split()) <= 2 or len(sp[-1]["t"].split()) <= 2) and len(sp[-1]["t"]) + len(c["t"]) < maks + 10:
            sp[-1] = {"od": sp[-1]["od"], "do": c["do"], "t": sp[-1]["t"] + " " + c["t"], "_r": sp[-1]["_r"] + c["_r"]}
        else:
            sp.append(c)
    for a, b in zip(sp, sp[1:]):
        a["do"] = min(b["od"], a["do"] + 0.35)
    if sp:
        sp[-1]["do"] += 0.4
    for c in sp:
        c["w"] = vreme_reci(c["t"], c.pop("_r"))   # reč po reč, za žutu reč koja se upravo čita
    return sp


def trajanje(dn: dict, podaci: Path) -> float:
    """Koliko emisija traje u sekundama (glas + pauze između delova), da režija zna kad je kraj."""
    t = 0.0
    for d in [dn.get("najava") or {}] + (dn.get("price") or []) + [dn.get("odjava") or {}]:
        g = d.get("g")
        t += max(8.0, trajanje_mp3(podaci / g.lstrip("/")) if g else 8.0) + 2.5
    return t + 6
