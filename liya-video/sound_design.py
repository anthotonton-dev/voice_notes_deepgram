"""Habillage sonore LIYA Intelligence — synthétisé en Python (48 kHz, stéréo, en Ré).

    python sound_design.py 2026-09        # → out/habillage.wav

Les tics, gouttes et le souffle de déplacement sont calés sur les mêmes
fonctions que l'image (liya.py). Grave et sobre : on laisse les médiums
libres pour la voix.
"""
import argparse
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, fftconvolve

import liya

SR = 48000
N = int(SR * liya.DURATION)
T = np.arange(N) / SR
rng = np.random.default_rng(2026)

# Ré
D1, D2, A2, D3, E3, A3 = 36.71, 73.42, 110.0, 146.83, 164.81, 220.0
FS3, CS4, E4 = 185.0, 277.18, 329.63
EB2, E2, BB2 = 77.78, 82.41, 116.54


# ------------------------------------------------------------------ outils
def db(x):
    return 10 ** (x / 20)


def env_seg(t0, a, s_end, r, curve=2.0):
    """Enveloppe : attaque a (s) depuis t0, tenue jusqu'à s_end, relâche r."""
    e = np.zeros(N)
    x = T - t0
    up = np.clip(x / max(a, 1e-4), 0, 1)
    e = up ** curve * (3 - 2 * up) if curve == 0 else (1 - (1 - up) ** 3)
    e = np.where(x < 0, 0, e)
    down = np.clip((T - s_end) / max(r, 1e-4), 0, 1)
    e = e * (1 - down) ** 2
    return e


def pan(mono, p):
    """p ∈ [-1, 1] (scalaire ou tableau), loi à puissance constante."""
    th = (np.asarray(p) + 1) * np.pi / 4
    return np.stack([mono * np.cos(th), mono * np.sin(th)], axis=-1)


def bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo, hi], "bandpass", fs=SR, output="sos"), x)


def lp(x, f, order=2):
    return sosfilt(butter(order, f, "lowpass", fs=SR, output="sos"), x)


def hp(x, f, order=2):
    return sosfilt(butter(order, f, "highpass", fs=SR, output="sos"), x)


def pink(n):
    w = rng.standard_normal(n)
    f = np.fft.rfftfreq(n, 1 / SR)
    f[0] = f[1]
    p = np.fft.irfft(np.fft.rfft(w) / np.sqrt(f), n)
    return p / np.std(p)


def tvlp(x, fc):
    """Passe-bas un pôle à fréquence de coupure variable (fc : tableau)."""
    a = np.exp(-2 * np.pi * np.clip(fc, 20, SR / 2.2) / SR)
    y = np.empty_like(x)
    s = 0.0
    for i in range(len(x)):   # assez rapide pour 30 s
        s = (1 - a[i]) * x[i] + a[i] * s
        y[i] = s
    return y


def tone(f, detune=0.0, h2=0.0, h3=0.0, phase=0.0):
    ph = 2 * np.pi * f * (1 + detune) * T + phase
    return np.sin(ph) + h2 * np.sin(2 * ph) + h3 * np.sin(3 * ph)


def place(buf, t0, sig):
    i = int(round(t0 * SR))
    if i >= N:
        return
    j = min(N, i + len(sig))
    buf[i:j] += sig[: j - i]


def reverb(st, seconds=2.6, damp=4500, wet=0.22):
    n = int(SR * seconds)
    tt = np.arange(n) / SR
    out = np.zeros_like(st)
    for ch in range(2):
        ir = rng.standard_normal(n) * np.exp(-6.9 * tt / seconds)
        ir = lp(ir, damp)
        ir[: int(0.012 * SR)] = 0
        ir /= np.sqrt(np.sum(ir ** 2))
        out[:, ch] = fftconvolve(st[:, ch], ir)[:N]
    return st + wet * out


# ------------------------------------------------------------------ couches
def build(D):
    mix = np.zeros((N, 2))
    send = np.zeros((N, 2))   # départ réverbération

    # 1) Nappe grave sous le total (1,5 → ~11 s), légère montée en 5–10 s
    rise = 1 + 0.6 * np.clip((T - 5) / 5, 0, 1) ** 2
    e = env_seg(1.5, 1.6, 10.2, 1.2) * rise * 0.38
    for f, g, dt in [(D2, 0.30, 0.0), (D2, 0.22, 0.0021), (A2, 0.16, -0.0016),
                     (D3, 0.07, 0.0011), (D1, 0.22, 0.0)]:
        sig = tone(f, dt, h2=0.12, phase=rng.random() * 6.28) * g * e
        sig *= 1 + 0.08 * np.sin(2 * np.pi * 0.13 * T + rng.random() * 6)
        p = rng.uniform(-0.4, 0.4)
        mix += pan(sig, p)
        send += pan(sig, p) * 0.4

    # 2) Impact léger à 1,5 s
    n = int(1.6 * SR)
    tt = np.arange(n) / SR
    f = 38 + 34 * np.exp(-tt * 9)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 3.2) * 0.55
    thump = lp(rng.standard_normal(n), 180, 4) * np.exp(-tt * 14) * 0.5
    imp = sub + thump
    imp[: int(0.004 * SR)] *= np.linspace(0, 1, int(0.004 * SR))
    st = np.zeros((N, 2))
    place(st[:, 0], 1.5, imp)
    place(st[:, 1], 1.5, imp)
    mix += st
    send += st * 0.5

    # 3) Tics de la colonne (5–10 s), placés à droite, jusqu'au bourdonnement
    tick = np.zeros(N)
    nt = int(0.012 * SR)
    tt = np.arange(nt) / SR
    for k, t0 in enumerate(liya.tick_times()):
        prog = (t0 - 5) / 5
        click = bp(rng.standard_normal(nt), 2800, 7000) * np.exp(-tt * 900)
        click += 0.5 * np.sin(2 * np.pi * 2349 * tt) * np.exp(-tt * 600)
        place(tick, t0, click * (0.22 + 0.10 * prog))
    mix += pan(tick, 0.72)
    send += pan(tick, 0.72) * 0.25
    # souffle qui monte vers le sommet
    riser = hp(pink(N), 3000) * np.clip((T - 7.5) / 2.5, 0, 1) ** 3 * (T < 10.05) * 0.05
    mix += pan(riser, 0.3)

    # 4) Sommet 10–13 s : souffle rose brillant, micro-clics, grappe en trémolo
    calm = np.clip((T - 13.0) / 1.4, 0, 1)                    # 13 → 14,4 s
    e_peak = np.clip((T - 10.0) / 0.06, 0, 1) * (1 - calm) ** 2
    hiss_l, hiss_r = hp(pink(N), 1800), hp(pink(N), 1800)
    bright = 0.6 * hp(rng.standard_normal(N), 7000)
    fc = 12000 * (1 - calm) ** 2.5 + 350                      # s'assombrit
    hiss = np.stack([tvlp(hiss_l + bright, fc), tvlp(hiss_r + bright[::-1], fc)], -1)
    mix += hiss * (e_peak * 0.26)[:, None]
    # nuée de micro-clics
    clicks = np.zeros((N, 2))
    nc = int(0.003 * SR)
    tt = np.arange(nc) / SR
    t0 = 10.0
    while t0 < 14.4:
        dens = 520 * (1 - min(max((t0 - 13.0) / 1.4, 0), 1)) ** 2 + 1
        t0 += rng.exponential(1 / dens)
        c = hp(rng.standard_normal(nc), 5000) * np.exp(-tt * 2500) * rng.uniform(0.05, 0.16)
        i = int(t0 * SR)
        if i + nc < N:
            clicks[i:i + nc] += pan(c, rng.uniform(-0.9, 0.9))
    mix += clicks * 2.2 * e_peak[:, None].clip(0, 1) ** 0.5
    # grappe dissonante grave, trémolo
    trem = 0.5 + 0.5 * np.sin(2 * np.pi * 7.3 * T) ** 2
    for f_, g, p in [(D2, 0.20, -0.3), (EB2, 0.17, 0.3), (E2, 0.12, -0.1),
                     (BB2, 0.08, 0.2), (D1 * 1.03, 0.10, 0.0)]:
        sig = tone(f_, h2=0.25, h3=0.08, phase=rng.random() * 6) * g
        sig *= 1.4 * trem * e_peak * (1 + 0.3 * np.sin(2 * np.pi * 5.1 * T + p * 9))
        mix += pan(sig, p)
        send += pan(sig, p) * 0.3

    # 5) 15,4 s : accord ouvert (quintes)
    e = env_seg(liya.MAJOR_T, 0.9, 19.6, 1.6) * 0.42
    for f_, g, p in [(D2, 0.20, -0.2), (A2, 0.15, 0.2), (E3, 0.07, -0.35), (A3, 0.05, 0.35),
                     (D1, 0.12, 0.0)]:
        sig = tone(f_, h2=0.08, phase=rng.random() * 6) * g * e
        mix += pan(sig, p)
        send += pan(sig, p) * 0.6

    # 6) Gouttes très discrètes sur les extinctions
    nd = int(0.18 * SR)
    tt = np.arange(nd) / SR
    penta = [1174.66, 1318.51, 1479.98, 1760.0, 1975.53, 2349.32]
    drops = np.zeros((N, 2))
    for et in liya.extinction_times(D):
        if et is None:
            continue
        fr = penta[rng.integers(len(penta))]
        d = np.sin(2 * np.pi * fr * tt * (1 + 0.04 * np.exp(-tt * 40))) * np.exp(-tt * 38)
        d[:48] *= np.linspace(0, 1, 48)
        i = int(et * SR)
        drops[i:i + nd] += pan(d * 0.035, rng.uniform(-0.7, 0.7))
    mix += drops
    send += drops * 1.2

    # 7) 20,15 s : cloche douce, puis souffle qui accompagne le déplacement
    nb = int(4.5 * SR)
    tt = np.arange(nb) / SR
    bell = np.zeros(nb)
    for r, g, dec in [(1.0, 1.0, 1.1), (2.0, 0.35, 1.6), (2.76, 0.22, 2.2),
                      (5.40, 0.07, 3.5), (8.93, 0.03, 5.0)]:
        bell += g * np.sin(2 * np.pi * 587.33 * r * tt) * np.exp(-tt * dec)
    bell += 0.5 * np.sin(2 * np.pi * D2 * tt) * np.exp(-tt * 0.8)
    bell[: int(0.006 * SR)] *= np.linspace(0, 1, int(0.006 * SR))
    st = np.zeros((N, 2))
    place(st[:, 0], liya.PICK_T, bell * 0.09)
    place(st[:, 1], liya.PICK_T, bell * 0.09)
    mix += st
    send += st * 1.4
    # souffle du déplacement (21–22,3 s), de la case vers le centre
    x = np.clip((T - 20.8) / 1.8, 0, 1)
    ew = np.sin(np.pi * x) ** 2
    whoosh = tvlp(bp(pink(N), 200, 6000), 300 + 2600 * np.sin(np.pi * x)) * ew * 0.14
    pick_col = (liya.grid_order(D).index(D["laSortie"]) % 7) / 6
    p = (pick_col * 2 - 1) * 0.6 * (1 - np.clip((T - 21.0) / 1.3, 0, 1))
    mix += pan(whoosh, p)
    send += pan(whoosh, p) * 0.5

    # 8) 25,6 s : résolution Ré maj9 + sub, extinction douce
    e = 0.6 * np.clip((T - 25.6) / 0.5, 0, 1) ** 2
    e *= np.exp(-np.clip(T - 25.6, 0, None) * 0.28)
    e *= 1 - np.clip((T - 28.6) / 1.4, 0, 1) ** 1.5         # fondu jusqu'au silence à 30 s
    for f_, g, p in [(D1, 0.24, 0.0), (D2, 0.22, -0.15), (A2, 0.16, 0.15),
                     (FS3, 0.08, -0.35), (CS4, 0.045, 0.35), (E4, 0.04, -0.1)]:
        sig = tone(f_, h2=0.06, phase=rng.random() * 6) * g * e
        mix += pan(sig, p)
        send += pan(sig, p) * 0.7

    mix += reverb(send, 2.8, 4200, 1.0) - send * 1.0
    mix[: int(1.5 * SR)] = 0                                 # 0–1,5 s : silence
    mix *= (1 - np.clip((T - 29.2) / 0.8, 0, 1))[:, None]    # fin propre
    # limiteur doux + crête à -3 dBFS
    mix = np.tanh(mix * 1.2) / 1.2
    mix *= db(-3) / np.max(np.abs(mix))
    return mix.astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("month")
    a = ap.parse_args()
    D = liya.load(a.month)
    mix = build(D)
    out = liya.ROOT / "out"
    out.mkdir(exist_ok=True)
    dst = out / "habillage.wav"
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "f.wav"
        wavfile.write(tmp, SR, mix)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp),
                        "-c:a", "pcm_s24le", str(dst)], check=True)
    print(dst)


if __name__ == "__main__":
    main()
