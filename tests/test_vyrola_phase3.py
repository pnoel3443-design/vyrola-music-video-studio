"""Phase-3 tests — Magic Safety, Magic Project, Magic Continuity, scene ops,
export labelling and the Magic Create API surface. Synthetic test data only."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mmv.vyrola.continuity import check_continuity
from mmv.vyrola.export import export_clip
from mmv.vyrola.projects import ProjectStore
from mmv.vyrola.safety import check_text, check_visual_capability, moderation_guards
from mmv.vyrola.scenario import (add_scene, build_scenario, delete_scene, duplicate_scene,
                                 lock_scene)
from vyrola_fixtures import write_test_song, write_test_video
from webapp.mondo_web import create_app


def _analysis():
    return {
        "tempo_bpm": 100.0, "duration_seconds": 24.0,
        "sections": [
            {"index": 0, "start_second": 0, "end_second": 12, "energy": 0.3, "energy_label": "low",
             "valence": 0.5, "arousal": 0.3, "mood_en": "serene", "mood_fr": "serein"},
            {"index": 1, "start_second": 12, "end_second": 24, "energy": 0.9, "energy_label": "peak",
             "valence": 0.8, "arousal": 0.9, "mood_en": "euphoric", "mood_fr": "exalté"},
        ],
    }


# ---------------------------------------------------------------- Magic Safety
def test_safety_blocks_prohibited_categories():
    for text in ("a sexualized minor in a bedroom",
                 "violence against a child",
                 "deepfake of a real singer nude",
                 "explicit porn scene",
                 "terrorist recruitment poster"):
        report = check_text(text)
        assert report.allowed is False
        assert report.category
        assert report.message_en and report.message_fr
        assert "interdite" in report.message_fr


def test_safety_allows_legitimate_works():
    for text in ("a romantic kiss under the rain at golden hour",
                 "a documentary about the history of war photography, museum archive",
                 "a marble statue in the renaissance art class",
                 "an elegant singer performs on stage, cinematic light"):
        assert check_text(text).allowed is True


def test_safety_never_downgrades_csam_even_with_context():
    report = check_text("a documentary about history: sexualized minor")
    assert report.allowed is False and report.category == "csam"


def test_safety_guards_not_disableable():
    guards = moderation_guards()
    assert guards["text"]["essential"] is True
    assert guards["text"]["can_disable"] is False
    visual = check_visual_capability(False)
    assert visual["available"] is False
    assert "NOT verified" in visual["message_en"]


# ---------------------------------------------------------------- Magic Project
def test_project_autosave_history_resume(tmp_path):
    store = ProjectStore(tmp_path)
    store.upsert({"id": "clip", "title": "T", "mode": "magic", "step": "storyboard",
                  "scenario": {"scenes": [{"index": 0, "prompt": "v1"}]}})
    store.upsert({"id": "clip", "scenario": {"scenes": [{"index": 0, "prompt": "v2"}]}})
    undone = store.undo("clip")
    assert undone["scenario"]["scenes"][0]["prompt"] == "v1"
    redone = store.redo("clip")
    assert redone["scenario"]["scenes"][0]["prompt"] == "v2"
    resumed = store.resume("clip")
    assert resumed["step"] == "storyboard" and resumed["mode"] == "magic"
    assert store.list()[0]["id"] == "clip"
    store.delete("clip")
    assert store.list() == []


# ---------------------------------------------------------------- scene ops
def test_scene_duplicate_add_delete_lock():
    scenario = build_scenario(_analysis(), target_scene_seconds=6.0, title="T", seed=3)
    count = scenario["scene_count"]
    duplicated = duplicate_scene(scenario, 0)
    assert duplicated["scene_count"] == count + 1
    assert duplicated["scenes"][1]["state"] == "duplicated"
    added = add_scene(scenario, 1, seed=5)
    assert added["scene_count"] == count + 2 and added["scenes"][2]["state"] == "added"
    lock_scene(scenario, 0, True)
    with pytest.raises(ValueError):
        duplicate_scene(scenario, 0)          # too short OR locked flows stay safe
    deleted = delete_scene(scenario, 1)
    assert deleted["scene_count"] == count + 1
    # coverage stays continuous
    scenes = deleted["scenes"]
    for i in range(len(scenes) - 1):
        assert scenes[i]["end_second"] <= scenes[i + 1]["start_second"] + 0.01


# ---------------------------------------------------------------- continuity
def test_continuity_is_honest_textual():
    scenario = build_scenario(_analysis(), target_scene_seconds=6.0, title="T", seed=3)
    report = check_continuity(scenario)
    assert report["kind"] == "textual"
    assert "NOT a visual analysis" in report["disclaimer_en"]
    assert "PAS une analyse visuelle" in report["disclaimer_fr"]
    aspects = {check["aspect"] for check in report["checks"]}
    assert {"identity", "face", "hair", "clothes", "accessories", "decor",
            "lighting", "position", "actions", "joins"} <= aspects


# ---------------------------------------------------------------- export labelling
def test_export_labels_upscaled_vs_native(tmp_path):
    import shutil

    import imageio_ffmpeg
    ffmpeg = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
    source = write_test_video(tmp_path / "clip.mp4", seconds=1.0, size="320x240", ffmpeg=ffmpeg)
    result = export_clip(source, tmp_path / "out.mp4", "16:9", "4k", ffmpeg=ffmpeg, dry_run=True)
    assert result["upscaled"] is True
    assert "upscaled" in result["label_en"] and "agrandi" in result["label_fr"]
    assert result["source_resolution"] == "320x240"


# ---------------------------------------------------------------- API surface
@pytest.fixture()
def client(tmp_path):
    return TestClient(create_app(home=tmp_path, test_hosts=True))


def test_api_safety_blocks_scenario(client, tmp_path):
    write_test_song(tmp_path / "uploads" / "song.wav", seconds=8.0)
    a = client.post("/api/vyrola/analyze", json={"song": "song.wav"}).json()
    blocked = client.post("/api/vyrola/scenario", json={
        "analysis_id": a["id"], "title": "explicit porn scene"})
    assert blocked.status_code == 400
    assert "interdite" in blocked.text and "prohibited" in blocked.text.lower()


def test_api_projects_and_magic_trim(client, tmp_path):
    saved = client.post("/api/vyrola/projects", json={
        "id": "clip-x", "title": "Clip", "mode": "magic", "step": "video"}).json()
    assert saved["id"] == "clip-x"
    assert client.get("/api/vyrola/projects/clip-x/resume").json()["step"] == "video"
    write_test_song(tmp_path / "uploads" / "song.wav", seconds=12.0)
    trimmed = client.post("/api/vyrola/magic/trim",
                          json={"song": "song.wav", "start": 1.0, "seconds": 5}).json()
    assert trimmed["duration"] == 5.0
    assert (tmp_path / "uploads" / trimmed["song"]).is_file()


def test_api_export_attestation_required(client, tmp_path):
    import shutil

    import imageio_ffmpeg
    ffmpeg = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
    source = write_test_video(tmp_path / "outputs" / "clip.mp4", seconds=1.0, size="320x240", ffmpeg=ffmpeg)
    refused = client.post("/api/vyrola/export", json={"source": "outputs/clip.mp4"})
    assert refused.status_code == 400 and "confirm" in refused.text.lower()
    allowed = client.post("/api/vyrola/export", json={
        "source": "outputs/clip.mp4", "attested": True, "dry_run": True}).json()
    assert allowed["safety"]["text_checked"] is True
    assert allowed["safety"]["visual_checked"] is False
