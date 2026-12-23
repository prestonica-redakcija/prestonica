"""Zvanični prenosi Narodne skupštine koji NISU na YouTube-u.

21.12.2026: sednice odbora, javna slušanja, aktivnosti predsednika, konferencije i ostalo Skupština
prenosi samo preko svog sajta (parlament.gov.rs/преноси) i aplikacije. Sajt ugrađuje stranice
videonet.co.rs/nsrs*.htm, a one Jet-Stream plejer (rrr.sz.xlcdn.com, nalog frametv) sa Wowza
prenosima nsOdbor1..9, nsSlus, nsPreds, nsKonf, nsOstalo... Na @ParlamentSrbija ide samo deo
(plenarne sednice), pa je rutina javljala „nema sednice“ dok su odbori bili uživo i dok su ih
drugi kanali prenosili. Ovde se svi ti zvanični prenosi proveravaju direktno.

Prenos je uživo kad adresa nalog/fajl daje HLS sa /live/ putanjom (kad nije, Jet-Stream vrati 404
ili VOD „VDO-X-404.mp4“). Naslov sednice: videonet.co.rs/nsrsSvi.htm (isti tekst koji sajt
prikazuje ispod plejera); ako ta stranica nije dostupna, opšti naziv po vrsti prenosa.
"""
from __future__ import annotations

import html
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import requests

import tisina as IT

log = logging.getLogger("tv")

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) PrestonicaTV/1.0"}
RESOLVER = ("https://rrr.sz.xlcdn.com/?account=frametv&file={f}&type=live&service=wowza"
            "&protocol=https&output=playlist.m3u8")
VIDEONET = "https://www.videonet.co.rs/"
IZVOR = "zvanični prenos Narodne skupštine"

# (Wowza fajl, klasa naslova na nsrsSvi.htm, opšti naziv, prednost: manji broj = važnije)
FAJLOVI = (
    [("nsZasedanje", "styleZ", "Sednica Narodne skupštine", 0)]
    + [(f"nsOdbor{i}", f"styleO{i}", "Sednica odbora Narodne skupštine", 1) for i in range(1, 10)]
    + [("nsSlus", "styleJS1", "Javno slušanje u Narodnoj skupštini", 1),
       ("nsSlus2", "styleJS2", "Javno slušanje u Narodnoj skupštini", 1),
       ("nsPreds", "styleP1", "Aktivnost predsednika Narodne skupštine", 2),
       ("nsPreds2", "styleP2", "Aktivnost predsednika Narodne skupštine", 2),
       ("nsKonf", "styleK1", "Konferencija za novinare u Narodnoj skupštini", 2),
       ("nsOstalo", "styleOS1", "Narodna skupština", 3)]
    + [(f"nsOstalo{i}", f"styleOS{i}", "Narodna skupština", 3) for i in range(2, 7)]
)

PERIOD = 60            # sekundi između dve pune provere
_kes: dict = {"t": 0.0, "uzivo": []}
_naslovi: dict = {"t": 0.0, "d": {}}
_trenutni: dict = {}   # fajl koji je sada na programu: ostaje dok traje, da se program ne prebacuje
_ids: dict[str, str] = {}   # fajl -> id prenosa od trenutka kad je krenuo (isti id dok traje, i preko ponoći)


def _jedan(f: str) -> str | None:
    """Adresa HLS spiska ako je fajl uživo, inače None."""
    try:
        r = requests.get(RESOLVER.format(f=f), headers=UA, timeout=12, allow_redirects=True)
        if r.status_code != 200 or "#EXTM3U" not in r.text or "/live/" not in r.url:
            return None
        # mora da ima bar jedan deo (prazan spisak = prenos najavljen, signal još ne ide)
        m = re.search(r"^(?!#)(\S+chunklist\S*)$", r.text, re.M)
        if m:
            c = requests.get(requests.compat.urljoin(r.url, m.group(1)), headers=UA, timeout=12)
            if c.status_code != 200 or "#EXTINF" not in c.text:
                return None
        return r.url
    except Exception as e:
        log.info("Skupština %s: %s", f, e)
        return None


def naslovi() -> dict[str, str]:
    """Klasa -> naslov sa videonet.co.rs/nsrsSvi.htm (osvežava se na 5 min)."""
    if time.time() - _naslovi["t"] < 300:
        return _naslovi["d"]
    d = {}
    try:
        r = requests.get(VIDEONET + "nsrsSvi.htm", headers=UA, timeout=10)
        r.encoding = "utf-8"
        for k, t in re.findall(r'class="(style[A-Z]+\d*)"[^>]*>(.*?)</div>', r.text, re.S):
            t = html.unescape(re.sub(r"<[^>]+>", " ", t)).strip()
            if t:
                d[k] = re.sub(r"\s+", " ", t)
        # plenarna: naslov se puni iz posebne stranice
        z = requests.get(VIDEONET + "nsrsZasedanje1.htm", headers=UA, timeout=10)
        z.encoding = "utf-8"
        m = re.search(r'class="styleZ"[^>]*>(.*?)</div>', z.text, re.S)
        if m and m.group(1).strip():
            d["styleZ"] = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))).strip()
        yt = re.search(r"youtube\.com/embed/([A-Za-z0-9_-]{11})", z.text)
        if yt:
            d["_plenarna_yt"] = yt.group(1)
    except Exception as e:
        log.info("Skupština naslovi (videonet): %s", e)
        d = _naslovi["d"]          # zadrži poslednje poznate
    _naslovi.update(t=time.time(), d=d)
    return d


def plenarna_youtube() -> str | None:
    """YouTube video koji sajt Skupštine trenutno ugrađuje za plenarnu sednicu (može biti i van @ParlamentSrbija)."""
    return naslovi().get("_plenarna_yt")


def uzivo(odmah: bool = False) -> list[dict]:
    """Svi zvanični prenosi Skupštine koji su sada uživo, po prednosti (trenutni na programu prvi u svojoj grupi)."""
    if not odmah and time.time() - _kes["t"] < PERIOD:
        return _kes["uzivo"]
    with ThreadPoolExecutor(8) as ex:
        adrese = list(ex.map(lambda x: _jedan(x[0]), FAJLOVI))
    nas = naslovi()
    sada = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    out = []
    for (f, klasa, opste, prednost), url in zip(FAJLOVI, adrese):
        if url and prednost > 1 and IT.aktivna():
            url = None               # izborna tišina: bez konferencija poslanika i aktivnosti funkcionera, samo sednice
        if not url:
            _ids.pop(f, None)
            continue
        naslov = nas.get(klasa) or opste
        out.append({"id": _ids.setdefault(f, f"skupstina-{f}-{sada}"), "url": url, "naslov": naslov, "opis": naslov,
                    "status": "live", "pocetak": None, "izvor": IZVOR, "kratko": "Narodna skupština",
                    "fajl": f, "prednost": prednost,
                    # odbor sa naslovom je prava sednica; bez naslova je verovatno proba ili kartica
                    "potvrdjen": klasa in nas})
    out.sort(key=lambda n: (n["prednost"], not n["potvrdjen"], n["fajl"] != _trenutni.get("fajl")))
    if [n["fajl"] for n in out] != [n["fajl"] for n in _kes["uzivo"]]:
        log.info("Skupština (sajt): uživo %s", ", ".join(f"{n['fajl']} „{n['naslov'][:60]}“" for n in out) or "ništa")
    _kes.update(t=time.time(), uzivo=out)
    return out


_nit: dict = {}


def _pozadina():
    while True:
        try:
            uzivo(odmah=True)
        except Exception as e:
            log.warning("Skupština (sajt): %s", e)
        time.sleep(PERIOD)


def izaberi(odmah: bool = False) -> dict | None:
    """Jedan prenos za program: trenutni dok traje, inače najvažniji. Provera ide u pozadinskoj niti
    (desetak zahteva, ponekad i 15 s), da ne zadržava glavnu petlju režije; odmah=True čeka novu proveru."""
    if not _nit:
        uzivo(odmah=True)          # prva provera odmah, posle u pozadini
        _nit["t"] = threading.Thread(target=_pozadina, daemon=True, name="skupstina")
        _nit["t"].start()
    sve = uzivo(True) if odmah else _kes["uzivo"]
    if not sve:
        _trenutni.clear()
        return None
    for n in sve:
        if n["fajl"] == _trenutni.get("fajl") and n["prednost"] <= sve[0]["prednost"]:
            return dict(n)
    _trenutni.clear()
    _trenutni.update(sve[0])
    return dict(sve[0])
