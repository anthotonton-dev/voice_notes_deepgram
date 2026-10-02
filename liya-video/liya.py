"""Données et chronologie partagées par render.py et sound_design.py.

Tout ce qui dépend du mois vient de data/AAAA-MM.json. Les fonctions de
chronologie (défilement de la colonne, extinctions, verrouillage de la grille)
sont ici pour que l'image et le son tombent exactement aux mêmes instants.
"""
import json
import math
import random
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FPS = 30
DURATION = 30.0
NFRAMES = int(FPS * DURATION)  # 900
W, H = 1920, 1080

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]


# ---------------------------------------------------------------- données
def fr_date(d: date) -> str:
    jour = "1er" if d.day == 1 else str(d.day)
    return f"{jour} {MOIS[d.month - 1]} {d.year}"


def fr_month(y: int, m: int) -> str:
    return f"{MOIS[m - 1]} {y}"


def fr_period(y0, m0, y1, m1) -> str:
    if y0 == y1:
        return f"{MOIS[m0 - 1]} → {MOIS[m1 - 1]} {y1}"
    return f"{MOIS[m0 - 1]} {y0} → {MOIS[m1 - 1]} {y1}"


def month_end(y, m):
    return date(y + (m == 12), m % 12 + 1, 1)


def load(month: str):
    path = ROOT / "data" / f"{month}.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("month") != month:
        raise ValueError(f"{path}: champ month={raw.get('month')!r} ≠ {month!r}")
    y, m = map(int, month.split("-"))
    end = month_end(y, m)

    releases = []
    for i, r in enumerate(raw["releases"]):
        d = date.fromisoformat(r["date"])
        if d >= end:          # sorties postérieures au mois : ignorées
            continue
        releases.append({"name": r["name"], "org": r["org"], "date": d,
                         "major": bool(r["major"]), "idx": i})
    if not releases:
        raise ValueError("aucune sortie dans les données")
    releases.sort(key=lambda r: (r["date"], r["idx"]))  # date puis ordre du fichier

    in_month = [r for r in releases if (r["date"].year, r["date"].month) == (y, m)]
    majors = [r for r in releases if r["major"]]
    majors_month = [r for r in in_month if r["major"]]
    if not majors_month:
        raise ValueError(f"aucune sortie majeure en {fr_month(y, m)} : "
                         "impossible de choisir « la sortie du mois »")
    pick = majors_month[-1]
    first = releases[0]["date"]

    return {
        "brand": raw["brand"],
        "tagline": raw["tagline"],
        "month": month, "year": y, "mon": m,
        "releases": releases,
        "in_month": in_month,
        "total": len(releases),
        "sortiesDuMois": len(in_month),
        "majeures": len(majors),
        "laSortie": pick,
        "periode": fr_period(first.year, first.month, y, m),
        "moisAnnee": fr_month(y, m),                      # « septembre 2026 »
        "MoisAnnee": fr_month(y, m).capitalize(),         # « Septembre 2026 »
        "laSortieDate": fr_date(pick["date"]),
    }


def summary(D) -> str:
    p = D["laSortie"]
    return (f"total={D['total']}  période=« {D['periode']} »  "
            f"sortiesDuMois={D['sortiesDuMois']}  majeures={D['majeures']}  "
            f"laSortie=« {p['name']} », {p['org']}, {D['laSortieDate']}")


# ---------------------------------------------------------------- easing
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def prog(t, t0, t1):
    return clamp((t - t0) / (t1 - t0))


def ease_io(x):
    x = clamp(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_in(x):
    x = clamp(x)
    return x ** 3


def lerp(a, b, x):
    return a + (b - a) * x


# ---------------------------------------------------------------- scène 2 : colonne
SCROLL_T0, SCROLL_T1 = 5.0, 10.0
SCROLL_V0, SCROLL_V1 = 0.9, 48.0              # lignes / s
_K = math.log(SCROLL_V1 / SCROLL_V0) / (SCROLL_T1 - SCROLL_T0)


def scroll_pos(t):
    """Position (en lignes) du défilement : 0 à 5 s, accélération exponentielle."""
    t = clamp(t, SCROLL_T0, SCROLL_T1)
    return SCROLL_V0 / _K * (math.exp(_K * (t - SCROLL_T0)) - 1)


def scroll_speed(t):
    if t < SCROLL_T0:
        return 0.0
    t = min(t, SCROLL_T1)
    return SCROLL_V0 * math.exp(_K * (t - SCROLL_T0))


def scroll_time(s):
    """Inverse de scroll_pos."""
    return SCROLL_T0 + math.log(1 + s * _K / SCROLL_V0) / _K


COL_LEAD = 6  # lignes de fin du mois précédent au-dessus du centre au départ


def column_items(D):
    """Lignes « JJ.MM  nom » : fin du mois précédent, sorties du mois, puis d'autres."""
    rel = D["releases"]
    before = [r for r in rel if r["date"] < D["in_month"][0]["date"]]
    lead = before[-COL_LEAD:]
    others = [r for r in rel if r not in lead and r not in D["in_month"]]
    random.Random(7).shuffle(others)
    items = lead + D["in_month"] + others
    while len(items) < 140:
        items = items + items
    return [f"{r['date'].day:02d}.{r['date'].month:02d}  {r['name']}" for r in items]


def column_center_index(t):
    """Indice (flottant) de la ligne au centre. La ligne len(lead)-1 y est à 5 s."""
    return (COL_LEAD - 1) + scroll_pos(t)


def tick_times():
    """Instants où une ligne passe au centre de la colonne (5–10 s)."""
    out, n = [], 1
    total = scroll_pos(SCROLL_T1)
    while n <= total:
        out.append(scroll_time(n))
        n += 1
    return out


# ---------------------------------------------------------------- scènes 3–5 : grille
NOISE_T0, CALM_T0, CALM_T1 = 10.0, 13.0, 14.4
MAJOR_T = 15.4
EXT_T0, EXT_T1, EXT_FADE = 16.4, 18.4, 0.2
COUNT_T0 = 13.5
PICK_T = 20.15


def grid_order(D):
    """Ordre des cases : chronologique."""
    return list(D["releases"])


def lock_times(D):
    """Instant où chaque case retrouve son vrai nom (13–14,4 s)."""
    rng = random.Random(11)
    return [lerp(CALM_T0 + 0.15, CALM_T1, rng.random() ** 0.8) for _ in D["releases"]]


def extinction_times(D):
    """Instant de début d'extinction de chaque case non majeure (None pour les majeures)."""
    cells = grid_order(D)
    minors = [i for i, r in enumerate(cells) if not r["major"]]
    rng = random.Random(23)
    rng.shuffle(minors)
    n = len(minors)
    out = [None] * len(cells)
    for k, i in enumerate(minors):
        x = (k + 0.5) / n
        out[i] = EXT_T0 + (EXT_T1 - EXT_T0) * (0.5 * x + 0.5 * _smooth_inv(x))
    return out


def _smooth_inv(x):
    # répartit les extinctions : lentes au début, rapides au milieu, lentes à la fin
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if ease_io(mid) < x:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def counter_value(D, t, ext):
    """Compteur de la scène 4 : total, puis décompte synchronisé sur les extinctions."""
    gone = sum(1 for e in ext if e is not None and e <= t)
    return D["total"] - gone
