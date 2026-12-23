"""Prenos događaja i na X (@Prestonicars), pored YouTube-a.

Emiter šalje isti kodirani signal i na udp://127.0.0.1:5001; dok je na programu prenos koji ide na X
(Skupština, odbori, Skupština grada), ffmpeg ga ovde prosleđuje bez ponovnog kodiranja slike na
X izvor "Prestonica TV server" (X Media Studio). X sam ne pušta prenos: kad signal stigne, u Live Studio
(x.com/i/live-studio) treba jednom pritisnuti "Go Live". Kad prenos stane, posle POSLE sekundi i ovde staje.

Tajna: X_STREAM_KEY (ključ izvora; ne loguje se). Bez nje ćuti. X_PRENOSI = regex za izvore (podrazumevano
Skupština i Grad Beograd), X_PRENOSI=0 isključuje.

X_UVEK=da (podrazumevano, Daniel 23.12.2026): ceo program ide na X 24/7, pa jedan "Go Live" u Live Studiju
važi trajno i svaki odbor je na X-u bez ičijeg klika. X_UVEK=ne vraća slanje samo za vreme događaja.
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
import time
from pathlib import Path

log = logging.getLogger("rezija")

PODACI = Path(os.environ.get("PODACI", "/data"))
KLJUC = (os.environ.get("X_STREAM_KEY") or "").strip()
ADRESA = os.environ.get("X_RTMP_URL", "rtmps://a.live.x.com/x").rstrip("/")
UDP = os.environ.get("X_UDP", "udp://127.0.0.1:5001")
FILTER = os.environ.get("X_PRENOSI", r"skup[sš]tin|grad beograd|^rucno-|^skupstina-")
POSLE = int(os.environ.get("X_POSLE", "600"))
UVEK = (os.environ.get("X_UVEK") or "da").lower() in ("da", "1", "true")
NTFY = os.environ.get("NTFY_TEMA", "prestonica-uzivo-c213e4ef")   # obaveštenje na telefon (aplikacija ntfy); "0" isključuje   # kratka pauza u sednici ne prekida X prenos


def obavesti(naslov: str, tekst: str, link: str = "https://x.com/i/live-studio"):
    """Kratko obaveštenje na Danielov telefon (ntfy.sh), npr. da pritisne Go Live. Greška se samo loguje."""
    if not NTFY or NTFY == "0":
        return
    try:
        import requests
        requests.post("https://ntfy.sh/", timeout=10, json={"topic": NTFY, "title": naslov, "message": tekst,
                                                            "click": link, "priority": 4, "tags": ["red_circle"]})
    except Exception as e:
        log.info("ntfy: %s", e)


def ide_na_x(izvor: dict | None) -> bool:
    if not izvor or not KLJUC or FILTER == "0":
        return False
    tekst = " ".join(str(izvor.get(k) or "") for k in ("id", "kratko", "izvor", "naslov"))
    return bool(re.search(FILTER, tekst, re.I) or re.search(FILTER, str(izvor.get("id", "")), re.I))


class XPrenos:
    def __init__(self):
        self.p: subprocess.Popen | None = None
        self.poslednji = 0.0
        self.za = None

    def radi(self) -> bool:
        return bool(self.p and self.p.poll() is None)

    def _pokreni(self, izvor: dict):
        self.p = subprocess.Popen(
            ["ffmpeg", "-nostdin", "-loglevel", "error", "-fflags", "+genpts",
             "-i", f"{UDP}?fifo_size=5000000&buffer_size=8388608&overrun_nonfatal=1&timeout=30000000",
             "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy",
             "-af", "aresample=async=1000:first_pts=0", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
             "-f", "flv", f"{ADRESA}/{KLJUC}"],
            stdout=subprocess.DEVNULL, stderr=open(PODACI / "x-prenos.log", "ab"))
        self.za = izvor.get("id")
        if UVEK:
            log.info("X: šaljem ceo program na X (stalni prenos)")
            return
        log.info("X: šaljem prenos %s na X (u Live Studio pritisnuti Go Live)", self.za)
        obavesti("Uživo na X: pritisni Go Live", f"{izvor.get('naslov') or izvor.get('kratko') or 'Prenos'}: "
                 "signal je na izvoru „Prestonica TV server”. Otvori Live Studio, New Livestream, Go Live.")

    def zaustavi(self):
        if self.radi():
            self.p.terminate()
            try:
                self.p.wait(10)
            except Exception:
                self.p.kill()
            log.info("X: prenos %s zaustavljen", self.za)
        self.p, self.za = None, None

    def korak(self, uzivo: dict | None):
        """Poziva režija u svakom krugu sa trenutnim izvorom uživo (ili None)."""
        sad = time.time()
        if UVEK and KLJUC and FILTER != "0":
            if not self.radi():
                if self.p is not None:
                    log.info("X: ffmpeg stao (kod %s), ponovo", self.p.returncode)
                self._pokreni(uzivo or {"id": "program"})
            return
        if ide_na_x(uzivo):
            self.poslednji = sad
            if not self.radi():
                if self.p is not None:
                    log.info("X: ffmpeg stao (kod %s), ponovo", self.p.returncode)
                self._pokreni(uzivo)
        elif self.radi() and sad - self.poslednji > POSLE:
            self.zaustavi()
