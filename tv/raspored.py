"""Raspored grafike preko snimka: natpisi ne smeju da pokriju glave ljudi (Daniel, 21.12.2026).

Dok je sala na programu (prenos ili snimak sednice), svakih PERIOD sekundi se iz poslednjih ~40 s snimka
(program kasni za salom, a kadar se menja) uzme nekoliko kadrova i u njima nađu lica (YuNet, isti model kao
tv/fokus.py). Za svaki deo grafike postoji nekoliko dozvoljenih mesta; bira se raspored koji najmanje
pokriva glave (glava = lice prošireno na kosu i bradu, uz manju težinu ramena), a pri jednakom ishodu
podrazumevani. Novi raspored važi tek kad se isti ishod ponovi dva puta zaredom, i ne češće od jednom u
MIN_RAZMAK sekundi, da grafika ne skače. Pozadina sme da bude pokrivena, ljudi ne.

Rezultat: {"tl": "gore"|"centar", "tr": "gore"|"dole", "cap": "dole"|"gore", "l3": "levo"|"desno"}; tv.js ga
pretvara u klase r-tl-centar, r-tr-dole, r-cap-gore, r-l3-desno na korenu programa.
"""
from __future__ import annotations

import itertools
import logging
import subprocess
import time
from pathlib import Path

log = logging.getLogger("tv")

W, H = 1920, 1080
PERIOD = 12
MIN_RAZMAK = 20
PODRAZUMEVANO = {"tl": "gore", "tr": "gore", "cap": "dole", "l3": "levo"}

# Pravougaonici (x0, y0, x1, y1) na platnu 1920x1080, iz tv.css (sa malim rubom). Prvo mesto = podrazumevano.
MESTA = {
    "tl": {"gore": (80, 40, 660, 230), "centar": (640, 40, 1170, 230)},       # znak + „u toku“
    "tr": {"gore": (1180, 55, 1840, 185), "dole": (1180, 690, 1840, 815)},   # UŽIVO, vreme, sat, izvor
    "cap": {"dole": (200, 820, 1720, 985), "gore": (200, 240, 1720, 405)},   # titl
    "l3": {"levo": (80, 740, 1100, 960), "desno": (820, 740, 1840, 960)},    # ime govornika
}
KAZNA_MESTA = 0.04          # mala prednost podrazumevanom mestu (deo površine jedne glave)


def _preklop(a, b) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0.0


def glave(lica: list[tuple[float, float, float, float]], sw: int, sh: int) -> list[tuple[tuple, float]]:
    """Lice (x, y, w, h) u pikselima snimka -> [(pravougaonik na platnu, težina)]: glava 1.0, ramena 0.3."""
    kx, ky = W / max(1, sw), H / max(1, sh)
    out = []
    for x, y, w, h in lica:
        x, y, w, h = x * kx, y * ky, w * kx, h * ky
        out.append(((x - 0.3 * w, y - 0.5 * h, x + 1.3 * w, y + 1.25 * h), 1.0))
        out.append(((x - 0.6 * w, y + 1.25 * h, x + 1.6 * w, y + 2.4 * h), 0.3))
    return out


def izaberi(glv: list[tuple[tuple, float]]) -> tuple[dict, float]:
    """Raspored sa najmanjim pokrivanjem glava; delovi grafike se međusobno ne smeju preklopiti više nego
    u podrazumevanom rasporedu."""
    kljucevi = list(MESTA)
    osnova = {}
    for a, b in itertools.combinations(kljucevi, 2):
        osnova[(a, b)] = _preklop(MESTA[a][PODRAZUMEVANO[a]], MESTA[b][PODRAZUMEVANO[b]])
    jedinica = max([(r[2] - r[0]) * (r[3] - r[1]) for r, t in glv if t == 1.0] or [1.0])
    najbolji, cena_naj = dict(PODRAZUMEVANO), None
    for izbor in itertools.product(*[list(MESTA[k]) for k in kljucevi]):
        r = dict(zip(kljucevi, izbor))
        sudar = sum(max(0.0, _preklop(MESTA[a][r[a]], MESTA[b][r[b]]) - osnova[(a, b)])
                    for a, b in itertools.combinations(kljucevi, 2))
        if sudar > 0:
            continue
        cena = sum(t * _preklop(MESTA[k][r[k]], g) for k in kljucevi for g, t in glv
                   if t == 1.0 or k != "cap") / jedinica   # titl preko grudi je uobičajen, preko glave nikad
        cena += KAZNA_MESTA * sum(r[k] != PODRAZUMEVANO[k] for k in kljucevi)
        if cena_naj is None or cena < cena_naj - 1e-9:
            najbolji, cena_naj = r, cena
    return najbolji, cena_naj or 0.0


def kadrovi(folder: Path, koliko: int = 5, delova: int = 10) -> list:
    """Po jedan kadar iz svakog drugog od poslednjih `delova` HLS delova (≈ poslednjih 40 s)."""
    from PIL import Image
    import io
    delovi = sorted(folder.glob("d*.ts"))[-(delova + 1):-1]   # poslednji se možda još piše
    out = []
    for d in delovi[::max(1, len(delovi) // koliko)][:koliko]:
        try:
            r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(d), "-frames:v", "1",
                                "-vf", "scale=960:-2", "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
                               capture_output=True, timeout=20)
            if r.stdout:
                out.append(Image.open(io.BytesIO(r.stdout)))
        except Exception as e:
            log.info("Raspored kadar: %s", e)
    return out


_det = None


def lica(img) -> list[tuple[float, float, float, float]]:
    """YuNet kao u fokus.py, ali osetljiviji (0.55): bolje je pomeriti natpis bez potrebe nego pokriti
    lice iz profila ili napola van kadra."""
    global _det
    import cv2
    import numpy as np
    if _det is None:
        from fokus import MODEL
        _det = cv2.FaceDetectorYN.create(str(MODEL), "", (320, 320), 0.55, 0.3, 50)
    a = np.asarray(img.convert("RGB"))[:, :, ::-1].copy()
    _det.setInputSize((a.shape[1], a.shape[0]))
    _, f = _det.detect(a)
    if f is None:
        return []
    return [(float(x), float(y), float(w), float(h)) for x, y, w, h in (r[:4] for r in f) if w > 10 and h > 10]


class Raspored:
    def __init__(self):
        self.trenutni = dict(PODRAZUMEVANO)
        self.predlog = None
        self.t = 0.0
        self.promena_t = 0.0

    def korak(self, folder: Path | None) -> dict | None:
        """Vraća novi raspored kad treba promeniti, inače None. folder=None (sala nije na programu): podrazumevano."""
        if folder is None:
            if self.trenutni != PODRAZUMEVANO:
                self.trenutni, self.predlog = dict(PODRAZUMEVANO), None
                return dict(self.trenutni)
            return None
        if time.time() - self.t < PERIOD:
            return None
        self.t = time.time()
        try:
            glv = []
            for img in kadrovi(folder):
                glv += glave(lica(img), img.width, img.height)
        except Exception as e:
            log.info("Raspored: %s", e)
            return None
        novi, cena = izaberi(glv)
        if novi == self.trenutni:
            self.predlog = None
            return None
        if novi != self.predlog:          # isti ishod mora da se ponovi, da kratak kadar ne pomera grafiku
            self.predlog = novi
            return None
        if time.time() - self.promena_t < MIN_RAZMAK:
            return None
        self.trenutni, self.predlog, self.promena_t = novi, None, time.time()
        log.info("Raspored grafike: %s (pokrivenost glava %.2f)", novi, cena)
        return dict(novi)
