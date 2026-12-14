"""Real emotion-analysis tests on synthesized audio (no network, no models)."""
from __future__ import annotations

import numpy as np
import pytest

from mmv.vyrola.emotion import _signal_features, _valence_arousal, analyze_song, lyric_sentiment
from vyrola_fixtures import write_test_song


def test_analyze_song_returns_full_real_analysis(tmp_path):
    song = write_test_song(tmp_path / "beat.wav", seconds=6.0, bpm=120.0)
    result = analyze_song(song)

    assert result["duration_seconds"] == pytest.approx(6.0, abs=0.2)
    assert result["beats"] >= 8                      # 120 BPM over 6 s -> ~12 beats
    assert result["sections"]                        # structural sections exist
    assert 60 < result["tempo_bpm"] < 220            # plausible tempo estimate
    emotion = result["emotion"]
    assert 0.0 <= emotion["valence"] <= 1.0
    assert 0.0 <= emotion["arousal"] <= 1.0
    assert emotion["mood_en"] and emotion["mood_fr"]
    features = result["features"]
    assert features["key"] in {"C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"}
    assert features["mode"] in {"major", "minor"}
    for section in result["sections"]:
        assert section["end_second"] > section["start_second"]
        assert section["mood_en"] and section["mood_fr"]


def test_analyze_song_rejects_bad_input(tmp_path):
    with pytest.raises(ValueError):
        analyze_song(tmp_path / "missing.wav")
    bad = tmp_path / "bad.txt"
    bad.write_text("not audio")
    with pytest.raises(ValueError):
        analyze_song(bad)


def test_signal_features_are_deterministic(tmp_path):
    song = write_test_song(tmp_path / "beat.wav", seconds=4.0)
    first = _signal_features(song)
    second = _signal_features(song)
    assert first["tempo_bpm"] == second["tempo_bpm"]
    assert first["key"] == second["key"]


def test_valence_arousal_mapping_bounds():
    features = {"tempo_bpm": 200.0, "rms_mean": 0.3, "onset_rate": 9.0,
                "mode": "minor", "brightness_hz": 800.0}
    valence, arousal = _valence_arousal(features)
    assert 0.0 <= valence <= 1.0 and arousal == 1.0
    calm = {"tempo_bpm": 60.0, "rms_mean": 0.01, "onset_rate": 0.5,
            "mode": "major", "brightness_hz": 1200.0}
    valence2, arousal2 = _valence_arousal(calm)
    assert arousal2 < arousal


def test_lyric_sentiment_bilingual():
    assert lyric_sentiment("love shine beautiful")["label"] == "positive"
    assert lyric_sentiment("pain tears broken")["label"] == "negative"
    assert lyric_sentiment("amour joie soleil")["label"] == "positive"
    assert lyric_sentiment("perdu larmes douleur")["valence"] < 0
    neutral = lyric_sentiment("the of and table")
    assert neutral["label"] == "neutral" and neutral["matched_words"] == 0


def test_analyze_song_with_lyrics(tmp_path):
    song = write_test_song(tmp_path / "beat.wav", seconds=4.0)
    result = analyze_song(song, lyrics="we dance in the light of love")
    assert result["lyrics_sentiment"]["label"] == "positive"
