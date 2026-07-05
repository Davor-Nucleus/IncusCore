# 🎬 Video Toolkit

[![Licence MIT](https://img.shields.io/badge/Licence-MIT-green.svg)](LICENSE)

Suite de scripts Python pour traiter automatiquement vos vidéos : transcription, normalisation audio et découpe automatique des silences/répétitions.

---

## Installation

### Dépendances Python

```bash
pip install -r requirements.txt
```

### ffmpeg

**ffmpeg** doit être installé sur le système :

```bash
# Ubuntu / Debian
sudo apt install ffmpeg

# macOS
brew install ffmpeg

# Windows → https://ffmpeg.org/download.html
# Placer ffmpeg.exe dans C:\ffmpeg\bin\ ou l'ajouter au PATH
```

---

## 1. `video_transcribe.py` — Transcription avec Whisper Turbo

Transcrit une vidéo en texte et sous-titres via le modèle `turbo` d'OpenAI Whisper (le plus rapide, quasi aussi précis que `large`).

### Dépendances du script

Les dépendances sont listées dans `requirements.txt` et s'installent avec :

```bash
pip install -r requirements.txt
```

### Fonctionnement

1. Extrait l'audio en WAV mono 16 kHz (format optimal pour Whisper)
2. Transcrit avec le modèle `turbo`
3. Génère les fichiers de sortie dans le dossier `subtitle/` (créé automatiquement)
4. Supprime le fichier audio temporaire

### Formats de sortie

| Format | Description |
|--------|-------------|
| `.txt` | Texte brut |
| `.srt` | Sous-titres horodatés (VLC, Premiere, DaVinci…) |
| `.vtt` | Sous-titres WebVTT (web / HTML5) |

### Utilisation

```bash
# Transcription simple — génère .txt et .srt dans subtitle/
python video_transcribe.py ma_video.mp4

# Forcer la langue française
python video_transcribe.py ma_video.mp4 -l fr

# Générer tous les formats
python video_transcribe.py ma_video.mp4 -f txt srt vtt

# Traduire en anglais et choisir le dossier de sortie (subtitle/ sera créé dedans)
python video_transcribe.py ma_video.mp4 -t translate -o ./resultats

# Limiter à 5 mots maximum par sous-titre
python video_transcribe.py ma_video.mp4 -w 5

# Supprimer la ponctuation du texte de sortie
python video_transcribe.py ma_video.mp4 -p
```

### Options

| Option | Défaut | Description |
|--------|--------|-------------|
| `-l fr` | auto | Langue forcée (sinon détection automatique) |
| `-t translate` | transcribe | Traduit en anglais au lieu de transcrire |
| `-f txt srt vtt` | `txt srt` | Formats de sortie |
| `-o ./dossier` | même dossier | Dossier de destination (les sous-titres vont dans `subtitle/`) |
| `-w 5` | — | Nombre max de mots par sous-titre |
| `-p` | — | Supprime la ponctuation (`.?!:,`) du texte de sortie |

---

## 2. `normalize_audio.py` — Normalisation du son

Normalise le volume d'une vidéo selon le standard **EBU R128** (loudnorm) en deux passes pour une précision maximale. La vidéo est copiée sans ré-encodage — seul l'audio est retraité.

### Utilisation

```bash
# Normalisation par défaut — génère parole_norm.mp4
python normalize_audio.py parole.mp4

# Fichier de sortie personnalisé
python normalize_audio.py parole.mp4 -o resultat_final.mp4
```

### Cibles selon la plateforme

```bash
python normalize_audio.py video.mp4 -i -14   # YouTube / Spotify / Apple Podcasts
python normalize_audio.py video.mp4 -i -16   # Podcast (défaut)
python normalize_audio.py video.mp4 -i -23   # Broadcast TV — EBU R128 strict
```

### Options

| Option | Défaut | Description |
|--------|--------|-------------|
| `-i` | `-16.0` | Loudness cible en LUFS |
| `--tp` | `-1.5` | True peak maximum en dBTP |
| `--lra` | `11.0` | Loudness range cible en LU |
| `--one-pass` | — | Une seule passe (plus rapide, moins précis) |
| `-o` | `<video>_norm.mp4` | Fichier de sortie |

---

## 3. `cut_video.py` — Découpe automatique

Supprime automatiquement les silences, mots de remplissage (*euh*, *ah*, *donc*…) et les répétitions d'une vidéo à partir de son fichier SRT.

### Fonctionnement

1. Lit le fichier SRT et extrait les segments parlés
2. Supprime les fillers et les répétitions (similarité configurable)
3. Fusionne les segments proches pour éviter les micro-coupures
4. Recolle la vidéo avec ffmpeg

### Utilisation

```bash
# Découpe standard — génère parole_cut.mp4
python cut_video.py parole.mp4 parole.srt

# Fichier de sortie personnalisé
python cut_video.py parole.mp4 parole.srt -o resultat.mp4

# Moins strict sur les répétitions (0.70) ou très strict (0.95)
python cut_video.py parole.mp4 parole.srt -t 0.70

# Supprimer uniquement les silences, sans toucher aux répétitions
python cut_video.py parole.mp4 parole.srt --no-dedup

# Qualité vidéo maximale (fichier plus lourd)
python cut_video.py parole.mp4 parole.srt --crf 18

# forcer le cpu
pyhton cut_video.py parole.mp4 parole.srt --cpu
```

### Options

| Option | Défaut | Description |
|--------|--------|-------------|
| `-t` | `0.85` | Seuil de similarité pour détecter les répétitions (0–1) |
| `-g` | `0.3` | Écart max en secondes entre deux segments à fusionner |
| `-p` | `0.05` | Marge en secondes ajoutée autour de chaque segment |
| `--crf` | `23` | Qualité vidéo ffmpeg (`18` = max, `28` = léger) |
| `--no-dedup` | — | Désactive la suppression des répétitions |
| `-o` | `<video>_cut.mp4` | Fichier de sortie |

---

## Workflow typique

```bash
# 1. Transcrire la vidéo
python video_transcribe.py interview.mp4 -l fr -f srt

# 2. Découper les silences et répétitions
python cut_video.py interview.mp4 interview.srt -t 0.75 -o interview_cut.mp4

# 3. Normaliser le son de la vidéo finale
python normalize_audio.py interview_cut.mp4 -i -14 -o interview_final.mp4
```