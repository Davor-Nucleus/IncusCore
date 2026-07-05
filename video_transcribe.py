#!/usr/bin/env python3
"""
Speech-to-text d'une vidéo avec Whisper Turbo (openai-whisper)
Usage : python video_transcribe.py <fichier_video> [options]
"""

import argparse
import os
import re
import sys
import time
from pathlib import Path


def check_dependencies():
    """Vérifie et guide l'installation des dépendances."""
    missing = []
    try:
        import whisper
    except ImportError:
        missing.append("openai-whisper")
    try:
        import ffmpeg
    except ImportError:
        missing.append("ffmpeg-python")

    if missing:
        print("❌ Dépendances manquantes. Installez-les avec :")
        print(f"   pip install {' '.join(missing)}")
        print("\nAssurez-vous aussi que ffmpeg est installé sur votre système :")
        print("   Ubuntu/Debian : sudo apt install ffmpeg")
        print("   macOS         : brew install ffmpeg")
        print("   Windows       : https://ffmpeg.org/download.html")
        sys.exit(1)


def extract_audio(video_path: Path, audio_path: Path) -> None:
    """Extrait la piste audio d'une vidéo via ffmpeg."""
    import ffmpeg

    print(f"🎬 Extraction de l'audio depuis : {video_path.name}")
    try:
        (
            ffmpeg
            .input(str(video_path))
            .output(
                str(audio_path),
                ac=1,          # mono
                ar=16000,      # 16 kHz requis par Whisper
                acodec="pcm_s16le",
                loglevel="error",
            )
            .overwrite_output()
            .run()
        )
        print(f"✅ Audio extrait : {audio_path.name}")
    except ffmpeg.Error as e:
        print(f"❌ Erreur ffmpeg : {e.stderr.decode() if e.stderr else e}")
        sys.exit(1)


def regroup_segments_by_words(segments: list, max_words: int) -> list:
    """Regroupe les segments pour avoir un nombre maximum de mots par sous-titre."""
    new_segments = []
    for seg in segments:
        if "words" not in seg:
            new_segments.append(seg)
            continue

        # Passe 1 : fusionner les tokens de continuation (sans espace initial) avec le mot précédent
        # Exemple : [" c'", "est"] → [" c'est"]
        merged = []
        for word_info in seg["words"]:
            if not word_info["word"].startswith(" ") and merged:
                last = merged[-1]
                merged[-1] = {
                    "start": last["start"],
                    "end": word_info["end"],
                    "word": last["word"] + word_info["word"],
                }
            else:
                merged.append(dict(word_info))

        # Passe 2 : découper en tranches de max_words
        for i in range(0, len(merged), max_words):
            chunk = merged[i:i + max_words]
            new_segments.append({
                "start": chunk[0]["start"],
                "end": chunk[-1]["end"],
                "text": "".join(w["word"] for w in chunk).strip()
            })
    return new_segments


def transcribe(audio_path: Path, language: str | None, task: str, max_words: int | None) -> dict:
    """Lance la transcription avec Whisper Turbo."""
    import whisper

    model_name = "turbo"
    print(f"\n🔄 Chargement du modèle Whisper « {model_name} »…")
    model = whisper.load_model(model_name)

    opts = dict(task=task, verbose=False)
    if language:
        opts["language"] = language
    if max_words:
        opts["word_timestamps"] = True

    print(f"🎙️  Transcription en cours (task={task}" +
          (f", langue={language}" if language else ", détection auto de la langue") +
          (f", max_mots={max_words}" if max_words else "") + ")…")
    t0 = time.time()
    result = model.transcribe(str(audio_path), **opts)
    elapsed = time.time() - t0
    print(f"✅ Transcription terminée en {elapsed:.1f}s")
    
    if max_words:
        result["segments"] = regroup_segments_by_words(result["segments"], max_words)
        
    return result


def remove_punctuation(result: dict) -> dict:
    """Supprime la ponctuation (.?!:,) du texte et des segments."""
    pattern = re.compile(r"[.?!:,]")
    result["text"] = pattern.sub("", result["text"])
    for seg in result["segments"]:
        seg["text"] = pattern.sub("", seg["text"])
    return result


def format_timestamp(seconds: float) -> str:
    """Convertit des secondes en HH:MM:SS,mmm (format SRT)."""
    ms = int((seconds % 1) * 1000)
    s = int(seconds) % 60
    m = int(seconds) // 60 % 60
    h = int(seconds) // 3600
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def save_txt(result: dict, out_path: Path) -> None:
    out_path.write_text(result["text"].strip(), encoding="utf-8")
    print(f"📄 Texte brut         → {out_path}")


def save_srt(result: dict, out_path: Path) -> None:
    lines = []
    for i, seg in enumerate(result["segments"], 1):
        lines.append(str(i))
        lines.append(f"{format_timestamp(seg['start'])} --> {format_timestamp(seg['end'])}")
        lines.append(seg["text"].strip())
        lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"🎞️  Sous-titres SRT    → {out_path}")


def save_vtt(result: dict, out_path: Path) -> None:
    lines = ["WEBVTT", ""]
    for seg in result["segments"]:
        start = format_timestamp(seg["start"]).replace(",", ".")
        end   = format_timestamp(seg["end"]).replace(",", ".")
        lines.append(f"{start} --> {end}")
        lines.append(seg["text"].strip())
        lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"🌐 Sous-titres WebVTT → {out_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Transcription vidéo avec Whisper Turbo",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("video", help="Chemin vers la vidéo d'entrée")
    parser.add_argument(
        "-l", "--language",
        default=None,
        help="Code langue (ex : fr, en, es…). Laissez vide pour détection automatique.",
    )
    parser.add_argument(
        "-t", "--task",
        choices=["transcribe", "translate"],
        default="transcribe",
        help="'transcribe' conserve la langue d'origine ; 'translate' traduit en anglais.",
    )
    parser.add_argument(
        "-f", "--formats",
        nargs="+",
        choices=["txt", "srt", "vtt"],
        default=["txt", "srt"],
        help="Formats de sortie souhaités.",
    )
    parser.add_argument(
        "-o", "--output-dir",
        default=None,
        help="Dossier de sortie (par défaut : même dossier que la vidéo). Les sous-titres sont placés dans un sous-dossier 'subtitle/'.",
    )
    parser.add_argument(
        "-w", "--max-words",
        type=int,
        default=None,
        help="Nombre maximum de mots par sous-titre.",
    )
    parser.add_argument(
        "-p", "--no-punctuation",
        action="store_true",
        default=False,
        help="Supprime la ponctuation (.?!:,) du texte de sortie.",
    )
    args = parser.parse_args()

    check_dependencies()

    video_path = Path(args.video).expanduser().resolve()
    if not video_path.exists():
        print(f"❌ Fichier introuvable : {video_path}")
        sys.exit(1)

    out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else video_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    # Dossier dédié aux sous-titres
    subtitle_dir = out_dir / "subtitle"
    subtitle_dir.mkdir(parents=True, exist_ok=True)

    stem = video_path.stem
    audio_path = out_dir / f"{stem}_audio.wav"

    # 1. Extraction audio
    extract_audio(video_path, audio_path)

    # 2. Transcription
    result = transcribe(audio_path, args.language, args.task, args.max_words)

    # 3. Suppression de la ponctuation (optionnel)
    if args.no_punctuation:
        result = remove_punctuation(result)

    # 4. Affichage de la langue détectée
    detected = result.get("language", "?")
    print(f"🌍 Langue détectée : {detected}")

    # 5. Sauvegarde des fichiers
    print(f"\n💾 Sauvegarde des résultats dans {subtitle_dir}…")
    savers = {"txt": save_txt, "srt": save_srt, "vtt": save_vtt}
    for fmt in args.formats:
        savers[fmt](result, subtitle_dir / f"{stem}.{fmt}")

    # 6. Nettoyage du WAV temporaire
    audio_path.unlink(missing_ok=True)

    print("\n🎉 Terminé !")


if __name__ == "__main__":
    main()