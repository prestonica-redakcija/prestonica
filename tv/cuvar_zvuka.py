"""Čuvar zvuka: Chromium posle nekog vremena ume da pusti zvuk iz sale oktavu niže ("anonimni glas").

Svakih nekoliko minuta, dok je na programu sala (uživo ili snimak), uporedi se 20 s onoga što stvarno
ide na YouTube (pulse tv.monitor) sa zvukom iz lokalnog snimka istog prenosa:
  - poravnanje po glasnosti (koliko se poklapaju) -> isti govor ili ne,
  - pomeraj spektra na logaritamskoj skali -> odnos visine tona (1.0 = ispravno, 0.5 = oktava niže).
Ako dva merenja zaredom pokažu isti govor sa pogrešnom visinom, restartuje se samo pregledač
(emiter.sh ga sam ponovo pokreće za ~3 s). Najviše jednom u 20 min.
"""
from __future__ import annotations

import logging
import subprocess
import threading
import time
from pathlib import Path

import numpy as np

log = logging.getLogger("rezija")
SR = 16000
PERIOD = 300          # s između merenja
PAUZA = 1200          # s najmanje između dva restarta
TRAJANJE = 20         # s snimanja izlaza


def _pcm(args: list[str]) -> np.ndarray:
    b = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *args, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True, timeout=120).stdout
    return np.frombuffer(b, np.float32)


def _env(x: np.ndarray) -> np.ndarray:
    h = SR // 100
    n = len(x) // h
    return np.log(np.sqrt((x[:n * h].reshape(n, h) ** 2).mean(1) + 1e-9))


def _spek(x: np.ndarray) -> np.ndarray:
    n = len(x) // 1024 * 1024
    return np.abs(np.fft.rfft(x[:n].reshape(-1, 1024) * np.hanning(1024), axis=1)).mean(0)


def uporedi(izlaz: np.ndarray, ref: np.ndarray) -> tuple[float, float]:
    """(poklapanje 0..1, odnos visine tona izlaz/ref)."""
    ea, eb = _env(izlaz), _env(ref)
    if len(ea) < 500 or len(eb) <= len(ea) or ea.std() < 1e-3:
        return 0.0, 1.0
    ea = (ea - ea.mean()) / ea.std()
    w = len(ea)
    # klizna korelacija preko kumulativnih suma (brzo)
    c = np.correlate(eb, ea, "valid") / w
    cs, cs2 = np.cumsum(np.r_[0, eb]), np.cumsum(np.r_[0, eb ** 2])
    m = (cs[w:] - cs[:-w]) / w
    sd = np.sqrt(np.maximum((cs2[w:] - cs2[:-w]) / w - m ** 2, 1e-9))
    corr = c / sd
    o = int(np.argmax(corr))
    B = ref[o * SR // 100: o * SR // 100 + len(izlaz)]
    fr = np.fft.rfftfreq(1024, 1 / SR)
    lg = np.geomspace(100, 6000, 300)
    la = np.log(np.interp(lg, fr, _spek(izlaz)) + 1e-9)
    lb = np.log(np.interp(lg, fr, _spek(B)) + 1e-9)
    best = (-9.0, 1.0)
    for k in range(-80, 81):
        a = la[max(0, k):300 + min(0, k)]
        b = lb[max(0, -k):300 - max(0, k)]
        r = float(np.corrcoef(a, b)[0, 1])
        if r > best[0]:
            best = (r, (6000 / 100) ** (k / 299))
    return float(corr[o]), best[1]


class CuvarZvuka:
    def __init__(self):
        self.poslednje = time.time()          # prvo merenje tek posle PERIOD od starta
        self.restart_t = 0.0
        self.lose = 0
        self.nit: threading.Thread | None = None

    def korak(self, sala: Path | None):
        """sala: folder lokalnog snimka koji je SADA na programu (None = nije sala)."""
        if sala is None:
            self.lose = 0
            return
        if time.time() - self.poslednje < PERIOD or (self.nit and self.nit.is_alive()):
            return
        self.poslednje = time.time()
        self.nit = threading.Thread(target=self._meri, args=(sala,), daemon=True)
        self.nit.start()

    def _meri(self, sala: Path):
        try:
            izlaz = _pcm(["-f", "pulse", "-i", "tv.monitor", "-t", str(TRAJANJE)])
            segs = sorted(sala.glob("d*.ts"))[-25:]
            if len(segs) < 5 or len(izlaz) < SR * 10:
                return
            ref = _pcm(["-i", "concat:" + "|".join(map(str, segs))])
            pok, odnos = uporedi(izlaz, ref)
            lose = pok > 0.6 and not 0.85 < odnos < 1.18
            self.lose = self.lose + 1 if lose else 0
            log.info("Čuvar zvuka: poklapanje %.2f, visina tona %.2f%s", pok, odnos, " (LOŠE)" if lose else "")
            if self.lose >= 2 and time.time() - self.restart_t > PAUZA:
                self.restart_t, self.lose = time.time(), 0
                subprocess.run(["pkill", "-f", "--", "--kiosk"], timeout=10)
                log.info("Čuvar zvuka: zvuk izobličen, pregledač ponovo pokrenut")
        except Exception as e:
            log.info("Čuvar zvuka: %s", e)
