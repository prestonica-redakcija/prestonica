"""ČIŠĆENJE GOVORA (Daniel 29.12.2026: "Da bolje je uvedi"): RNNoise, besplatno, bez interneta i bez pip-a.

ocisti(video, od, do, tmp) -> putanja do očišćenog wav-a tačno te dužine, ili None (tada ide originalan zvuk).
Nikad ne obara render: ako biblioteka zakaže ili bi čišćenje pojelo govor (skandiranje, aplauz, muzika), vraća None.
Reči se ne menjaju, samo se stišava šum. Proba ručno: python3 zvuk.py ulaz.mp4 izlaz.wav [od] [do]
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys

import numpy as np

SR, FR = 48000, 480
UDEO_ORIGINALA = 0.25  # deo izvornog zvuka koji ostaje: bez njega je na jednom snimku tih govor postajao teže razumljiv
MAX_GUBITAK = 3.0  # dB: koliko govor najviše sme da oslabi pre nego što se vrati original
LIB = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "rnnoise", "librnnoise.so"),
       "/mnt/project-files/redakcija-alati/rnnoise/librnnoise.so"]


def _lib():
    p = next((x for x in LIB if os.path.exists(x)), None)
    if not p:
        raise RuntimeError("nema librnnoise.so")
    l = ctypes.CDLL(p)
    F = ctypes.POINTER(ctypes.c_float)
    l.rnnoise_create.argtypes, l.rnnoise_create.restype = [ctypes.c_void_p], ctypes.c_void_p
    l.rnnoise_destroy.argtypes = [ctypes.c_void_p]
    l.rnnoise_process_frame.argtypes, l.rnnoise_process_frame.restype = [ctypes.c_void_p, F, F], ctypes.c_float
    if l.rnnoise_get_frame_size() != FR:
        raise RuntimeError("neočekivana veličina okvira")
    return l, F


def rnnoise(x):
    """x: float mono 48 kHz (-1..1) -> očišćeno, iste dužine i poravnato sa ulazom."""
    l, F = _lib()
    n = len(x)
    y = (np.pad(x, (0, (-n) % FR + 2 * FR)) * 32767).astype(np.float32)
    s = l.rnnoise_create(None)
    try:
        for i in range(0, len(y), FR):
            p = y[i:i + FR].ctypes.data_as(F)
            l.rnnoise_process_frame(s, p, p)
    finally:
        l.rnnoise_destroy(s)
    y = y / 32767
    # kašnjenje biblioteke (do 2 okvira) iz korelacije, da usne i zvuk ostanu poravnati
    m = min(n, SR * 20)
    a = np.fft.rfft(x[:m], 2 * m); b = np.fft.rfft(y[:m], 2 * m)
    k = int(np.argmax(np.fft.irfft(b * np.conj(a))[:2 * FR]))
    return y[k:k + n]


def _db(x):
    f = x[:len(x) // 960 * 960].reshape(-1, 960)
    return (f ** 2).mean(1) + 1e-12


def mere(x, y):
    """(gubitak govora, stišavanje pauza) u dB; govor = najglasnijih 40 % okvira, pauze = najtiših 12 %."""
    a, b = _db(x), _db(y)
    g, p = a >= np.percentile(a, 60), a <= np.percentile(a, 12)
    d = lambda q: 10 * np.log10(a[q].mean() / b[q].mean())
    return round(float(d(g)), 1), round(float(d(p)), 1)


def ocisti(video, od, do, tmp, ime="zvuk"):
    try:
        pre = min(1.0, float(od))  # sekunda ranije, da filter nauči šum pre prve reči
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{od - pre:.3f}", "-t", f"{do - od + pre:.3f}", "-i", video,
                            "-map", "0:a:0", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True)
        x = np.frombuffer(r.stdout, np.float32).copy()
        if len(x) < SR or np.abs(x).max() < 1e-4:
            return None
        y = rnnoise(x)
        k = int(round(pre * SR)); x, y = x[k:], y[k:]
        gub, pau = mere(x, y)
        if not np.isfinite(y).all() or gub > MAX_GUBITAK:
            print(f"zvuk: original (čišćenje bi stišalo govor {gub} dB)", flush=True)
            return None
        y = UDEO_ORIGINALA * x + (1 - UDEO_ORIGINALA) * y
        gub, pau = mere(x, y)
        print(f"zvuk: očišćen, šum u pauzama -{pau} dB, govor -{gub} dB", flush=True)
        out = os.path.join(tmp, f"{ime}.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-ac", "2", out],
                       input=y.astype(np.float32).tobytes(), check=True)
        return out
    except Exception as e:  # nikad ne sme da obori rils
        print(f"zvuk: original (čišćenje nije uspelo: {e})", flush=True)
        return None


if __name__ == "__main__":
    ul, iz = sys.argv[1:3]
    od = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
    do = float(sys.argv[4]) if len(sys.argv) > 4 else float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", ul]))
    import shutil
    import tempfile
    t = tempfile.mkdtemp()
    w = ocisti(ul, od, do, t)
    if not w:
        raise SystemExit(3)
    shutil.copy(w, iz)
