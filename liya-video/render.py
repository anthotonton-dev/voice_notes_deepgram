"""Rendu image de la vidéo LIYA Intelligence (1920x1080, 30 i/s, 900 images).

    python render.py 2026-09                     # → out/liya_2026-09.mp4 (image seule)
    python render.py 2026-09 --stills 90 250 350 # → out/controle/frame_0090.png …

Rendu antialiasé (FreeType via Pillow), placement sous-pixel, composition en
flottant (numpy), flou de mise au point et flou de mouvement vertical.
"""
import argparse
import math
import random
import subprocess
import sys
from functools import lru_cache
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy.ndimage import uniform_filter1d

import liya
from liya import (W, H, FPS, NFRAMES, clamp, prog, ease_io, ease_out, lerp)

FONTS = liya.ROOT / "fonts"
SERIF = str(FONTS / "InstrumentSerif-Regular.ttf")
SERIF_I = str(FONTS / "InstrumentSerif-Italic.ttf")
MONO = str(FONTS / "JetBrainsMono-Regular.ttf")
MONO_ADV = 0.6  # avance JetBrains Mono, en em

BG = np.array([12, 12, 11], np.float32)
IVORY = np.array([242, 238, 230], np.float32)
GREY = np.array([138, 133, 123], np.float32)
ACCENT = np.array([255, 90, 42], np.float32)


# ------------------------------------------------------------------ primitives
@lru_cache(maxsize=512)
def font(path, size):
    return ImageFont.truetype(path, size=size)


def F(path, size):
    return font(path, round(float(size), 2))


def text_mask(s, fnt, x, y, anchor, blur):
    """Masque L antialiasé de s, ancré en (x, y) avec placement sous-pixel."""
    l, t, r, b = fnt.getbbox(s, anchor=anchor)
    ix, iy = math.floor(x), math.floor(y)
    pad = 2 + int(math.ceil(blur * 3))
    w, h = int(r - l) + 2 * pad + 2, int(b - t) + 2 * pad + 2
    im = Image.new("L", (w, h))
    ImageDraw.Draw(im).text((pad - l + (x - ix), pad - t + (y - iy)), s,
                            font=fnt, fill=255, anchor=anchor)
    if blur > 0.05:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    return np.asarray(im, np.float32) / 255.0, ix + int(l) - pad, iy + int(t) - pad


def composite(frame, m, x0, y0, color, alpha):
    if alpha <= 0.002:
        return
    h, w = m.shape
    xa, ya, xb, yb = max(x0, 0), max(y0, 0), min(x0 + w, W), min(y0 + h, H)
    if xa >= xb or ya >= yb:
        return
    mm = m[ya - y0:yb - y0, xa - x0:xb - x0, None] * alpha
    reg = frame[ya:yb, xa:xb]
    reg += (color - reg) * mm


def text(frame, s, path, size, x, y, color, alpha=1.0, anchor="ls", blur=0.0):
    if alpha <= 0.002 or not s:
        return
    s = s.replace("'", "’")  # apostrophe typographique
    m, x0, y0 = text_mask(s, F(path, size), x, y, anchor, blur)
    composite(frame, m, x0, y0, color, alpha)


def width(s, path, size):
    return F(path, size).getlength(s)


# ------------------------------------------------------------------ mise en page de la grille
GRID_BOX = (96, 64, 1824, 846)   # x0, y0, x1, y1 — le bas est réservé au compteur
GRID_LINE = 1.85                 # hauteur de ligne, en em
GRID_GAP = 2.0                   # espace entre colonnes, en caractères


def grid_layout(names):
    """Colonnes et taille calculées d'après le nombre de noms et le plus long."""
    n, maxlen = len(names), max(len(s) for s in names)
    x0, y0, x1, y1 = GRID_BOX
    best = None
    for c in range(1, n + 1):
        r = math.ceil(n / c)
        fs = min((x1 - x0) / c / ((maxlen + GRID_GAP) * MONO_ADV), (y1 - y0) / r / GRID_LINE)
        if best is None or fs > best[0] + 1e-9:
            best = (fs, c, r)
    fs, c, r = best
    fs = min(fs, 40.0)
    cw, rh = (x1 - x0) / c, (y1 - y0) / r
    used_w = c * cw - GRID_GAP * MONO_ADV * fs
    ox = x0 + ((x1 - x0) - used_w) / 2 - 0  # centre le bloc
    pos = []
    for i in range(n):
        row, col = divmod(i, c)
        pos.append((ox + col * cw, y0 + (row + 0.5) * rh + 0.36 * fs))  # (gauche, ligne de base)
    return fs, c, r, pos


# ------------------------------------------------------------------ contexte par processus
CTX = {}


def init(month):
    D = liya.load(month)
    cells = liya.grid_order(D)
    names = [r["name"] for r in cells]
    fs, c, r, pos = grid_layout(names)
    CTX.update(D=D, cells=cells, names=names, fs=fs, cols=c, rows=r, pos=pos,
               col_items=liya.column_items(D),
               locks=liya.lock_times(D), ext=liya.extinction_times(D),
               pick=cells.index(D["laSortie"]))


# ------------------------------------------------------------------ scènes
def scene1(f, t, D):
    if not 1.5 <= t < 5.0:
        return
    a = ease_out(prog(t, 1.5, 2.1)) * (1 - ease_io(prog(t, 4.5, 5.0)))
    s = 1.0 + 0.03 * ease_io(prog(t, 1.5, 5.0))     # poussée très lente
    blur = 16 * (1 - ease_out(prog(t, 1.5, 2.3)))   # mise au point
    cx, cy = W / 2, 470
    size = 420 * s
    text(f, str(D["total"]), SERIF, size, cx, cy + (612 - cy) * s, IVORY, a, "ms", blur)
    la = ease_out(prog(t, 2.3, 3.0)) * (1 - ease_io(prog(t, 4.5, 5.0)))
    text(f, f"nouveautés IA · {D['periode']}", MONO, 26 * s, cx, cy + (708 - cy) * s,
         GREY, la, "ms")


def scene2(f, t, D):
    if not 5.0 <= t < 10.15:
        return
    out = 1 - ease_io(prog(t, 9.75, 10.1))
    # --- colonne de gauche
    LX = 210
    a1 = ease_out(prog(t, 5.15, 5.8)) * out
    text(f, D["MoisAnnee"], SERIF_I, 76, LX, 352, IVORY, a1, "ls")
    a2 = ease_out(prog(t, 5.35, 5.9)) * out
    n = int(math.floor(D["sortiesDuMois"] * ease_out(prog(t, 5.7, 7.7)) + 1e-6))
    text(f, str(n), SERIF, 300, LX - 6, 668, IVORY, a2, "ls")
    text(f, "nouveautés IA ce mois-ci", MONO, 24, LX, 742, GREY,
         ease_out(prog(t, 5.6, 6.2)) * out, "ls")

    # --- colonne de droite : défilement exponentiel
    ca = ease_out(prog(t, 5.0, 5.6)) * out
    if ca <= 0:
        return
    items = CTX["col_items"]
    LH, FS, CX = 46.0, 26.0, 1080
    c = liya.column_center_index(t)
    layer = np.zeros((H, W - CX + 40), np.float32)
    j0, j1 = int(math.floor(c - 600 / LH)), int(math.ceil(c + 600 / LH))
    fnt = F(MONO, FS)
    for j in range(max(j0, 0), min(j1, len(items) - 1) + 1):
        y = H / 2 + (j - c) * LH + 0.36 * FS
        m, x0, y0 = text_mask(items[j], fnt, 40.0, y, "ls", 0)
        h, w = m.shape
        ya, yb = max(y0, 0), min(y0 + h, H)
        if ya < yb:
            xb = min(x0 + w, layer.shape[1])
            layer[ya:yb, x0:xb] = np.maximum(layer[ya:yb, x0:xb], m[ya - y0:yb - y0, :xb - x0])
    # flou de mouvement vertical proportionnel à la vitesse
    v = liya.scroll_speed(t) * LH / FPS          # px / image
    k = int(round(v * 0.55))
    if k >= 2:
        layer = uniform_filter1d(layer, size=k, axis=0, mode="constant")
        layer *= 1 + 0.25 * min(k / 30, 1)       # compense la perte de densité
    yy = np.arange(H, dtype=np.float32) - H / 2
    fade = np.clip(1 - (np.abs(yy) - 90) / 400, 0, 1) ** 1.6
    hi = np.exp(-(yy / 24) ** 2)                 # ligne centrale plus claire
    col = GREY[None, :] * (1 - hi[:, None]) + IVORY[None, :] * hi[:, None]
    alpha = (fade * (0.55 + 0.45 * hi))[:, None, None] * ca
    reg = f[:, CX - 40:]
    reg += (col[:, None, :] - reg) * (np.clip(layer, 0, 1)[:, :, None] * alpha)


def _rng(*k):
    return random.Random(hash(k) & 0xFFFFFFFF)


def grid_scenes(f, t, frame_idx, D):
    if not 10.0 <= t < 25.0:
        return
    names, cells, pos, fs = CTX["names"], CTX["cells"], CTX["pos"], CTX["fs"]
    locks, ext, pick = CTX["locks"], CTX["ext"], CTX["pick"]
    n = len(names)
    g_in = ease_out(prog(t, 10.0, 10.12))
    g_out = 1 - ease_io(prog(t, 20.0, 20.6))      # tout s'efface sauf la sortie du mois
    maj_x = ease_io(prog(t, liya.MAJOR_T, liya.MAJOR_T + 0.5))
    ifr = frame_idx
    for i in range(n):
        if i == pick and t >= 20.0:
            continue
        x, y = pos[i]
        lk = locks[i]
        a_noise = 1 - ease_io(prog(t, liya.CALM_T0, lk)) if t < lk else 0.0
        a = g_in
        if t >= 20.0:
            a *= g_out
        if a <= 0.002:
            continue
        if a_noise > 0:
            # --- le bruit : noms aléatoires, vibration, doublure, scintillement
            period = 1 + int(round(6 * (1 - a_noise) ** 2)) + (i % 2)
            rn = _rng(i, ifr // period)
            name = names[rn.randrange(n)]
            rj = _rng(i, ifr, 1)
            jx, jy = rj.uniform(-3, 3) * a_noise, rj.uniform(-2.5, 2.5) * a_noise
            fl = lerp(1.0, rj.uniform(0.18, 1.0), a_noise)
            colr = GREY + (IVORY - GREY) * (rj.random() * 0.8 * a_noise)
            if rj.random() < 0.08 * a_noise:
                fl *= 0.15                                     # trou de scintillement
            text(f, name, MONO, fs, x + jx, y + jy, colr, a * fl, "ls")
            gname = names[_rng(i, ifr // max(1, period - 1), 2).randrange(n)]
            gx, gy = rj.uniform(-12, 12), rj.uniform(-5, 5)
            text(f, gname, MONO, fs, x + gx * a_noise, y + gy * a_noise, GREY,
                 a * 0.28 * a_noise, "ls", blur=0.6)
            # retour progressif du vrai nom pendant le calme
            if t > liya.CALM_T0:
                text(f, names[i], MONO, fs, x, y, GREY, a * (1 - a_noise) ** 2 * 0.9, "ls")
            continue
        # --- la mise en ordre
        major = cells[i]["major"]
        colr = GREY + (IVORY - GREY) * (maj_x if major else 0)
        if not major and ext[i] is not None:
            colr = GREY
            a *= lerp(1.0, 0.07, ease_out(prog(t, ext[i], ext[i] + liya.EXT_FADE)))
        text(f, names[i], MONO, fs, x, y, colr, a, "ls")

    # --- compteur bas gauche
    if 13.5 <= t < 21.0:
        D_ = D
        ca = ease_out(prog(t, liya.COUNT_T0, liya.COUNT_T0 + 0.5)) * (1 - ease_io(prog(t, 20.3, 20.8)))
        v = liya.counter_value(D_, t, ext)
        CY, CX = 1012, 96
        text(f, str(v), SERIF, 150, CX - 4, CY, IVORY, ca, "ls")
        lx = CX + width(str(D_["total"]), SERIF, 150) + 34
        sw = ease_io(prog(t, 16.9, 17.6))           # changement de libellé
        text(f, "nouveautés IA", MONO, 24, lx, CY - 8, GREY, ca * (1 - sw), "ls")
        text(f, "sorties majeures", MONO, 24, lx, CY - 8, GREY, ca * sw, "ls")

    # --- la sortie du mois
    if t >= liya.MAJOR_T:
        pick_scene(f, t, D, pos[pick], fs, g_in)


def pick_scene(f, t, D, p, fs, g_in):
    r = D["laSortie"]
    name = r["name"]
    out = 1 - ease_io(prog(t, 24.4, 25.0))
    # couleur : gris → ivoire (majeure) → vermillon à 20,15 s
    maj = ease_io(prog(t, liya.MAJOR_T, liya.MAJOR_T + 0.5))
    acc = ease_io(prog(t, liya.PICK_T, liya.PICK_T + 0.35))
    col = GREY + (IVORY - GREY) * maj
    col = col + (ACCENT - col) * acc
    # glissement vers le centre en grandissant (21–22,3 s)
    e = ease_io(prog(t, 21.0, 22.3))
    size = lerp(fs, 72.0, e)
    end_left = W / 2 - len(name) * MONO_ADV * 72.0 / 2
    x = lerp(p[0], end_left, e)
    y = lerp(p[1], H / 2 + 0.36 * 72, e)
    text(f, name, MONO, size, x, y, col, g_in * out, "ls")
    if t >= 21.8:
        a = ease_out(prog(t, 22.1, 22.8)) * out
        dy = 10 * (1 - ease_out(prog(t, 22.1, 22.9)))
        text(f, f"la sortie du mois · {D['moisAnnee']}", MONO, 26, W / 2, 452 + dy, GREY, a, "ms")
        text(f, f"{r['org']} · {D['laSortieDate']}", MONO, 26, W / 2, 664 - dy, GREY, a, "ms")


def scene6(f, t, D):
    if t < 25.0:
        return
    brand = D["brand"].split(" ", 1)
    roman, ital = brand[0], (" " + brand[1]) if len(brand) > 1 else ""
    a = ease_out(prog(t, 25.25, 26.1))
    blur = 12 * (1 - ease_out(prog(t, 25.25, 26.3)))
    S = 150
    w1, w2 = width(roman, SERIF, S), width(ital, SERIF_I, S)
    x0 = W / 2 - (w1 + w2) / 2
    y = 588
    text(f, roman, SERIF, S, x0, y, IVORY, a, "ls", blur)
    text(f, ital, SERIF_I, S, x0 + w1, y, IVORY, a, "ls", blur)
    text(f, D["tagline"], MONO, 26, W / 2, 690, GREY, ease_out(prog(t, 26.4, 27.3)), "ms")


def render_frame(i):
    t = i / FPS
    D = CTX["D"]
    f = np.empty((H, W, 3), np.float32)
    f[:] = BG
    scene1(f, t, D)
    scene2(f, t, D)
    grid_scenes(f, t, i, D)
    scene6(f, t, D)
    # léger tramage pour éviter les aplats en escalier dans les flous
    f += np.random.default_rng(i).random((H, W, 1), np.float32) - 0.5
    return np.clip(f + 0.5, 0, 255).astype(np.uint8).tobytes()


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("month", help="AAAA-MM (lit data/AAAA-MM.json)")
    ap.add_argument("--stills", type=int, nargs="*", help="exporte seulement ces images en PNG")
    ap.add_argument("--jobs", type=int, default=None)
    a = ap.parse_args()

    init(a.month)
    D = CTX["D"]
    print(liya.summary(D))
    print(f"grille : {len(CTX['names'])} noms, {CTX['cols']} colonnes × {CTX['rows']} lignes, "
          f"corps {CTX['fs']:.1f} px")
    out = liya.ROOT / "out"
    out.mkdir(exist_ok=True)

    if a.stills is not None:
        d = out / "controle"
        d.mkdir(exist_ok=True)
        for i in a.stills:
            buf = render_frame(i)
            p = d / f"frame_{i:04d}.png"
            Image.frombytes("RGB", (W, H), buf).save(p)
            print(p)
        return

    dst = out / f"liya_{a.month}.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int",
           "-c:v", "libx264", "-preset", "slow", "-crf", "15", "-tune", "film",
           "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
           "-color_trc", "bt709", "-color_range", "tv",
           "-frames:v", str(NFRAMES), "-movflags", "+faststart", str(dst)]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with Pool(a.jobs, initializer=init, initargs=(a.month,)) as pool:
        for k, buf in enumerate(pool.imap(render_frame, range(NFRAMES), chunksize=3)):
            ff.stdin.write(buf)
            if k % 90 == 0:
                print(f"  image {k}/{NFRAMES}", file=sys.stderr, flush=True)
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg a échoué")
    print(dst)


if __name__ == "__main__":
    main()
