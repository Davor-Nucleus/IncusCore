#!/usr/bin/env python3
"""
Normalise le son d'une vidéo avec ffmpeg (loudnorm EBU R128).
Usage : python normalize_audio.py <video> [options]
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def find_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        return ffmpeg
    for p in [
        r"C:\ffmpeg\bin\ffmpeg.exe",
        r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
        r"C:\Program Files (x86)\ffmpeg\bin\ffmpeg.exe",
    ]:
        if Path(p).exists():
            return p
    print("❌ ffmpeg introuvable. Ajoutez-le au PATH ou installez-le dans C:\\ffmpeg\\bin\\")
    sys.exit(1)


def find_ffprobe() -> str:
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        return ffprobe
    # Même dossier que ffmpeg
    ffmpeg = find_ffmpeg()
    candidate = str(Path(ffmpeg).parent / "ffprobe.exe")
    if Path(candidate).exists():
        return candidate
    candidate2 = str(Path(ffmpeg).parent / "ffprobe")
    if Path(candidate2).exists():
        return candidate2
    print("⚠️  ffprobe introuvable, analyse de loudness ignorée.")
    return None


# ─── Analyse loudness (passe 1) ───────────────────────────────────────────────

def analyse_loudness(ffmpeg: str, video_path: Path, target_i: float) -> dict:
    """
    Passe 1 : mesure le loudness réel de la vidéo.
    Retourne les paramètres mesurés pour la passe 2.
    """
    print("🔍 Analyse du loudness (passe 1)…")
    cmd = [
        ffmpeg, "-y",
        "-i", str(video_path),
        "-af", f"loudnorm=I={target_i}:TP=-1.5:LRA=11:print_format=json",
        "-vn",
        "-f", "null",
        "-",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    # Les stats loudnorm sont dans stderr
    stderr = result.stderr

    # Extraction du bloc JSON dans stderr
    match = re.search(r"\{[^{}]+\}", stderr, re.DOTALL)
    if not match:
        print("⚠️  Impossible de parser les stats loudnorm, normalisation simple utilisée.")
        return None

    try:
        stats = json.loads(match.group())
        print(f"   Loudness mesuré     : {stats.get('input_i', '?')} LUFS")
        print(f"   True peak mesuré    : {stats.get('input_tp', '?')} dBTP")
        print(f"   LRA mesuré          : {stats.get('input_lra', '?')} LU")
        return stats
    except json.JSONDecodeError:
        print("⚠️  Erreur JSON, normalisation simple utilisée.")
        return None


# ─── Encodage (passe 2) ───────────────────────────────────────────────────────

def normalize(
    video_path: Path,
    out_path: Path,
    target_i: float = -16.0,
    target_tp: float = -1.5,
    target_lra: float = 11.0,
    two_pass: bool = True,
    crf: int = 18,
) -> None:
    ffmpeg = find_ffmpeg()

    if two_pass:
        stats = analyse_loudness(ffmpeg, video_path, target_i)
    else:
        stats = None

    if stats:
        # Passe 2 : normalisation précise avec les mesures réelles
        af = (
            f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}"
            f":measured_I={stats['input_i']}"
            f":measured_TP={stats['input_tp']}"
            f":measured_LRA={stats['input_lra']}"
            f":measured_thresh={stats['input_thresh']}"
            f":offset={stats['target_offset']}"
            f":linear=true:print_format=summary"
        )
        print("\n🎚️  Normalisation EBU R128 deux passes…")
    else:
        # Passe unique (moins précise mais robuste)
        af = f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:linear=true"
        print("\n🎚️  Normalisation EBU R128 une passe…")

    cmd = [
        ffmpeg, "-y",
        "-i", str(video_path),
        "-af", af,
        "-c:v", "copy",      # vidéo copiée sans ré-encodage (rapide)
        "-c:a", "aac",
        "-b:a", "192k",
        str(out_path),
    ]

    print(f"   Cible loudness : {target_i} LUFS  |  True peak : {target_tp} dBTP  |  LRA : {target_lra} LU")
    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        print("❌ Erreur ffmpeg :")
        print(result.stderr[-3000:])
        sys.exit(1)

    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(f"✅ Vidéo exportée : {out_path}  ({size_mb:.1f} Mo)")


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Normalise le son d'une vidéo (EBU R128 / loudnorm)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("video", help="Vidéo source")
    parser.add_argument("-o", "--output",  default=None,
                        help="Fichier de sortie (défaut : <video>_norm.mp4)")
    parser.add_argument("-i", "--target-i",   type=float, default=-16.0,
                        help="Loudness cible en LUFS (YouTube=-14, podcast=-16, broadcast=-23)")
    parser.add_argument("--tp",  type=float, default=-1.5,
                        help="True peak max en dBTP")
    parser.add_argument("--lra", type=float, default=11.0,
                        help="Loudness range cible en LU")
    parser.add_argument("--one-pass", action="store_true",
                        help="Normalisation en une seule passe (plus rapide, moins précise)")
    parser.add_argument("--crf", type=int, default=18,
                        help="Qualité vidéo si ré-encodage nécessaire")
    args = parser.parse_args()

    video_path = Path(args.video).resolve()
    if not video_path.exists():
        print(f"❌ Fichier introuvable : {video_path}")
        sys.exit(1)

    out_path = Path(args.output).resolve() if args.output else \
               video_path.parent / (video_path.stem + "_norm.mp4")

    print(f"🎬 Source  : {video_path.name}")
    print(f"💾 Sortie  : {out_path.name}")

    normalize(
        video_path=video_path,
        out_path=out_path,
        target_i=args.target_i,
        target_tp=args.tp,
        target_lra=args.lra,
        two_pass=not args.one_pass,
        crf=args.crf,
    )

    print("\n🎉 Terminé !")


if __name__ == "__main__":
    main()