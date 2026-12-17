"""Muzika planete (Daniel 17.12.2026: "muzika jača ... da odmah skreće pažnju ... neki bitić, solidan").
Sintetizovana partitura 160 BPM (D-mol: Dm Bb F C) usklađena sa slikom: udar na početku, bit u uvodu,
udar na svako otvaranje isečka, uspon u zaron, udar kad se otvori prva vest; u svakom prelazu whoosh, udar
na dolasku u mesto i na otvaranju vesti; u odjavi bram i akord. Vremena (TL) daje napravi.py (ista kao u mapa.js).

  python3 muzika_planeta.py vreme.json izlaz.wav
"""
import json, sys, wave
import numpy as np

SR = 48000
B = 0.375  # jedan otkucaj na 160 BPM


def napravi(cfg, izlaz):
    rng = np.random.default_rng(7)
    TL = cfg["TL"]; END = cfg["END"]; OUT = cfg["OUT"]; N = len(cfg["SEG"])
    L = int(SR * (END + 1)); mix = np.zeros(L)

    def lp(x, fc):
        fc = np.broadcast_to(np.asarray(fc, float), x.shape); a = 1 - np.exp(-2 * np.pi * fc / SR)
        y = np.empty_like(x); z = 0.0
        for i in range(len(x)):
            z += a[i] * (x[i] - z); y[i] = z
        return y
    def hp(x, fc): return x - lp(x, fc)
    def T(d): return np.arange(int(SR * d)) / SR
    def add(x, at, g=1.0):
        i = int(max(0, at) * SR); j = min(L, i + len(x))
        if i < L: mix[i:j] += g * x[:j - i]
    def kick(a=1.0):
        t = T(0.45); f = 48 + 170 * np.exp(-28 * t); ph = 2 * np.pi * np.cumsum(f) / SR
        x = np.sin(ph) * np.exp(-6.5 * t); c = rng.standard_normal(len(t)) * np.exp(-160 * t) * 0.35
        return a * np.tanh(1.6 * (x + c))
    def clap(a=0.55):
        t = T(0.35); n = rng.standard_normal(len(t)); env = np.zeros(len(t))
        for d in (0, 0.011, 0.022): env += np.exp(-60 * np.clip(t - d, 0, None)) * (t >= d)
        env += 0.6 * np.exp(-12 * t); x = hp(lp(n, 5200), 900) * env; return a * x / np.max(np.abs(x))
    def hat(a=0.12, d=0.05):
        t = T(d * 1.6); n = hp(rng.standard_normal(len(t)), 7000); return a * n * np.exp(-t / d * 3) / 3
    def saw(f, t): return 2 * ((f * t) % 1) - 1
    def sub(f, d, a=0.5):
        t = T(d); return a * np.sin(2 * np.pi * f * t) * np.minimum(1, t / 0.01) * np.exp(-1.2 * t)
    def braam(d=2.2, a=0.7, f=36.7):
        t = T(d); x = sum(saw(f * m * (1 + dt), t) for m, dt in [(1, 0), (1, 0.006), (2, -0.004), (2, 0.003), (3, 0.002)])
        x = lp(x, 200 + 2400 * np.exp(-2.2 * t)); x = np.tanh(2.2 * x) * np.exp(-1.6 * t) * np.minimum(1, t / 0.004)
        return a * x / np.max(np.abs(x))
    def boom(a=0.9):
        t = T(1.8); f = 30 + 60 * np.exp(-5 * t); return a * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-2.2 * t)
    def crash(a=0.25, d=1.6):
        t = T(d); n = hp(rng.standard_normal(len(t)), 3000); return a * n * np.exp(-2.8 * t)
    def riser(d, a=0.3):
        t = T(d); u = t / d; n = rng.standard_normal(len(t)); x = lp(n, 300 + 9000 * u ** 2)
        ton = 0.25 * saw(110 * 2 ** (2 * u), t) * u ** 2; return a * (x * u ** 2.2 + lp(ton, 3000))
    def whoosh(d=0.6, a=0.35):
        t = T(d); u = t / d; n = rng.standard_normal(len(t)); env = np.sin(np.pi * u) ** 2; return a * lp(n, 600 + 5000 * np.sin(np.pi * u)) * env
    def stab(freqs, d=0.6, a=0.22):
        t = T(d); x = sum(saw(f, t) + saw(f * 1.004, t) for f in freqs); x = lp(x, 800 + 5000 * np.exp(-9 * t)); return a * x / len(freqs) * np.exp(-4 * t) * np.minimum(1, t / 0.003)
    def ping(f=1760, a=0.15):
        t = T(1.0); return a * (np.sin(2 * np.pi * f * t) + 0.4 * np.sin(2 * np.pi * f * 2.01 * t)) * np.exp(-5 * t)

    CH = [(73.42, [293.7, 349.2, 440.0]), (58.27, [233.1, 293.7, 349.2]), (87.31, [349.2, 440.0, 523.3]), (65.41, [261.6, 329.6, 392.0])]
    REV, TF, TDV, TX1, TS1 = TL["REV"], TL["TF"], TL["TDV"], TL["TX1"], TL["TS1"]
    # ---- uvod: udar, bit do zarona
    add(braam(), 0, 0.9); add(boom(), 0, 1.0); add(crash(0.22, 2.2), 0); add(kick(1.0), 0)
    kraj_bita = TX1 - 0.4; bar = 0; t0 = 0.0
    while t0 < kraj_bita:
        root, ch = CH[bar % 4]
        for bt, kind in [(0, 'k'), (1.75, 'k'), (2.5, 'k'), (2, 'c')]:
            tt = t0 + bt * B
            if tt >= kraj_bita or (tt < 0.01 and bar == 0): continue
            add(kick(0.95) if kind == 'k' else clap(), tt)
        for k in range(16):
            tt = t0 + k * B / 4
            if tt >= kraj_bita: continue
            add(hat(0.13 if k % 4 == 2 else 0.06, 0.11 if k % 4 == 2 else 0.035), tt)
        add(sub(root, min(1.45, kraj_bita - t0 + 0.2), 0.42), t0)
        for k in range(8):
            if t0 + k * B / 2 < kraj_bita: add(stab([ch[[0, 1, 2, 1, 0, 2, 1, 2][k]] * 2], 0.18, 0.05), t0 + k * B / 2)
        bar += 1; t0 += 4 * B
    for i, a in enumerate(REV):
        add(stab(CH[i % 4][1] + [CH[i % 4][1][0] * 2], 0.7, 0.22), a); add(ping(1760 if i % 2 == 0 else 1568, 0.1), a); add(kick(0.7), a)
    add(riser(TDV - TF, 0.25), TF); add(whoosh(0.8, 0.3), TDV)
    tt = kraj_bita; step = B / 2
    while tt < TS1 - 0.02:  # dobošarski uspon u prvu vest
        add(clap(0.25 + 0.3 * min(1, (tt - kraj_bita) / 0.8)), tt); step = max(B / 8, step * 0.75); tt += step
    add(braam(2.0, 0.55, 36.7), TS1); add(boom(0.9), TS1); add(crash(0.2, 1.6), TS1); add(kick(1.0), TS1)
    # ---- prelazi po mapi
    for k in range(1, N):
        tb, tr, ta, ts = TL["TB"][k], TL["TR"][k], TL["TA"][k], TL["TS"][k]
        add(whoosh(0.6, 0.3), tb); add(whoosh(0.75, 0.26), tr)
        ch = CH[k % 4][1]
        add(kick(0.9), ta); add(stab(ch + [ch[0] * 2], 0.8, 0.25), ta); add(ping(1568 if k % 2 else 1760), ta)
        add(boom(0.6), ts); add(crash(0.12, 1.2), ts); add(kick(0.8), ts)
    # ---- odjava
    tbo = TL["TBO"]
    add(whoosh(0.7, 0.3), tbo); add(braam(2.4, 0.5, 36.7), tbo + 0.3); add(boom(0.8), tbo + 0.3); add(crash(0.15, 2.0), tbo + 0.3)
    add(stab(CH[0][1] + [CH[0][1][0] * 2], 1.6, 0.22), tbo + 1.75); add(ping(1760, 0.12), tbo + 1.75); add(kick(0.8), tbo + 1.75)
    m = mix[:int(SR * END)]
    fl = int(0.3 * SR); m[-fl:] *= np.linspace(1, 0, fl)
    m = np.tanh(1.3 * m / np.max(np.abs(m))) * 0.95
    s = (np.stack([m, m], 1) * 32767).astype(np.int16)
    w = wave.open(str(izlaz), 'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(s.tobytes()); w.close()


if __name__ == "__main__":
    napravi(json.loads(open(sys.argv[1]).read()), sys.argv[2])
