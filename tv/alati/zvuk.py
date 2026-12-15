#!/usr/bin/env python3
"""Zvučni identitet Prestonica TV: pravi stingove i podlogu iz čiste sinteze (bez tuđih snimaka).

  python3 tv/alati/zvuk.py tv/program/zvuk

Izlaz (mp3, 44.1 kHz stereo):
  ident.mp3   2,0 s  potpis uz animaciju znaka (prsten, tačka, linija)
  ulaz.mp3    6,5 s  dramatičan ulaz u prenos: uspon, udarac u 3,2 s, rep
  prelaz.mp3  0,9 s  prelaz između vesti
  napeto.mp3 32,0 s  napeta podloga za odbrojavanje pred prenos (petlja)
  kraj.mp3    4,0 s  odjava posle prenosa
Vremena udaraca su usklađena sa animacijama u program/tv.css.
"""
import os, subprocess, sys
import numpy as np

SR = 44100
rng = np.random.default_rng(13)


def t_(d):
    return np.arange(int(d * SR)) / SR


def env_ad(n, a, d, curve=4.0):
    """Napad a s, pa eksponencijalno opadanje d s."""
    t = np.arange(n) / SR
    e = np.where(t < a, t / max(a, 1e-4), np.exp(-(t - a) / max(d, 1e-4) * curve / 4))
    return e


def fft_filter(x, lo=None, hi=None, order=2):
    """Statički filter u frekvencijskom domenu (mekane ivice kao Butterworth)."""
    n = len(x)
    X = np.fft.rfft(x, axis=0)
    f = np.fft.rfftfreq(n, 1 / SR)
    g = np.ones_like(f)
    if hi:
        g *= 1 / np.sqrt(1 + (f / hi) ** (2 * order))
    if lo:
        g *= 1 / np.sqrt(1 + (lo / np.maximum(f, 1e-3)) ** (2 * order))
    if X.ndim == 2:
        g = g[:, None]
    return np.fft.irfft(X * g, n=n, axis=0)


def sweep_noise(d, f0, f1, q=1.2, shape=1.0):
    """Šum kroz pojasni filter čija se sredina pomera od f0 do f1 (STFT, overlap-add)."""
    n = int(d * SR)
    N, H = 2048, 512
    x = rng.standard_normal(n + N)
    out = np.zeros(n + N)
    w = np.hanning(N)
    f = np.fft.rfftfreq(N, 1 / SR)
    for s in range(0, n, H):
        p = (s / n) ** shape
        fc = f0 * (f1 / f0) ** p
        bw = fc / q
        m = np.exp(-0.5 * ((f - fc) / bw) ** 2)
        seg = np.fft.irfft(np.fft.rfft(x[s:s + N] * w) * m, n=N)
        out[s:s + N] += seg * w
    out = out[:n]
    return out / (np.abs(out).max() + 1e-9)


def saw(freq, t, detune=0.0):
    ph = (freq * (1 + detune) * t) % 1.0
    return 2 * ph - 1


def reverb(x, rt=2.2, mix=0.3, bright=6000):
    """Konvolucija sa sintetičkim odzivom sale (stereo, dekorelisan)."""
    n = int(rt * SR)
    t = np.arange(n) / SR
    ir = rng.standard_normal((n, 2)) * np.exp(-6.9 * t / rt)[:, None]
    ir = fft_filter(ir, hi=bright, order=1)
    ir[: int(0.012 * SR)] *= np.linspace(0, 1, int(0.012 * SR))[:, None]
    ir /= np.sqrt((ir ** 2).sum(axis=0))
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    L = len(x) + n
    nfft = 1 << (L - 1).bit_length()
    wet = np.fft.irfft(np.fft.rfft(x, nfft, axis=0) * np.fft.rfft(ir, nfft, axis=0), nfft, axis=0)[:L]
    dry = np.zeros((L, 2))
    dry[: len(x)] = x
    return dry * (1 - mix) + wet * mix * 3.0


def place(buf, sig, at, gain=1.0, pan=0.0):
    i = int(at * SR)
    if sig.ndim == 1:
        l, r = np.sqrt((1 - pan) / 2), np.sqrt((1 + pan) / 2)
        sig = np.stack([sig * l, sig * r], 1) * np.sqrt(2)
    j = min(len(buf), i + len(sig))
    buf[i:j] += sig[: j - i] * gain


def boom(d=2.4, f0=62, f1=31):
    t = t_(d)
    f = f1 + (f0 - f1) * np.exp(-t * 5)
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) * np.exp(-t * 1.9)
    s += 0.35 * np.tanh(3 * np.sin(ph)) * np.exp(-t * 6)  # malo zasićenja za "telo"
    click = fft_filter(rng.standard_normal(len(t)), lo=1800, hi=9000) * np.exp(-t * 90)
    return s + 0.25 * click


def metal(d=2.2, base=180):
    """Metalni udarac: neharmonijski parcijali."""
    t = t_(d)
    s = np.zeros_like(t)
    for k, (r, a) in enumerate([(1, 1), (2.32, .6), (3.81, .45), (5.4, .3), (7.13, .2), (9.2, .12)]):
        s += a * np.sin(2 * np.pi * base * r * t + k) * np.exp(-t * (2.2 + k * 1.3))
    return s * 0.35


def bell(freq, d=2.4, amp=1.0):
    t = t_(d)
    s = np.zeros_like(t)
    for r, a, dc in [(1, 1, 2.0), (2.0, .45, 3.0), (2.76, .35, 4.0), (5.4, .18, 6.5), (8.93, .08, 9)]:
        s += a * np.sin(2 * np.pi * freq * r * t) * np.exp(-t * dc)
    s *= np.minimum(1, t / 0.002)
    return s * amp * 0.4


def brass(freqs, d=1.6, cut=1400):
    """Niski 'orkestarski' akord: detunovane testere, filter koji se zatvara."""
    t = t_(d)
    s = np.zeros_like(t)
    for f in freqs:
        for dt in (-0.006, 0.0, 0.007):
            s += saw(f, t, dt)
    s /= len(freqs) * 3
    # filter koji se zatvara: dva sloja (svetao početak, taman rep)
    a = fft_filter(s, hi=cut, order=2) * np.exp(-t * 3.5)
    b = fft_filter(s, hi=cut * 0.3, order=2) * np.exp(-t * 1.2)
    e = np.minimum(1, t / 0.012)
    return np.tanh(2.2 * (a + b) * e) * 0.6


def master(x, peak=0.89):
    x = x - x.mean(axis=0)
    x = np.tanh(x / (np.abs(x).max() + 1e-9) * 1.4) / np.tanh(1.4)
    return x * peak


def fade(x, a=0.005, r=0.05):
    n = len(x)
    e = np.ones(n)
    ia, ir = int(a * SR), int(r * SR)
    if ia:
        e[:ia] = np.linspace(0, 1, ia)
    if ir:
        e[-ir:] = np.linspace(1, 0, ir)
    return x * e[:, None]


def meko(freq, d=2.0, amp=1.0, napad=0.02):
    """Mekan, topao ton (kao vibrafon pod prstom): bez oštrih parcijala, polagan napad."""
    t = t_(d)
    s = (np.sin(2 * np.pi * freq * t) + 0.18 * np.sin(2 * np.pi * freq * 2 * t) * np.exp(-t * 3)) * np.exp(-t * 1.6)
    s *= np.minimum(1, t / napad)
    return s * amp * 0.5


def pad(freqs, d, napad=0.5, pust=1.0):
    t = t_(d)
    s = sum(np.sin(2 * np.pi * f * (1 + dt) * t) for f in freqs for dt in (-.0015, .0015)) / (2 * len(freqs))
    e = np.minimum(1, t / napad) * np.minimum(1, np.maximum(0, d - t) / pust)
    return s * e


def ident():
    """Potpis znaka: tih topao akord koji se otvori i dva meka tona (D dur). Bez udarca."""
    d = 2.2
    b = np.zeros((int(d * SR), 2))
    place(b, pad([146.83, 220.0, 293.66, 369.99], 2.1, 0.45, 1.2), 0.0, 0.32)
    place(b, meko(587.33, 1.8, napad=0.03), 0.55, 0.55, pan=-0.2)
    place(b, meko(880.0, 1.6, napad=0.03), 0.74, 0.5, pan=0.2)
    w = reverb(b, rt=2.0, mix=0.35, bright=4000)[: len(b)]
    return fade(master(w, 0.55), a=0.05, r=0.5)


def ulaz():
    d = 6.5
    b = np.zeros((int(d * SR), 2))
    hit = 3.2
    t = t_(hit)
    # 1) uspon: Šepardov ton (stalno se penje), tremolo gudača i šum koji se otvara
    sh = np.zeros_like(t)
    for k in range(6):
        oct_ = (k + t / hit * 1.0) % 6
        f = 55 * 2 ** oct_
        amp = np.exp(-0.5 * ((oct_ - 3) / 1.2) ** 2)
        sh += amp * np.sin(2 * np.pi * np.cumsum(f) / SR)
    sh *= (t / hit) ** 1.6
    place(b, sh, 0, 0.16)
    trem = sum(saw(f, t, dt) for f in (146.83, 220.0, 293.66, 349.23) for dt in (-.004, .005)) / 8
    trem = fft_filter(trem, lo=120, hi=2600) * (0.55 + 0.45 * np.sin(2 * np.pi * 11 * t)) * (t / hit) ** 1.3
    place(b, trem, 0, 0.42, pan=0.1)
    place(b, sweep_noise(hit, 180, 9000, q=1.1, shape=2.2) * (t / hit) ** 2.5, 0, 0.42, pan=-0.1)
    # 2) puls kao otkucaj srca koji ubrzava (napetost)
    beats, tb = [], 0.25
    gap = 0.62
    while tb < hit - 0.12:
        beats.append(tb)
        tb += gap
        gap = max(0.13, gap * 0.83)
    for i, x in enumerate(beats):
        g = 0.35 + 0.5 * i / len(beats)
        place(b, boom(0.35, 120, 55), x, g)
        place(b, fft_filter(rng.standard_normal(int(.04 * SR)), lo=3000) * np.exp(-np.arange(int(.04 * SR)) / SR * 80), x, 0.1 * g, pan=0.4)
    # usisavanje pred udarac (obrnuti činel)
    rv = fft_filter(rng.standard_normal(int(0.7 * SR)), lo=2500, hi=14000) * np.linspace(0, 1, int(0.7 * SR)) ** 3
    place(b, rv, hit - 0.7, 0.12)
    # 3) udarac u 3,2 s: sub bum + metal + mol akord D (D2, A2, D3, F3) + zvono motiv
    place(b, boom(3.0, 50, 30), hit, 0.55)
    place(b, pad([73.42, 110.0, 146.83, 220.0], 3.2, 0.06, 2.0), hit, 0.7)
    place(b, meko(587.33, 2.6, napad=0.02), hit + 0.02, 0.4, pan=-0.2)
    place(b, meko(880.0, 2.4, napad=0.02), hit + 0.22, 0.4, pan=0.2)
    w = reverb(b, rt=2.8, mix=0.3)[: len(b)]
    return fade(master(w, 0.9), r=0.8)


def prelaz():
    """Prelaz između vesti: jedan mek ton i dašak vazduha, jedva primetan."""
    d = 1.4
    n = int(d * SR)
    b = np.zeros((n, 2))
    vaz = fft_filter(rng.standard_normal(int(0.8 * SR)), lo=300, hi=2500) * np.sin(np.pi * np.linspace(0, 1, int(0.8 * SR))) ** 2
    place(b, vaz, 0.0, 0.06)
    place(b, meko(1174.66, 1.2, napad=0.04), 0.25, 0.35)
    w = reverb(b, rt=1.4, mix=0.35, bright=3500)[:n]
    return fade(master(w, 0.4), a=0.05, r=0.4)


def napeto():
    """Petlja 32 s, 120 bpm: niski dron D, sat koji kuca, puls, svetlucanje. Krajevi se spajaju bez šava."""
    bpm, bars = 120, 16
    d = bars * 4 * 60 / bpm
    n = int(d * SR)
    t = np.arange(n) / SR
    b = np.zeros((n, 2))
    lfo = 0.5 + 0.5 * np.sin(2 * np.pi * t / d * 4)  # periodično u petlji
    dron = sum(saw(f, t, dt) for f in (36.71, 55.0, 73.42) for dt in (-.003, .004)) / 6
    dron = fft_filter(dron, hi=180 + 0 * lfo.mean(), order=2) * (0.7 + 0.3 * lfo)
    b += np.stack([dron, np.roll(dron, 300)], 1) * 0.55
    beat = 60 / bpm
    for i in range(bars * 4):
        x = i * beat
        # sat: tik-tak
        f = 2400 if i % 2 == 0 else 1900
        k = np.sin(2 * np.pi * f * t_(0.03)) * np.exp(-t_(0.03) * 160)
        place(b, k, x, 0.10, pan=(-0.35 if i % 2 == 0 else 0.35))
        # puls na 1 i 3, ponekad dvostruki
        if i % 2 == 0:
            place(b, boom(0.5, 95, 45), x, 0.45)
            if i % 8 == 6:
                place(b, boom(0.4, 95, 45), x + beat * 0.5, 0.25)
    # svetlucanje: visoki tonovi (harmonici) svakih 4 takta
    for j, f in enumerate([1174.66, 1318.5, 1046.5, 1174.66]):
        x = j * 4 * 4 * beat + 2 * beat
        tt = t_(5.0)
        s = np.sin(2 * np.pi * f * tt) * np.sin(np.pi * np.minimum(1, tt / 5.0)) ** 2 * 0.12
        place(b, s, x, 1.0, pan=(-0.5 if j % 2 else 0.5))
    # rep reverba prelazi na početak (bez šava)
    w = reverb(b, rt=2.0, mix=0.22)
    tail = w[n:]
    w = w[:n].copy()
    w[: len(tail)] += tail
    return master(w, 0.7)


def kraj():
    d = 4.0
    b = np.zeros((int(d * SR), 2))
    tt = t_(3.8)
    pad = sum(np.sin(2 * np.pi * f * (1 + dt) * tt) for f in (146.83, 220.0, 293.66, 369.99) for dt in (-.002, .002)) / 8
    pad *= np.minimum(1, tt / 0.6) * np.exp(-np.maximum(0, tt - 1.2) * 1.2)
    place(b, pad, 0, 0.5)
    for x, f in [(0.1, 880.0), (0.38, 659.25), (0.66, 587.33)]:
        place(b, meko(f, 2.4, napad=0.03), x, 0.55, pan=(x - 0.38) * 1.2)
    w = reverb(b, rt=2.4, mix=0.33)[: len(b)]
    return fade(master(w, 0.75), r=1.0)


def sacuvaj(x, put):
    raw = put + ".f32"
    np.asarray(x, dtype=np.float32).tofile(raw)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", raw,
                    "-c:a", "libmp3lame", "-b:a", "160k", put], check=True)
    os.remove(raw)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "zvuk"
    os.makedirs(out, exist_ok=True)
    for ime, fn in [("ident", ident), ("ulaz", ulaz), ("prelaz", prelaz), ("napeto", napeto), ("kraj", kraj)]:
        sacuvaj(fn(), os.path.join(out, ime + ".mp3"))
        print(ime, "ok")
