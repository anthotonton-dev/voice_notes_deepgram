# LIYA Intelligence — vidéo mensuelle (30 s)

Vidéo de présentation de 30 s, régénérée chaque mois à partir d'un seul fichier
`data/AAAA-MM.json` : image, habillage sonore synthétisé et voix off ElevenLabs,
mixés dans un MP4 prêt à diffuser (1920x1080, 30 i/s, 900 images, H.264 yuv420p,
AAC 192k, +faststart, −16 LUFS).

## Régénérer le mois suivant (une commande)

```bash
# 1. déposer les données du mois
cp ~/veille/2026-10.json data/2026-10.json
# 2. tout reconstruire
python build.py 2026-10
```

`build.py` calcule et affiche les valeurs, rend l'image, exporte les images de
contrôle, synthétise l'habillage, mixe la voix puis vérifie le résultat (ffprobe
et ebur128). Le texte de la voix off ne contient aucun chiffre et ne change pas
d'un mois à l'autre : les répliques de `out/voix/` sont donc réutilisées telles
quelles. On ne les régénère que si le texte ou la voix changent.

Première fois (ou changement de voix) :

```bash
export ELEVENLABS_API_KEY=…                      # jamais dans un fichier
python voix_elevenlabs.py voices                 # liste les voix FR, en propose 3
python build.py 2026-09 --voice <voice_id>       # génère les répliques puis tout le reste
```

## Fichiers

| Fichier | Rôle |
|---|---|
| `data/AAAA-MM.json` | Seule source des données (format ci-dessous) |
| `liya.py` | Calculs (total, période, mois, majeures, la sortie du mois, dates en français) et chronologie partagée image/son |
| `render.py` | Image → `out/liya_AAAA-MM.mp4` (image seule) ; `--stills N …` → `out/controle/` |
| `sound_design.py` | Habillage → `out/habillage.wav` (48 kHz, stéréo, 24 bits, en Ré) |
| `voix_elevenlabs.py` | `voices`, `generate`, `check`, `mix` → `out/voix/NN.mp3`, `out/liya_final.mp4` |
| `voix-off_fr.srt` | Texte et timecodes de la voix off (source utilisée par `voix_elevenlabs.py`) |
| `build.py` | Enchaîne toute la chaîne et les vérifications |
| `make_example_data.py` | Génère le jeu d'**exemple fictif** `data/2026-09.json` |
| `fonts/` | Instrument Serif (Regular, Italic), JetBrains Mono (OFL) |

Dépendances : Python 3.10+, `ffmpeg`/`ffprobe`, `pip install pillow numpy scipy requests`.

## Données

```json
{ "brand": "LIYA Intelligence", "tagline": "La veille IA qui garde l'essentiel.", "month": "2026-09",
  "releases": [ { "name": "Gemini 4 Argon", "org": "Google DeepMind", "date": "2026-09-30", "major": true } ] }
```

Tout est calculé, rien n'est saisi à la main :

- les sorties datées **après** le mois choisi sont ignorées ;
- **total** : nombre de sorties ; **période** : premier mois des données → mois choisi
  (« avril → septembre 2026 », l'année n'est répétée que si elle change) ;
- **sortiesDuMois** : sorties datées du mois ; **majeures** : sorties `major: true` ;
- **laSortie** : la *dernière* sortie majeure du mois (tri par date, puis ordre du
  fichier). S'il n'y en a aucune, le script s'arrête avec une erreur explicite ;
- dates : « 30 septembre 2026 », « 1er octobre 2026 ».

> ⚠️ `data/2026-09.json` est un **jeu d'exemple fictif**, généré par
> `make_example_data.py` faute de vraies données. Les noms et les organisations
> sont inventés, sauf « Gemini 4 Argon / Google DeepMind », imposé par le brief.
> Il respecte les valeurs attendues (157 / 42 / 33 / Gemini 4 Argon, 30 septembre 2026)
> et contient deux sorties d'octobre, ignorées, pour tester le filtrage. Remplacez-le
> par les vraies données de veille avant diffusion.

## Storyboard (implémentation)

| Temps | Image | Son |
|---|---|---|
| 0–5 s | 1,5 s de noir, puis {total} (420 px) avec mise au point (0,8 s), poussée de +3 % et libellé période ; fondu à 4,5–5 s | Silence, puis nappe grave et impact léger à 1,5 s |
| 5–10 s | {Mois Année} en italique, compteur 0→{sortiesDuMois} (5,7–7,7 s) ; colonne « JJ.MM  nom » en défilement exponentiel de 0,9 à 48 lignes/s, avec flou de mouvement | Un tic à droite à chaque ligne qui passe au centre (même calcul que l'image), jusqu'au bourdonnement |
| 10–13 s | Grille des {total} noms : noms aléatoires, vibration, doublure fantôme, scintillement | Sommet : souffle rose brillant, nuée de micro-clics, grappe grave en trémolo |
| 13–20 s | Retour au calme, vrais noms en gris ; majeures en ivoire à 15,4 s ; extinctions de 16,4 à 18,6 s ; compteur {total}→{majeures} | Le souffle s'assombrit ; accord ouvert à 15,4 s ; une goutte par extinction |
| 20–25 s | Tout s'efface sauf {laSortie}, qui passe au vermillon puis glisse au centre (72 px) ; légendes au-dessus et en dessous | Cloche à 20,15 s, souffle de déplacement |
| 25–30 s | Signature « LIYA *Intelligence* » (150 px) avec mise au point, et baseline | Ré maj9 + sub à 25,6 s, extinction douce |

Chaque chiffre reste à l'écran au moins 1,5 s ({total} : 3 s, {sortiesDuMois} figé
2,3 s, compteur {total} : 2,9 s, {majeures} : environ 2 s, date de la sortie : environ 2 s).
La grille calcule elle-même ses colonnes et sa taille de texte d'après le nombre de
noms et la longueur du plus long.

## Voix off

`voix_elevenlabs.py generate` envoie une requête par réplique à
`POST /v1/text-to-speech/{voice_id}?output_format=mp3_44100_128`, avec
`eleven_multilingual_v2`, stability 0.55, similarity_boost 0.75, style 0,
speaker boost, et `previous_text`/`next_text` pour garder une intonation continue.

`check` (lancé aussi par `mix`) retire le silence de tête et de queue de chaque
réplique, la pose à son timecode exact, puis compare sa durée à la place
disponible (jusqu'à la réplique suivante, ou jusqu'à 30 s pour la dernière). Si
une réplique déborde, le script propose soit `--atempo n=x` (x ≤ 1,08), soit de
raccourcir le texte, et le mix s'arrête tant que ce n'est pas corrigé.

Mix : l'habillage (−4 dB, réglable avec `--bed-gain`) baisse automatiquement sous
la voix (`sidechaincompress` threshold 0.03, ratio 6, attack 20, release 350), puis
`loudnorm` I=−16, TP=−1,5 en deux passes (linéaire).

`python voix_elevenlabs.py mix 2026-09 --sans-voix` produit
`out/liya_final_sans_voix.mp4`, un aperçu image + habillage sans voix.

## Sorties (`out/`)

- `liya_2026-09.mp4` : image seule
- `habillage.wav` : habillage sonore
- `voix/01.mp3 … 08.mp3` : répliques ElevenLabs
- `liya_final.mp4` : vidéo + habillage + voix
- `controle/frame_*.png` : images 90, 250, 350, 500, 590, 700, 850
