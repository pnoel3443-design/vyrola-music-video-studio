"""Scenario generation tests — deterministic plan, re-roll, timed lyrics."""
from __future__ import annotations

import pytest

from mmv.vyrola.scenario import build_scenario, parse_timed_lyrics, regenerate_scene

ANALYSIS = {
    "tempo_bpm": 120.0,
    "emotion": {"valence": 0.62, "arousal": 0.55, "mood_en": "euphoric", "mood_fr": "exalté"},
    "duration_seconds": 30.0,
    "sections": [
        {"index": 0, "start_second": 0.0, "end_second": 10.0, "energy": 0.2, "energy_label": "low",
         "valence": 0.5, "arousal": 0.3, "mood_en": "serene", "mood_fr": "serein"},
        {"index": 1, "start_second": 10.0, "end_second": 18.0, "energy": 0.5, "energy_label": "mid",
         "valence": 0.6, "arousal": 0.5, "mood_en": "euphoric", "mood_fr": "exalté"},
        {"index": 2, "start_second": 18.0, "end_second": 26.0, "energy": 0.95, "energy_label": "peak",
         "valence": 0.8, "arousal": 0.9, "mood_en": "euphoric", "mood_fr": "exalté"},
        {"index": 3, "start_second": 26.0, "end_second": 30.0, "energy": 0.25, "energy_label": "low",
         "valence": 0.5, "arousal": 0.3, "mood_en": "melancholic", "mood_fr": "mélancolique"},
    ],
}

SINGER = {"name": "Nova Lane", "appearance": "silver-blue eyes, long dark hair",
          "identity_notes": "scar above left eyebrow", "voice": {"timbre": "mezzo", "range": "A3-E5"}}


def test_parse_timed_lyrics():
    lines = parse_timed_lyrics("[00:12.50] first line\nplain line\n[01:02] third")
    assert lines[0] == {"t": 12.5, "text": "first line"}
    assert lines[1] == {"t": None, "text": "plain line"}
    assert lines[2]["t"] == 62.0
    assert parse_timed_lyrics("") == []


def test_build_scenario_covers_the_song():
    scenario = build_scenario(ANALYSIS, singer=SINGER, title="Neon Sky", seed=7,
                              target_scene_seconds=8.0)
    scenes = scenario["scenes"]
    assert scenes
    assert scenes[0]["start_second"] == 0.0
    assert scenes[-1]["end_second"] == pytest.approx(30.0, abs=0.01)
    # Scenes are contiguous and ordered.
    for a, b in zip(scenes, scenes[1:]):
        assert a["end_second"] == pytest.approx(b["start_second"], abs=0.01)
    roles = [scene["role_en"] for scene in scenes]
    assert roles[0] == "opening" and roles[-1] == "outro"
    assert "climax" in roles
    for scene in scenes:
        assert "Nova Lane" in scene["prompt"]          # identity anchor in every scene
        assert "silver-blue eyes" in scene["prompt"]
        assert scene["shot_scale"] and scene["camera"] and scene["action"]
    assert scenario["generator"] == "deterministic"


def test_build_scenario_is_deterministic_per_seed():
    first = build_scenario(ANALYSIS, seed=7)
    second = build_scenario(ANALYSIS, seed=7)
    third = build_scenario(ANALYSIS, seed=99)
    assert [s["camera"] for s in first["scenes"]] == [s["camera"] for s in second["scenes"]]
    assert [s["camera"] for s in first["scenes"]] != [s["camera"] for s in third["scenes"]]


def test_regenerate_scene_only_touches_one_scene():
    scenario = build_scenario(ANALYSIS, seed=7)
    before = [dict(scene) for scene in scenario["scenes"]]
    regenerate_scene(scenario, 1, seed=555)
    for index, scene in enumerate(scenario["scenes"]):
        if index == 1:
            assert scene.get("regenerated") is True
        else:
            assert scene == before[index]


def test_lyric_extracts_attach_by_time():
    analysis = {**ANALYSIS, "lyrics_timed": [{"t": 2.0, "text": "hello"}, {"t": 25.0, "text": "chorus"}]}
    scenario = build_scenario(analysis, seed=1, target_scene_seconds=8.0)
    all_excerpts = " ".join(scene["lyrics_excerpt"] for scene in scenario["scenes"])
    assert "hello" in all_excerpts and "chorus" in all_excerpts


def test_ollama_enrichment_falls_back_gracefully():
    class Boom:
        def generate(self, *args, **kwargs):
            raise ValueError("offline")

    scenario = build_scenario(ANALYSIS, ollama_client=Boom(), ollama_model="llama3.2:3b")
    assert scenario["generator"] == "deterministic"

    class Fake:
        def generate(self, model, prompt, system=None):
            return "A neon-lit odyssey through the city night."

    scenario = build_scenario(ANALYSIS, ollama_client=Fake(), ollama_model="llama3.2:3b")
    assert scenario["generator"] == "ollama:llama3.2:3b"
    assert "neon-lit odyssey" in scenario["synopsis"]


def test_empty_analysis_rejected():
    with pytest.raises(ValueError):
        build_scenario({"sections": []})


def test_song_ending_on_its_peak_closes_on_the_climax():
    loud_finish = {**ANALYSIS, "sections": [
        {"index": 0, "start_second": 0.0, "end_second": 10.0, "energy": 0.2, "energy_label": "low",
         "valence": 0.5, "arousal": 0.3, "mood_en": "serene", "mood_fr": "serein"},
        {"index": 1, "start_second": 10.0, "end_second": 30.0, "energy": 0.95, "energy_label": "peak",
         "valence": 0.8, "arousal": 0.9, "mood_en": "euphoric", "mood_fr": "exalté"},
    ]}
    scenario = build_scenario(loud_finish, seed=1)
    assert scenario["scenes"][-1]["role_en"] == "climax"
