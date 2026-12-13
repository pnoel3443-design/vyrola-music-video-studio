"""Phase-2 feature tests — cast bridge, scene editing, concert mode, engine selection, Ollama /v1."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from mmv.vyrola.concert import DEFAULT_CHRISTMAS_CONCERT, build_concert_scenario
from mmv.vyrola.engine_select import STATUS_LABELS, select_engines
from mmv.vyrola.scenario import build_scenario, edit_scene, swap_scene_staging
from vyrola_fixtures import write_test_song
from webapp.mondo_web import create_app

import pytest


def _analysis():
    return {
        "tempo_bpm": 100.0,
        "duration_seconds": 30.0,
        "beats": 50,
        "downbeats": 12,
        "emotion": {"energy": 0.6, "valence": 0.6, "arousal": 0.5, "mood_en": "warm", "mood_fr": "chaleureux"},
        "sections": [
            {"index": 0, "start_second": 0, "end_second": 15, "energy": 0.3, "energy_label": "low",
             "valence": 0.5, "arousal": 0.3, "mood_en": "serene", "mood_fr": "serein"},
            {"index": 1, "start_second": 15, "end_second": 30, "energy": 0.9, "energy_label": "peak",
             "valence": 0.8, "arousal": 0.9, "mood_en": "euphoric", "mood_fr": "exalté"},
        ],
        "lyrics_timed": [{"t": 1.0, "text": "hello"}, {"t": 2.0, "text": "world"}],
    }


def _scenario():
    return build_scenario(_analysis(), target_scene_seconds=6.0, title="T", seed=7)


# ---------------------------------------------------------------- scene editing
def test_scene_fields_cover_brief():
    scenario = _scenario()
    required = ("number", "start_second", "end_second", "duration", "characters", "decor",
                "action", "emotion", "shot_scale", "camera", "prompt", "state", "generation_state")
    for scene in scenario["scenes"]:
        for key in required:
            assert key in scene, f"scene {scene['index']} misses {key}"
        assert scene["duration"] == scene["end_second"] - scene["start_second"]
        assert scene["generation_state"] == "not_generated"


def test_edit_scene_prompt_verbatim_vs_fields():
    scenario = _scenario()
    edited = edit_scene(scenario, 0, prompt="A custom prompt kept exactly.")
    assert edited["scenes"][0]["prompt"] == "A custom prompt kept exactly."
    assert edited["scenes"][0]["prompt_edited"] is True
    assert edited["scenes"][0]["state"] == "edited"

    field_edited = edit_scene(_scenario(), 0, action="the singer walks through snow")
    scene = field_edited["scenes"][0]
    assert "walks through snow" in scene["action"] or "walks through snow" in scene["prompt"]
    assert scene.get("prompt_edited") is not True


def test_swap_staging_keeps_time_slots():
    scenario = _scenario()
    before = [(s["start_second"], s["end_second"]) for s in scenario["scenes"]]
    camera_0, camera_1 = scenario["scenes"][0]["camera"], scenario["scenes"][1]["camera"]
    prompt_0, prompt_1 = scenario["scenes"][0]["prompt"], scenario["scenes"][1]["prompt"]
    moved = swap_scene_staging(scenario, 0, 1)
    after = [(s["start_second"], s["end_second"]) for s in moved["scenes"]]
    assert before == after, "time slots stay music-anchored"
    assert moved["scenes"][0]["camera"] == camera_1 and moved["scenes"][1]["camera"] == camera_0
    assert moved["scenes"][0]["prompt"] == prompt_1 and moved["scenes"][1]["prompt"] == prompt_0
    assert moved["scenes"][0]["state"] == "edited"
    with pytest.raises(ValueError):
        swap_scene_staging(_scenario(), 0, -1)
    with pytest.raises(ValueError):
        swap_scene_staging(_scenario(), 0, 99)


# ---------------------------------------------------------------- concert mode
def test_christmas_concert_requirements():
    scenario = build_concert_scenario(_analysis(), singer={"name": "Aurora Belle", "appearance": "elegant"},
                                      concert=DEFAULT_CHRISTMAS_CONCERT, target_scene_seconds=5.0)
    assert scenario["mode"] == "concert"
    assert scenario["render_required"] is False
    setup = scenario["concert_setup"]
    assert setup["orchestra"]["violins"] > 0 and setup["orchestra"]["cellos"] > 0
    assert "theatre" in setup["venue"]
    assert all(sc["prompt"] for sc in scenario["scenes"])
    # shot alternation: several distinct camera families must appear
    assert len(scenario["camera_families_used"]) >= 3


def test_concert_shot_families_cover_the_stage():
    scenario = build_concert_scenario(_analysis(), singer={"name": "Aurora Belle", "appearance": "elegant"},
                                      target_scene_seconds=3.0)   # many scenes
    families = set(scenario["camera_families_used"])
    assert {"singer", "orchestra"}.issubset(families)
    assert len(families) >= 5, f"expected camera alternation, got {families}"


# ---------------------------------------------------------------- engine selection
def test_engine_statuses_use_the_seven_labels():
    report = {"platform": "Darwin", "architecture": "arm64", "ram_gb": 16.0,
              "gpu": {"apple_silicon": True, "mps_available": True},
              "ffmpeg": {"ok": True}, "ollama": {"available": True, "models": ["llama3.2:3b"]},
              "comfyui": {"reachable": False}}
    result = select_engines(report, installed_models={"ollama": ["llama3.2:3b"]})
    assert set(result["status_labels"]) == set(STATUS_LABELS)
    statuses = {engine["status"] for engine in result["engines"]}
    assert statuses <= set(STATUS_LABELS)
    assert result["mode"] == "scenario_only"      # no video engine reachable
    h3 = [e for e in result["engines"] if "H3" in e["engine"]][0]
    assert h3["status"] == "not_recommended"      # 16 GB rule
    paid = [e for e in result["engines"] if e["status"] == "paid_external"][0]
    assert "key" in paid["reason"].lower()


def test_engine_big_machine_video_mode():
    report = {"platform": "win32", "architecture": "AMD64", "ram_gb": 64.0,
              "gpu": {"nvidia_gpus": [{"vram_gb": 48}]}, "ffmpeg": {"ok": True},
              "ollama": {"available": False}, "comfyui": {"reachable": True}}
    result = select_engines(report, installed_models={"comfy_video": ["wan_ti2v_13b.safetensors"]})
    assert result["mode"] == "video"


# ---------------------------------------------------------------- cast bridge
def test_cast_bridge_creates_actor_and_persists(tmp_path):
    import base64

    app = create_app(home=tmp_path, test_hosts=True)
    client = TestClient(app)
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
    created = client.post("/api/vyrola/singers", json={
        "id": "aurora-belle", "name": "Aurora Belle", "gender": "feminine",
        "appearance": "elegant singer", "identity_notes": "warm eyes",
        "voice": {"timbre": "mezzo"}})
    assert created.status_code == 200
    record = client.post("/api/vyrola/singers/aurora-belle/references",
                         files={"file": ("p.png", png, "image/png")}).json()
    assert record["references"] == ["p.png"]
    cast = client.post("/api/vyrola/singers/aurora-belle/cast").json()
    assert cast["action"] == "created"
    assert cast["selected_in"] == "video-form"
    actor_id = cast["actor"]["id"]
    # refresh: singers and actors both survive
    assert client.get("/api/vyrola/singers").json()["singers"]
    assert client.get(f"/api/actors/{actor_id}/reference").status_code == 200
    # second cast updates, never duplicates
    again = client.post("/api/vyrola/singers/aurora-belle/cast").json()
    assert again["action"] == "updated" and again["actor"]["id"] == actor_id
    # uncast removes the cast actor
    uncast = client.delete("/api/vyrola/singers/aurora-belle/cast").json()
    assert uncast["removed"] is True
    assert client.get(f"/api/actors/{actor_id}/reference").status_code >= 400


# ---------------------------------------------------------------- Ollama /v1
def test_ollama_v1_openai_compatible(monkeypatch):
    from mmv.vyrola import ollama

    calls = []

    def fake_post(path, body, timeout):
        calls.append((path, body))
        if path == "/v1/chat/completions":
            assert body["messages"][0]["content"]  # real prompt travels
            return {"choices": [{"message": {"content": "ENRICHED VIA V1"}}]}
        return {"models": [{"name": "llama3.2:3b"}]}

    monkeypatch.setattr(ollama, "_post", fake_post)
    result = ollama.generate("llama3.2:3b", "prompt")
    assert result == "ENRICHED VIA V1"
    assert calls[0][0] == "/v1/chat/completions"


def test_ollama_never_fakes_output(monkeypatch):
    from mmv.vyrola import ollama

    def fake_post(path, body, timeout):
        raise ValueError("Ollama call failed: connection refused")

    monkeypatch.setattr(ollama, "_post", fake_post)
    with pytest.raises(ValueError):
        ollama.generate("llama3.2:3b", "prompt")
