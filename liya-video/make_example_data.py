"""Génère un jeu de données d'EXEMPLE FICTIF : data/2026-09.json.

À n'utiliser qu'en l'absence de vraies données. Les noms de modèles et
d'organisations sont inventés (sauf « Gemini 4 Argon », imposé par le brief).
Le jeu respecte exactement les valeurs attendues :
total 157, sortiesDuMois 42, majeures 33,
laSortie = « Gemini 4 Argon », Google DeepMind, 30 septembre 2026.

    python make_example_data.py            # écrit data/2026-09.json
"""
import calendar
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent

FAMILIES = [
    ("Nimbus", "Stratus Labs"), ("Corvid", "Corvid AI"), ("Halden", "Halden Research"),
    ("Orrery", "Orrery"), ("Kestrel", "Kestrel Systems"), ("Lumen", "Lumen Works"),
    ("Basalt", "Basalt AI"), ("Tessera", "Tessera Lab"), ("Vireo", "Vireo"),
    ("Quill", "Quillmind"), ("Saffron", "Saffron AI"), ("Mistral", "Brise"),
    ("Atlas", "Meridian AI"), ("Pellucid", "Pellucid"), ("Ondine", "Ondine Labs"),
    ("Cobalt", "Cobalt Research"), ("Ferro", "Ferro AI"), ("Larkspur", "Larkspur"),
    ("Sable", "Sable Systems"), ("Tamarin", "Tamarin AI"), ("Umber", "Umber Labs"),
    ("Wren", "Wren AI"), ("Zephyr", "Zephyr Lab"), ("Aster", "Aster Research"),
    ("Brume", "Brume"), ("Cirrus", "Stratus Labs"), ("Delta", "Delta Nine"),
    ("Ember", "Ember AI"), ("Fjord", "Fjord Labs"), ("Gemma", "Google DeepMind"),
]
SUFFIX = ["", " Mini", " Pro", " Flash", " Turbo", " Coder", " Vision", " Lite",
          " Instruct", " Max", " Nano", " Edge", " Reason", " Audio", " 70B", " 8B"]

# sorties par mois (avril → septembre 2026) et majeures par mois
PER_MONTH = {4: 20, 5: 22, 6: 23, 7: 24, 8: 26, 9: 42}     # = 157
MAJ_MONTH = {4: 4, 5: 4, 6: 4, 7: 4, 8: 5, 9: 12}          # = 33


def main():
    rng = random.Random(2026)
    used = {"Gemini 4 Argon"}

    def name():
        while True:
            fam, org = rng.choice(FAMILIES)
            v = rng.choice(["2", "2.5", "3", "3.1", "3.5", "4", "4.1", "5", "K2", "R1", "X"])
            n = f"{fam} {v}{rng.choice(SUFFIX)}"
            if n not in used and len(n) <= 20:
                used.add(n)
                return n, org

    releases = []
    for m, count in PER_MONTH.items():
        ndays = calendar.monthrange(2026, m)[1]
        last_day = 29 if m == 9 else ndays          # le 30/09 est traité à part
        n_here = count - (3 if m == 9 else 0)
        days = sorted(rng.randint(1, last_day) for _ in range(n_here))
        majors = set(rng.sample(range(n_here), MAJ_MONTH[m] - (2 if m == 9 else 0)))
        for k, d in enumerate(days):
            n, org = name()
            releases.append({"name": n, "org": org, "date": f"2026-{m:02d}-{d:02d}",
                             "major": k in majors})

    # 30 septembre : une majeure AVANT dans le fichier, la sortie du mois, puis une mineure.
    # (vérifie le départage « date, puis ordre du fichier »)
    n, org = name()
    releases.append({"name": n, "org": org, "date": "2026-09-30", "major": True})
    releases.append({"name": "Gemini 4 Argon", "org": "Google DeepMind",
                     "date": "2026-09-30", "major": True})
    n, org = name()
    releases.append({"name": n, "org": org, "date": "2026-09-30", "major": False})

    # Sorties postérieures au mois : doivent être ignorées par le calcul.
    for d in ("2026-10-01", "2026-10-02"):
        n, org = name()
        releases.append({"name": n, "org": org, "date": d, "major": True})

    data = {
        "_note": "JEU D'EXEMPLE FICTIF — remplacer par les vraies données de veille.",
        "brand": "LIYA Intelligence",
        "tagline": "La veille IA qui garde l'essentiel.",
        "month": "2026-09",
        "releases": releases,
    }
    out = ROOT / "data" / "2026-09.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"écrit {out} ({len(releases)} entrées, dont 2 postérieures au mois)")


if __name__ == "__main__":
    main()
