"""Voix off ElevenLabs + mixage final.

La clé est lue dans la variable d'environnement ELEVENLABS_API_KEY ; elle n'est
jamais écrite, affichée ni journalisée.

    python voix_elevenlabs.py voices                  # liste les voix FR, en propose 3
    python voix_elevenlabs.py generate --voice ID     # une requête par réplique → out/voix/NN.mp3
    python voix_elevenlabs.py check                   # durées vs place disponible
    python voix_elevenlabs.py mix 2026-09             # → out/liya_final.mp4
    python voix_elevenlabs.py mix 2026-09 --atempo 7=1.05
    python voix_elevenlabs.py mix 2026-09 --sans-voix # aperçu image + habillage seul
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import liya

ROOT = liya.ROOT
OUT = ROOT / "out"
VOIX = OUT / "voix"
SRT = ROOT / "voix-off_fr.srt"
API = "https://api.elevenlabs.io"
MODEL = "eleven_multilingual_v2"
SETTINGS = {"stability": 0.55, "similarity_boost": 0.75, "style": 0, "use_speaker_boost": True}
ATEMPO_MAX = 1.08


# ------------------------------------------------------------------ SRT
def read_srt(path=SRT):
    blocks = re.split(r"\n\s*\n", path.read_text(encoding="utf-8").strip())
    lines = []

    def ts(s):
        h, m, rest = s.split(":")
        sec, ms = rest.split(",")
        return int(h) * 3600 + int(m) * 60 + int(sec) + int(ms) / 1000

    for b in blocks:
        rows = b.strip().splitlines()
        a, z = [x.strip() for x in rows[1].split("-->")]
        lines.append({"n": int(rows[0]), "start": ts(a), "end": ts(z),
                      "text": " ".join(r.strip() for r in rows[2:])})
    for i, l in enumerate(lines):
        nxt = lines[i + 1]["start"] if i + 1 < len(lines) else liya.DURATION
        l["slot"] = nxt - l["start"]
    return lines


# ------------------------------------------------------------------ API
def session():
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        sys.exit("ELEVENLABS_API_KEY n'est pas définie dans l'environnement.")
    import requests
    s = requests.Session()
    s.headers["xi-api-key"] = key
    return s


def cmd_voices(a):
    s = session()
    r = s.get(f"{API}/v1/voices", timeout=30)
    r.raise_for_status()
    voices = r.json().get("voices", [])

    def is_fr(v):
        lab = {k: str(x).lower() for k, x in (v.get("labels") or {}).items()}
        langs = [str(x.get("language", "")).lower() for x in v.get("verified_languages") or []]
        blob = " ".join([v.get("name", ""), v.get("description") or ""] + list(lab.values())).lower()
        return ("fr" in langs or lab.get("language") == "fr" or "french" in blob
                or "français" in blob or "france" in blob or "parisian" in blob)

    def score(v):
        lab = {k: str(x).lower() for k, x in (v.get("labels") or {}).items()}
        blob = " ".join([v.get("description") or ""] + list(lab.values())).lower()
        sc = 0
        sc += 3 * any(w in blob for w in ("deep", "grave", "low", "bass", "baritone"))
        sc += 2 * any(w in blob for w in ("calm", "pos", "soft", "warm", "smooth", "measured"))
        sc += 2 * any(w in blob for w in ("narrat", "documentary", "audiobook", "news"))
        sc += 1 * (lab.get("gender") == "male")
        sc += 1 * (lab.get("age") in ("middle aged", "middle-aged", "old"))
        sc -= 2 * any(w in blob for w in ("young", "energetic", "excited", "child"))
        return sc

    fr = sorted([v for v in voices if is_fr(v)], key=score, reverse=True)
    print(f"{len(voices)} voix dans le compte, {len(fr)} françaises :\n")
    for v in fr:
        lab = v.get("labels") or {}
        desc = ", ".join(f"{k}={x}" for k, x in lab.items())
        print(f"  [{score(v):+d}] {v['voice_id']}  {v['name']:<24} {desc}")
        if v.get("preview_url"):
            print(f"        aperçu : {v['preview_url']}")
    print("\nPropositions (posées, plutôt graves) :")
    for v in fr[:3]:
        print(f"  → {v['name']}  ({v['voice_id']})")
    if not fr:
        print("  aucune voix française détectée : ajoutez-en depuis la Voice Library d'ElevenLabs.")


def cmd_generate(a):
    s = session()
    VOIX.mkdir(parents=True, exist_ok=True)
    lines = read_srt()
    for i, l in enumerate(lines):
        dst = VOIX / f"{l['n']:02d}.mp3"
        if dst.exists() and not a.force:
            print(f"  {dst.name} existe (--force pour régénérer)")
            continue
        body = {"text": l["text"], "model_id": MODEL, "voice_settings": SETTINGS}
        if i > 0:
            body["previous_text"] = lines[i - 1]["text"]
        if i + 1 < len(lines):
            body["next_text"] = lines[i + 1]["text"]
        r = s.post(f"{API}/v1/text-to-speech/{a.voice}",
                   params={"output_format": "mp3_44100_128"}, json=body, timeout=120)
        if r.status_code != 200:
            sys.exit(f"ElevenLabs {r.status_code} sur la réplique {l['n']} : {r.text[:300]}")
        dst.write_bytes(r.content)
        print(f"  {dst.name}  « {l['text']} »")
    (VOIX / "voice.json").write_text(json.dumps({"voice_id": a.voice, "model_id": MODEL,
                                                 "voice_settings": SETTINGS}, indent=1))
    cmd_check(a)


# ------------------------------------------------------------------ durées
def trimmed(src: Path, tempo: float, dst: Path):
    """Retire le silence de tête et de queue, applique un éventuel atempo, 48 kHz stéréo."""
    sil = "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.02"
    af = f"{sil},areverse,{sil},areverse"
    if abs(tempo - 1) > 1e-6:
        af += f",atempo={tempo:.4f}"
    af += ",aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-af", af, str(dst)],
                   check=True)
    return duration(dst)


def duration(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", str(p)], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def parse_atempo(items):
    out = {}
    for it in items or []:
        n, x = it.split("=")
        x = float(x)
        if not 1.0 <= x <= ATEMPO_MAX:
            sys.exit(f"atempo {x} hors de [1, {ATEMPO_MAX}]")
        out[int(n)] = x
    return out


def check(voice_dir, tempos, workdir):
    lines = read_srt()
    rows, problems = [], []
    for l in lines:
        src = voice_dir / f"{l['n']:02d}.mp3"
        if not src.exists():
            src = voice_dir / f"{l['n']:02d}.wav"
        if not src.exists():
            sys.exit(f"réplique manquante : {voice_dir}/{l['n']:02d}.mp3")
        tempo = tempos.get(l["n"], 1.0)
        d = trimmed(src, tempo, workdir / f"{l['n']:02d}.wav")
        status = "ok"
        if d > l["slot"]:
            need = d * tempo / l["slot"]
            if need <= ATEMPO_MAX:
                status = f"DÉBORDE de {d - l['slot']:.2f} s → proposer --atempo {l['n']}={need + 0.005:.3f}"
            else:
                status = (f"DÉBORDE de {d - l['slot']:.2f} s (atempo {need:.2f} > {ATEMPO_MAX}) "
                          "→ raccourcir le texte")
            problems.append(l["n"])
        elif d > l["end"] - l["start"]:
            status = f"ok (dépasse la fin SRT de {d - (l['end'] - l['start']):.2f} s, sans chevauchement)"
        rows.append((l, d, tempo, status))
    print(f"\n  {'n':>2} {'début':>6} {'durée':>6} {'place':>6} {'tempo':>6}  état")
    for l, d, tempo, st in rows:
        print(f"  {l['n']:>2} {l['start']:6.2f} {d:6.2f} {l['slot']:6.2f} {tempo:6.3f}  {st}")
    return lines, problems


def cmd_check(a):
    with tempfile.TemporaryDirectory() as td:
        _, problems = check(Path(a.voice_dir), parse_atempo(getattr(a, "atempo", None)), Path(td))
    if problems:
        print(f"\nRépliques à corriger : {problems}")


# ------------------------------------------------------------------ mixage
def loudnorm_pass1(inp_args, graph):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *inp_args, "-filter_complex",
                        graph + ",loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json[out]",
                        "-map", "[out]", "-f", "null", "-"], capture_output=True, text=True)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
    if not m:
        sys.exit(r.stderr[-2000:])
    return json.loads(m.group(0))


def cmd_mix(a):
    month = a.month
    video = OUT / f"liya_{month}.mp4"
    bed = OUT / "habillage.wav"
    for p in (video, bed):
        if not p.exists():
            sys.exit(f"manquant : {p} (lancez render.py / sound_design.py)")
    bed_gain = a.bed_gain

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        inputs = ["-i", str(video), "-i", str(bed)]
        if a.sans_voix:
            graph = (f"[1:a]volume={bed_gain}dB,atrim=0:{liya.DURATION},"
                     f"apad=whole_dur={liya.DURATION}")
            dst = OUT / "liya_final_sans_voix.mp4"
        else:
            lines, problems = check(Path(a.voice_dir), parse_atempo(a.atempo), td)
            if problems and not a.force:
                sys.exit(f"\nRépliques qui débordent : {problems}. Corrigez (--atempo n=x ou texte), "
                         "ou --force pour mixer quand même.")
            parts, labels = [], []
            for k, l in enumerate(lines):
                inputs += ["-i", str(td / f"{l['n']:02d}.wav")]
                ms = int(round(l["start"] * 1000))
                parts.append(f"[{k + 2}:a]adelay={ms}|{ms},apad=whole_dur={liya.DURATION}[v{k}]")
                labels.append(f"[v{k}]")
            graph = ";".join(parts) + ";" + "".join(labels) + \
                f"amix=inputs={len(labels)}:normalize=0,volume={a.voice_gain}dB,asplit=2[vo][sc];" \
                f"[1:a]volume={bed_gain}dB[b];" \
                "[b][sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=350[duck];" \
                f"[duck][vo]amix=inputs=2:normalize=0,atrim=0:{liya.DURATION}," \
                f"apad=whole_dur={liya.DURATION}"
            dst = OUT / "liya_final.mp4"

        if a.out:
            dst = Path(a.out)
        m = loudnorm_pass1(inputs, graph)
        full = (f"{graph},loudnorm=I=-16:TP=-1.5:LRA=11:measured_I={m['input_i']}"
                f":measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
                f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}"
                f":linear=true,aresample=48000[aout]")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", full,
                        "-map", "0:v", "-map", "[aout]", "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                        "-t", f"{liya.DURATION}", "-movflags", "+faststart", str(dst)], check=True)
    print(dst)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("voices")
    g = sp.add_parser("generate")
    g.add_argument("--voice", required=True)
    g.add_argument("--force", action="store_true")
    g.add_argument("--voice-dir", default=str(VOIX))
    c = sp.add_parser("check")
    c.add_argument("--voice-dir", default=str(VOIX))
    c.add_argument("--atempo", nargs="*", help="n=facteur (≤ 1,08), ex. 7=1.05")
    m = sp.add_parser("mix")
    m.add_argument("month")
    m.add_argument("--voice-dir", default=str(VOIX))
    m.add_argument("--atempo", nargs="*", help="n=facteur (≤ 1,08), ex. 7=1.05")
    m.add_argument("--bed-gain", type=float, default=-4.0, help="gain de l'habillage (dB)")
    m.add_argument("--voice-gain", type=float, default=0.0, help="gain de la voix (dB)")
    m.add_argument("--sans-voix", action="store_true")
    m.add_argument("--force", action="store_true")
    m.add_argument("--out", help="fichier de sortie (défaut : out/liya_final.mp4)")
    a = ap.parse_args()
    {"voices": cmd_voices, "generate": cmd_generate, "check": cmd_check, "mix": cmd_mix}[a.cmd](a)


if __name__ == "__main__":
    main()
