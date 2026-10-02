"""Chaîne complète en une commande.

    python build.py 2026-10                   # image + habillage + mix (voix déjà générées)
    python build.py 2026-10 --voice VOICE_ID  # génère d'abord les voix manquantes

Étapes : calcul des valeurs → image (out/liya_AAAA-MM.mp4) → images de contrôle
→ habillage (out/habillage.wav) → voix (out/voix/*.mp3) → mix (out/liya_final.mp4)
→ vérifications ffprobe + ebur128.
"""
import argparse
import re
import subprocess
import sys

import liya

PY = sys.executable
STILLS = ["90", "250", "350", "500", "590", "700", "850"]
EXPECTED = {"2026-09": {"total": 157, "sortiesDuMois": 42, "majeures": 33,
                        "laSortie": ("Gemini 4 Argon", "Google DeepMind", "30 septembre 2026")}}


def run(*args):
    print("$", " ".join(args), flush=True)
    subprocess.run(list(args), check=True, cwd=liya.ROOT)


def verify_values(month):
    D = liya.load(month)
    print(liya.summary(D))
    exp = EXPECTED.get(month)
    if exp:
        got = {"total": D["total"], "sortiesDuMois": D["sortiesDuMois"], "majeures": D["majeures"],
               "laSortie": (D["laSortie"]["name"], D["laSortie"]["org"], D["laSortieDate"])}
        for k, v in exp.items():
            print(f"  {k:<14} attendu {v!s:<52} obtenu {got[k]!s:<52} "
                  f"{'OK' if got[k] == v else 'ÉCART'}")
        if got != exp:
            sys.exit("valeurs calculées ≠ valeurs attendues")


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries",
                        "stream=index,codec_type,codec_name,pix_fmt,width,height,r_frame_rate,"
                        "nb_read_frames,sample_rate,channels,bit_rate:format=duration",
                        "-of", "compact", str(path)], capture_output=True, text=True, check=True)
    print(r.stdout.strip())
    v = [l for l in r.stdout.splitlines() if "codec_type=video" in l]
    a = [l for l in r.stdout.splitlines() if "codec_type=audio" in l]
    frames = int(re.search(r"nb_read_frames=(\d+)", v[0]).group(1))
    dur = float(re.search(r"duration=([\d.]+)", r.stdout.splitlines()[-1]).group(1))
    ok = len(v) == 1 and len(a) == 1 and frames == liya.NFRAMES and abs(dur - 30.0) < 0.02
    print(f"  pistes vidéo={len(v)} audio={len(a)} images={frames} durée={dur:.3f} s → "
          f"{'OK' if ok else 'ÉCHEC'}")
    return ok


def loudness(path):
    r = subprocess.run(["ffmpeg", "-nostats", "-i", str(path), "-af", "ebur128=peak=true",
                        "-f", "null", "-"], capture_output=True, text=True)
    s = r.stderr[r.stderr.rfind("Summary:"):]
    i = re.search(r"I:\s*(-?[\d.]+) LUFS", s).group(1)
    lra = re.search(r"LRA:\s*(-?[\d.]+) LU", s).group(1)
    tp = re.search(r"True peak:\s*Peak:\s*(-?[\d.]+) dBFS", s, re.S).group(1)
    print(f"  ebur128 : I = {i} LUFS, LRA = {lra} LU, true peak = {tp} dBTP "
          f"(cible I=-16, TP≤-1.5)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("month")
    ap.add_argument("--voice", help="voice_id ElevenLabs (génère les répliques manquantes)")
    ap.add_argument("--atempo", nargs="*", default=[])
    a = ap.parse_args()

    verify_values(a.month)
    run(PY, "render.py", a.month)
    run(PY, "render.py", a.month, "--stills", *STILLS)
    run(PY, "sound_design.py", a.month)
    if a.voice:
        run(PY, "voix_elevenlabs.py", "generate", "--voice", a.voice)
    mix = [PY, "voix_elevenlabs.py", "mix", a.month]
    if a.atempo:
        mix += ["--atempo", *a.atempo]
    run(*mix)
    final = liya.ROOT / "out" / "liya_final.mp4"
    print("\nVérifications")
    probe(final)
    loudness(final)


if __name__ == "__main__":
    main()
