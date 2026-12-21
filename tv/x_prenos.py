"""Prenos događaja i na X (@Prestonicars), pored YouTube-a.

Emiter šalje isti kodirani signal i na udp://127.0.0.1:5001; dok je na programu prenos koji ide na X
(Skupština, odbori, Skupština grada), ffmpeg ga ovde prosleđuje bez ponovnog kodiranja slike na
X izvor "Prestonica TV server" (X Media Studio). X sam ne pušta prenos: kad signal stigne, u Live Studio
(x.com/i/live-studio) treba jednom pritisnuti "Go Live". Kad prenos stane, posle POSLE sekundi i ovde staje.

Tajna: X_STREAM_KEY (ključ izvora; ne loguje se). Bez nje ćuti. X_PRENOSI = regex za izvore (podrazumevano
Skupština i Grad Beograd), X_PRENOSI=0 isključuje.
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
POSLE = int(os.environ.get("X_POSLE", "600"))   # kratka pauza u sednici ne prekida X prenos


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
        log.info("X: šaljem prenos %s na X (u Live Studio pritisnuti Go Live)", self.za)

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
        if ide_na_x(uzivo):
            self.poslednji = sad
            if not self.radi():
                if self.p is not None:
                    log.info("X: ffmpeg stao (kod %s), ponovo", self.p.returncode)
                self._pokreni(uzivo)
        elif self.radi() and sad - self.poslednji > POSLE:
            self.zaustavi()
