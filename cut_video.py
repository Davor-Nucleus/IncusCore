#!/usr/bin/env python3
"""
remove_silences.py
------------------
Retire les silences d'une vidéo et met à jour le fichier SRT correspondant.

Dépendances :
    pip install moviepy pydub srt

Utilisation :
    python remove_silences.py --video input.mp4 --srt input.srt \
                              --output_video output.mp4 --output_srt output.srt \
                              [--silence_thresh -50] [--min_silence_len 500] \
                              [--padding 100]

Arguments :
    --video           Fichier vidéo source
    --srt             Fichier SRT source
    --output_video    Fichier vidéo de sortie  (défaut: output_no_silence.mp4)
    --output_srt      Fichier SRT de sortie    (défaut: output_no_silence.srt)
    --silence_thresh  Seuil de silence en dBFS (défaut: -50)
    --min_silence_len Durée minimale du silence en ms à retirer (défaut: 500)
    --padding         Marge à garder autour des parties parlées, en ms (défaut: 100)
"""

import argparse
import datetime
import os
import sys

try:
    from moviepy.editor import VideoFileClip, concatenate_videoclips
except ImportError:
    sys.exit("❌  moviepy non trouvé.  Installe-le avec : pip install moviepy")

try:
    from pydub import AudioSegment
    from pydub.silence import detect_nonsilent
except ImportError:
    sys.exit("❌  pydub non trouvé.  Installe-le avec : pip install pydub")

try:
    import srt
except ImportError:
    sys.exit("❌  srt non trouvé.  Installe-le avec : pip install srt")


# ──────────────────────────────────────────────
# 1. Détection des segments non-silencieux
# ──────────────────────────────────────────────

def get_nonsilent_ranges(video_path: str,
                         silence_thresh: int,
                         min_silence_len: int,
                         padding: int) -> list[tuple[float, float]]:
    """
    Retourne une liste de (start_sec, end_sec) correspondant aux
    passages non-silencieux de la piste audio.
    """
    print("🔍  Analyse de l'audio…")

    # Extraire l'audio temporairement
    tmp_audio = "_tmp_audio.wav"
    clip = VideoFileClip(video_path)
    clip.audio.write_audiofile(tmp_audio, logger=None)
    clip.close()

    audio = AudioSegment.from_wav(tmp_audio)
    os.remove(tmp_audio)

    ranges_ms = detect_nonsilent(
        audio,
        min_silence_len=min_silence_len,
        silence_thresh=silence_thresh
    )

    # Ajouter du padding et convertir en secondes
    duration_ms = len(audio)
    result = []
    for start_ms, end_ms in ranges_ms:
        s = max(0, start_ms - padding)
        e = min(duration_ms, end_ms + padding)
        result.append((s / 1000.0, e / 1000.0))

    print(f"✅  {len(result)} segment(s) non-silencieux détectés.")
    return result


# ──────────────────────────────────────────────
# 2. Découpe et assemblage de la vidéo
# ──────────────────────────────────────────────

def cut_video(video_path: str,
              segments: list[tuple[float, float]],
              output_path: str) -> list[tuple[float, float]]:
    """
    Découpe la vidéo en gardant uniquement les segments non-silencieux,
    les assemble et écrit le fichier de sortie.

    Retourne la liste des (new_start, new_end) dans la vidéo finale,
    correspondant à chaque segment d'entrée.
    """
    print("✂️   Découpe de la vidéo…")
    clip = VideoFileClip(video_path)

    new_ranges = []  # (new_start, new_end) dans la vidéo finale
    subclips = []
    cursor = 0.0

    for start, end in segments:
        duration = end - start
        sub = clip.subclip(start, end)
        subclips.append(sub)
        new_ranges.append((cursor, cursor + duration))
        cursor += duration

    final = concatenate_videoclips(subclips)
    print(f"💾  Écriture de la vidéo → {output_path}")
    final.write_videofile(output_path, logger=None)
    final.close()
    clip.close()

    return new_ranges


# ──────────────────────────────────────────────
# 3. Mise à jour du fichier SRT
# ──────────────────────────────────────────────

def ms(td: datetime.timedelta) -> float:
    """Convertit un timedelta en secondes (float)."""
    return td.total_seconds()


def update_srt(srt_path: str,
               original_segments: list[tuple[float, float]],
               new_segments: list[tuple[float, float]],
               output_path: str) -> None:
    """
    Relit le SRT, remet à zéro les timecodes en fonction du mapping
    original → nouveau, et supprime les sous-titres hors des segments gardés.
    """
    print("📝  Mise à jour du fichier SRT…")

    with open(srt_path, encoding="utf-8") as f:
        subtitles = list(srt.parse(f.read()))

    def remap_time(t_sec: float) -> float | None:
        """
        Retourne le nouveau timecode (en secondes) pour t_sec,
        ou None si t_sec tombe dans un silence supprimé.
        """
        for (orig_s, orig_e), (new_s, _) in zip(original_segments, new_segments):
            if orig_s <= t_sec <= orig_e:
                return new_s + (t_sec - orig_s)
        return None

    kept = []
    index = 1
    for sub in subtitles:
        sub_start = ms(sub.start)
        sub_end   = ms(sub.end)

        new_start = remap_time(sub_start)
        new_end   = remap_time(sub_end)

        if new_start is None or new_end is None:
            continue  # sous-titre dans un silence → supprimé

        sub.start = datetime.timedelta(seconds=new_start)
        sub.end   = datetime.timedelta(seconds=new_end)
        sub.index = index
        kept.append(sub)
        index += 1

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(srt.compose(kept))

    print(f"✅  {len(kept)}/{len(subtitles)} sous-titres conservés → {output_path}")


# ──────────────────────────────────────────────
# 4. Point d'entrée
# ──────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Retire les silences d'une vidéo et met à jour le SRT."
    )
    parser.add_argument("--video",          required=True,  help="Vidéo source")
    parser.add_argument("--srt",            required=True,  help="Fichier SRT source")
    parser.add_argument("--output_video",   default="output_no_silence.mp4")
    parser.add_argument("--output_srt",     default="output_no_silence.srt")
    parser.add_argument("--silence_thresh", type=int, default=-50,
                        help="Seuil de silence en dBFS (défaut : -50)")
    parser.add_argument("--min_silence_len", type=int, default=500,
                        help="Durée min. du silence à couper, en ms (défaut : 500)")
    parser.add_argument("--padding",        type=int, default=100,
                        help="Marge à garder autour des passages parlés, en ms (défaut : 100)")
    args = parser.parse_args()

    # Vérifications de base
    for path in (args.video, args.srt):
        if not os.path.isfile(path):
            sys.exit(f"❌  Fichier introuvable : {path}")

    # Pipeline
    original_segments = get_nonsilent_ranges(
        args.video,
        silence_thresh=args.silence_thresh,
        min_silence_len=args.min_silence_len,
        padding=args.padding
    )

    if not original_segments:
        sys.exit("⚠️  Aucun segment non-silencieux trouvé. Vérifie le seuil (--silence_thresh).")

    new_segments = cut_video(args.video, original_segments, args.output_video)

    update_srt(args.srt, original_segments, new_segments, args.output_srt)

    print("\n🎉  Terminé !")
    print(f"   Vidéo  : {args.output_video}")
    print(f"   SRT    : {args.output_srt}")


if __name__ == "__main__":
    main()