"""Music emotion analysis — a real signal layer on top of the Mondo analyzer.

Reuses :func:`mmv.engine.analyze.analyze` (librosa beat/downbeat/section engine)
and adds emotional descriptors computed from actual signal features:

- key / mode estimate via the Krumhansl-Schmuckler chroma profile correlation,
- brightness, dynamics, texture and onset density,
- a valence/arousal heuristic (documented as a heuristic, not a trained model),
- per-section emotional descriptors,
- optional lexicon-based lyric sentiment (English and French word lists).

Everything returned here is computed from the audio file that was passed in.
"""
from __future__ import annotations

from pathlib import Path

from ..engine.analyze import ScoreMap, analyze
from ..engine.grid import FPS

# Krumhansl-Kessler key profiles (Krumhansl & Kessler, 1982) — classic correlation method.
_MAJOR_PROFILE = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
_MINOR_PROFILE = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
_KEY_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# Small bilingual valence lexicon for heuristic lyric sentiment (valence in [-1, 1]).
_LYRIC_LEXICON = {
    # English
    "love": 0.9, "happy": 0.9, "joy": 0.9, "shine": 0.7, "light": 0.6, "dream": 0.6,
    "dance": 0.7, "free": 0.7, "smile": 0.8, "hope": 0.8, "beautiful": 0.8, "alive": 0.7,
    "together": 0.6, "sun": 0.7, "gold": 0.5, "fly": 0.6, "forever": 0.5, "strong": 0.5,
    "cry": -0.7, "pain": -0.8, "alone": -0.7, "dark": -0.5, "broken": -0.8, "lost": -0.6,
    "fear": -0.7, "goodbye": -0.6, "tears": -0.7, "hate": -0.9, "cold": -0.4, "rain": -0.3,
    "night": -0.2, "fall": -0.3, "shadow": -0.4, "gone": -0.5, "hurt": -0.7, "burn": -0.2,
    # French
    "amour": 0.9, "heureux": 0.9, "joie": 0.9, "lumière": 0.6, "lumiere": 0.6, "rêve": 0.6,
    "reve": 0.6, "danse": 0.7, "libre": 0.7, "sourire": 0.8, "espoir": 0.8, "beau": 0.7,
    "belle": 0.7, "vivant": 0.6, "ensemble": 0.6, "soleil": 0.7, "or": 0.5, "voler": 0.5,
    "toujours": 0.4, "fort": 0.5, "forte": 0.5, "pleurer": -0.7, "douleur": -0.8,
    "seul": -0.7, "seule": -0.7, "sombre": -0.5, "brisé": -0.8, "brise": -0.8, "perdu": -0.6,
    "peur": -0.7, "adieu": -0.6, "larmes": -0.7, "haine": -0.9, "froid": -0.4, "pluie": -0.3,
    "nuit": -0.2, "chute": -0.4, "ombre": -0.4, "parti": -0.4, "mal": -0.6, "brûle": -0.2,
    "brule": -0.2,
}

_MOODS = {  # (arousal high, valence high) -> (english, french)
    (1, 1): ("euphoric", "exalté"),
    (1, 0): ("intense", "intense"),
    (0, 1): ("serene", "serein"),
    (0, 0): ("melancholic", "mélancolique"),
}


def _signal_features(path: str | Path, sr: int = 22050) -> dict:
    """Extra signal features beyond the ScoreMap (real librosa computation)."""
    import librosa
    import numpy as np

    y, sr = librosa.load(str(path), sr=sr, mono=True)
    if y.size == 0:
        raise ValueError("The audio file contains no samples")

    rms = librosa.feature.rms(y=y)[0]
    centroid = librosa.feature.spectral_centroid(y=y, sr=sr)[0]
    zcr = librosa.feature.zero_crossing_rate(y)[0]
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr)

    onset_env = librosa.onset.onset_strength(y=y, sr=sr)
    try:
        tempo_fn = librosa.feature.rhythm.tempo
    except AttributeError:  # librosa < 0.10
        tempo_fn = librosa.beat.tempo
    tempo = float(np.atleast_1d(tempo_fn(onset_envelope=onset_env, sr=sr))[0])
    duration = len(y) / sr

    # Key/mode via Krumhansl-Schmuckler profile correlation.
    chroma_mean = chroma.mean(axis=1)
    best = (-2.0, "C", "major")
    for shift in range(12):
        rotated = np.roll(chroma_mean, -shift)
        for profile, mode in ((_MAJOR_PROFILE, "major"), (_MINOR_PROFILE, "minor")):
            r = float(np.corrcoef(rotated, np.asarray(profile))[0, 1])
            if r > best[0]:
                best = (r, _KEY_NAMES[shift], mode)

    return {
        "rms_mean": float(np.mean(rms)),
        "rms_std": float(np.std(rms)),
        "brightness_hz": float(np.mean(centroid)),
        "brightness_var": float(np.var(centroid)),
        "zero_crossing": float(np.mean(zcr)),
        "onset_rate": float(len(librosa.onset.onset_detect(onset_envelope=onset_env, sr=sr)) / max(duration, 1e-6)),
        "tempo_bpm": round(tempo, 2),
        "duration_seconds": round(duration, 3),
        "key": best[1],
        "mode": best[2],
        "key_confidence": round(max(best[0], 0.0), 3),
    }


def _valence_arousal(features: dict) -> tuple[float, float]:
    """Documented heuristic mapping signal features to valence/arousal in [0, 1].

    Not a trained affect model — a transparent, deterministic mapping:
    arousal rises with tempo, onset rate and loudness; valence rises with major
    mode, brightness and moderate tempos, and falls with dynamics-heavy, dark,
    fast material. Values are estimates for creative guidance only.
    """
    tempo = features["tempo_bpm"]
    arousal = (
        0.40 * min(tempo / 160.0, 1.0)
        + 0.30 * min(features["rms_mean"] / 0.15, 1.0)
        + 0.30 * min(features["onset_rate"] / 6.0, 1.0)
    )
    brightness = min(features["brightness_hz"] / 3500.0, 1.0)
    mode_bonus = 0.18 if features["mode"] == "major" else -0.10
    tempo_comfort = 1.0 - abs(tempo - 105.0) / 110.0  # peak valence near ~105 BPM
    valence = 0.45 * brightness + 0.35 * max(tempo_comfort, 0.0) + mode_bonus + 0.10
    return round(float(min(max(valence, 0.0), 1.0)), 3), round(float(min(max(arousal, 0.0), 1.0)), 3)


def _mood(valence: float, arousal: float) -> tuple[str, str]:
    return _MOODS[(1 if arousal >= 0.5 else 0, 1 if valence >= 0.5 else 0)]


def lyric_sentiment(text: str) -> dict:
    """Heuristic lexicon sentiment for lyric text (bilingual EN/FR). Returns counts and mean valence."""
    words = [w.strip(".,!?;:()[]\"'’“”").lower() for w in text.split()]
    hits = [(w, _LYRIC_LEXICON[w]) for w in words if w in _LYRIC_LEXICON]
    if not hits:
        return {"valence": 0.0, "label": "neutral", "label_fr": "neutre", "matched_words": 0, "words": []}
    mean = sum(v for _, v in hits) / len(hits)
    if mean >= 0.25:
        label, label_fr = "positive", "positif"
    elif mean <= -0.25:
        label, label_fr = "negative", "négatif"
    else:
        label, label_fr = "neutral", "neutre"
    return {"valence": round(mean, 3), "label": label, "label_fr": label_fr,
            "matched_words": len(hits), "words": [w for w, _ in hits[:20]]}


def _section_emotion(score: ScoreMap, features: dict) -> list[dict]:
    """Per-section emotional descriptors from section energy relative to the song."""
    moods = []
    energies = [s.energy for s in score.sections] or [0.5]
    mean_energy = sum(energies) / len(energies)
    base_valence = features.get("valence", 0.5)
    for section in score.sections:
        rel = section.energy - mean_energy
        valence = float(min(max(base_valence + rel * 0.35, 0.0), 1.0))
        arousal = float(min(max(features.get("arousal", 0.5) + rel * 0.55, 0.0), 1.0))
        mood_en, mood_fr = _mood(valence, arousal)
        moods.append({
            "index": section.index,
            "start_second": round(section.start_frame / FPS, 3),
            "end_second": round(section.end_frame / FPS, 3),
            "energy_label": section.label,
            "energy": round(section.energy, 3),
            "valence": round(valence, 3),
            "arousal": round(arousal, 3),
            "mood_en": mood_en,
            "mood_fr": mood_fr,
        })
    return moods


def analyze_song(path: str | Path, *, lyrics: str | None = None, beats_per_bar: int = 4) -> dict:
    """Full Vyrola analysis of a song: Mondo ScoreMap + emotion layer.

    Returns a JSON-safe dict. Raises ValueError for unreadable audio.
    """
    path = Path(path)
    if not path.is_file():
        raise ValueError("Audio file not found")
    if path.suffix.lower() not in (".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac"):
        raise ValueError("Unsupported audio format — use MP3 or WAV")

    score = analyze(str(path), beats_per_bar=beats_per_bar)
    features = _signal_features(path)
    valence, arousal = _valence_arousal(features)
    features["valence"] = valence
    features["arousal"] = arousal
    mood_en, mood_fr = _mood(valence, arousal)

    result = {
        "source": path.name,
        "duration_seconds": round(score.duration_seconds, 3),
        "tempo_bpm": score.tempo_bpm,
        "beats_per_bar": score.beats_per_bar,
        "beats": len(score.beat_frames),
        "downbeats": len(score.downbeat_frames),
        "beat_frames": score.beat_frames,
        "downbeat_frames": score.downbeat_frames,
        "sections": _section_emotion(score, features),
        "features": {k: round(v, 3) if isinstance(v, float) else v for k, v in features.items()},
        "emotion": {
            "valence": valence,
            "arousal": arousal,
            "mood_en": mood_en,
            "mood_fr": mood_fr,
            "energy": round(sum(s.energy for s in score.sections) / max(len(score.sections), 1), 3),
        },
    }
    if lyrics:
        result["lyrics_sentiment"] = lyric_sentiment(lyrics)
    return result
