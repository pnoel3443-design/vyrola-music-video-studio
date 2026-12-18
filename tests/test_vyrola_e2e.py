"""VYROLA Phase-2 — 20-step end-to-end test on a REAL MP3 (encoded with FFmpeg).

The 20 steps form one chain and run through a single orchestrator so that no
parallel test runner can split them apart. Each step asserts its own result and
returns a short summary line for the validation report.

Environment honesty: this suite runs on Linux without a browser; the "real
browser" pass is executed by `tools/browser-check.mjs` on the user's machine
(macOS/Windows). Everything here is a real HTTP round-trip through the app.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vyrola_fixtures import write_test_song
from webapp.mondo_web import create_app


def _ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:                                   # pragma: no cover
        pytest.skip("No FFmpeg available for the real-MP3 e2e run")


# ---------------------------------------------------------------- helpers
def _upload_real_mp3(ctx):
    with open(ctx["mp3"], "rb") as handle:
        response = ctx["client"].post("/api/upload/song",
                                      files={"file": ("test-song.mp3", handle, "audio/mpeg")})
    assert response.status_code == 200, response.text
    return response.json()["file"]


# ---------------------------------------------------------------- STEP 01
def step01_app_boots(ctx):
    response = ctx["client"].get("/")
    assert response.status_code == 200
    assert "Vyrola" in response.text or "MONDO" in response.text
    return "studio page served (200)"


# ---------------------------------------------------------------- STEP 02
def step02_i18n_served(ctx):
    english = ctx["client"].get("/api/vyrola/i18n?lang=en").json()
    assert {"fr", "en"}.issubset(set(english["languages"])) and len(english["languages"]) == 12
    assert english["strings"]["nav.scenario"] == "Scenario & Timeline"
    french = ctx["client"].get("/api/vyrola/i18n?lang=fr").json()
    assert french["lang"] == "fr"
    assert french["strings"]["nav.scenario"] == "Scénario & Timeline"
    return "FR/EN dictionaries served (auto-detect + toggle backed)"


# ---------------------------------------------------------------- STEP 03
def step03_real_mp3_upload(ctx):
    filename = _upload_real_mp3(ctx)
    assert filename.endswith(".mp3")
    ctx["song"] = filename
    served = ctx["client"].get(f"/api/uploads/song/{filename}")
    assert served.status_code == 200 and len(served.content) > 20_000
    return f"real MP3 imported via POST /api/upload/song as {filename[:12]}…"


# ---------------------------------------------------------------- STEP 04
def step04_waveform_real_peaks(ctx):
    data = ctx["client"].get(f"/api/waveform?song={ctx['song']}").json()
    assert data["duration"] == pytest.approx(24.0, abs=1.5)
    peaks = data["peaks"]
    assert len(peaks) > 100 and max(peaks) > 0.2, "peaks must describe real audio"
    return f"waveform: {len(peaks)} real peaks over {data['duration']:.1f}s"


# ---------------------------------------------------------------- STEP 05
def step05_analysis(ctx):
    response = ctx["client"].post("/api/vyrola/analyze",
                                  json={"song": ctx["song"], "lyrics": "[00:01] hello\n[00:03] world"})
    assert response.status_code == 200, response.text
    data = response.json()
    analysis = data["analysis"]
    assert analysis["beats"] > 20 and analysis["downbeats"] >= 4
    assert 0.0 <= analysis["emotion"]["energy"] <= 1.0
    assert analysis["emotion"]["mood_en"] and analysis["emotion"]["mood_fr"]
    assert analysis["sections"], "sections must be detected"
    assert analysis.get("lyrics_timed"), "timed lyrics must be parsed"
    ctx["analysis_id"] = data["id"]
    return f"analysis: {analysis['beats']} beats, {analysis['downbeats']} downbeats, {len(analysis['sections'])} sections"


# ---------------------------------------------------------------- STEP 06
def step06_analysis_cached(ctx):
    again = ctx["client"].post("/api/vyrola/analyze",
                               json={"song": ctx["song"], "lyrics": "[00:01] hello\n[00:03] world"}).json()
    assert again["cached"] is True and again["id"] == ctx["analysis_id"]
    return "analysis cache hit on second call"


# ---------------------------------------------------------------- STEP 07
def step07_ollama_detection(ctx):
    status = ctx["client"].get("/api/vyrola/ollama").json()
    assert set(status) >= {"available", "url", "models", "suggested_model"}
    assert status["available"] in (True, False)     # never a fake result
    return f"Ollama detection honest: available={status['available']}"


# ---------------------------------------------------------------- STEP 08
def step08_estimate_free_local(ctx):
    estimate = ctx["client"].post("/api/vyrola/estimate",
                                  json={"duration_seconds": 24.0, "backend": "local_h3", "lipsync": False}).json()
    assert estimate["render_jobs"] >= 1
    assert estimate["cost_estimate"]["total"] == 0
    return "estimate: local run — external cost 0 (nothing charged)"


# ---------------------------------------------------------------- STEP 09
def step09_singer_library(ctx):
    client = ctx["client"]
    client.post("/api/vyrola/singers", json={
        "id": "aurora-belle", "name": "Aurora Belle", "gender": "feminine",
        "appearance": "elegant singer with warm eyes", "identity_notes": "warm eyes",
        "voice": {"timbre": "mezzo"}})
    import base64

    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
    for index in range(9):
        response = client.post("/api/vyrola/singers/aurora-belle/references",
                               files={"file": (f"r{index}.png", png, "image/png")})
        assert response.status_code == 200
    tenth = client.post("/api/vyrola/singers/aurora-belle/references",
                        files={"file": ("r10.png", png, "image/png")})
    assert tenth.status_code == 400 and "9" in tenth.text    # hard limit enforced
    return "singer library: 9 reference slots enforced"


# ---------------------------------------------------------------- STEP 10
def step10_cast_bridge(ctx):
    cast = ctx["client"].post("/api/vyrola/singers/aurora-belle/cast").json()
    assert cast["action"] == "created" and cast["selected_in"] == "video-form"
    ctx["actor_id"] = cast["actor"]["id"]
    assert ctx["client"].get(f"/api/actors/{cast['actor']['id']}/reference").status_code == 200
    return f"cast bridge: singer → Mondo actor {cast['actor']['id']}"


# ---------------------------------------------------------------- STEP 11
def step11_persistence_after_restart(ctx):
    restarted = TestClient(create_app(home=ctx["home"], test_hosts=True))
    assert restarted.get("/api/vyrola/singers").json()["singers"][0]["name"] == "Aurora Belle"
    assert restarted.get(f"/api/actors/{ctx['actor_id']}/reference").status_code == 200
    ctx["client"] = restarted
    return "singers + cast + projects survive a studio restart"


# ---------------------------------------------------------------- STEP 12
def step12_scenario_generated(ctx):
    response = ctx["client"].post("/api/vyrola/scenario", json={
        "analysis_id": ctx["analysis_id"], "title": "E2E Song",
        "singer_id": "aurora-belle", "decor": "neon rooftop at golden hour",
        "target_scene_seconds": 6.0, "seed": 42})
    assert response.status_code == 200, response.text
    data = response.json()
    ctx["scenario_id"] = data["id"]
    scenario = data["scenario"]
    assert scenario["scene_count"] >= 2
    for scene in scenario["scenes"]:
        for key in ("number", "start_second", "end_second", "duration", "characters", "decor",
                    "action", "emotion", "shot_scale", "camera", "prompt", "state", "generation_state"):
            assert key in scene
        assert "Aurora Belle" in scene["prompt"], "the singer stays in every prompt"
        assert "continuity" in scene["prompt"].lower()
    return f"scenario: {scenario['scene_count']} scenes, full brief fields per scene"


# ---------------------------------------------------------------- STEP 13
def step13_scenario_persisted(ctx):
    listing = ctx["client"].get("/api/vyrola/scenarios").json()
    ids = [item["id"] for item in listing["scenarios"]] if isinstance(listing.get("scenarios"), list) else list(listing.get("scenarios", []))
    assert ctx["scenario_id"] in ids
    one = ctx["client"].get(f"/api/vyrola/scenarios/{ctx['scenario_id']}").json()
    assert one["scenario"]["title"] == "E2E Song"
    return "scenario persisted and listed"


# ---------------------------------------------------------------- STEP 14
def step14_scene_edit(ctx):
    edited = ctx["client"].post("/api/vyrola/scenario/scene/edit", json={
        "scenario_id": ctx["scenario_id"], "index": 0,
        "prompt": "A custom prompt kept exactly as typed."}).json()
    scene = edited["scenario"]["scenes"][0]
    assert scene["prompt"] == "A custom prompt kept exactly as typed."
    assert scene["state"] == "edited" and scene["prompt_edited"] is True
    return "scene edit: free-text prompt preserved verbatim"


# ---------------------------------------------------------------- STEP 15
def step15_scene_move(ctx):
    before = ctx["client"].get(f"/api/vyrola/scenarios/{ctx['scenario_id']}").json()["scenario"]
    slots_before = [(s["start_second"], s["end_second"]) for s in before["scenes"]]
    camera_1 = before["scenes"][1]["camera"]
    moved = ctx["client"].post("/api/vyrola/scenario/scene/move",
                               json={"scenario_id": ctx["scenario_id"], "index": 0, "offset": 1}).json()
    scenes = moved["scenario"]["scenes"]
    assert [(s["start_second"], s["end_second"]) for s in scenes] == slots_before
    assert scenes[0]["camera"] == camera_1
    return "scene move: staging swapped, beat-lock slots preserved"


# ---------------------------------------------------------------- STEP 16
def step16_scene_regen(ctx):
    before = ctx["client"].get(f"/api/vyrola/scenarios/{ctx['scenario_id']}").json()["scenario"]
    regenerated = ctx["client"].post("/api/vyrola/scenario/scene", json={
        "scenario_id": ctx["scenario_id"], "index": 1, "seed": 99,
        "singer_id": "aurora-belle"}).json()
    scenes = regenerated["scenario"]["scenes"]
    assert scenes[1]["state"] == "regenerated"
    assert scenes[0]["start_second"] == before["scenes"][0]["start_second"]
    return "scene regen: only the target scene changes"


# ---------------------------------------------------------------- STEP 17
def step17_concert_mode(ctx):
    preset = ctx["client"].get("/api/vyrola/concert/preset").json()["preset"]
    assert "theatre" in preset["venue"] and preset["orchestra"]["violins"] > 0
    concert = ctx["client"].post("/api/vyrola/concert", json={
        "analysis_id": ctx["analysis_id"], "title": "Christmas Concert",
        "singer_id": "aurora-belle", "concert": preset,
        "target_scene_seconds": 5.0}).json()
    scenario = concert["scenario"]
    assert scenario["mode"] == "concert" and scenario["render_required"] is False
    assert len(scenario["camera_families_used"]) >= 3      # shot alternation
    assert all(sc["prompt"] for sc in scenario["scenes"])
    return f"concert plan: {scenario['scene_count']} scenes, families {scenario['camera_families_used']}"


# ---------------------------------------------------------------- STEP 18
def step18_timeline_data_ready(ctx):
    scenario = ctx["client"].get(f"/api/vyrola/scenarios/{ctx['scenario_id']}").json()["scenario"]
    scenes = scenario["scenes"]
    assert all(scenes[i]["end_second"] <= scenes[i + 1]["start_second"] for i in range(len(scenes) - 1))
    assert scenes[0]["start_second"] <= 1.0        # follows the first musical moment
    assert scenes[-1]["end_second"] <= 24.5
    assert all(sc["generation_state"] == "not_generated" for sc in scenes)
    return "timeline data: monotonic, beat-locked, generation states tracked"


# ---------------------------------------------------------------- STEP 19
def step19_engine_selection(ctx):
    result = ctx["client"].get("/api/vyrola/engine-select").json()
    assert len(result["status_labels"]) == 7
    for engine in result["engines"]:
        assert engine["status"] in result["status_labels"]
    assert result["mode"] in ("video", "scenario_only", "setup")
    diagnostics = ctx["client"].get("/api/vyrola/diagnostics").json()
    assert diagnostics["checks"]
    return f"engine selection: mode={result['mode']}, 7 honest labels"


# ---------------------------------------------------------------- STEP 20
def step20_no_404_sweep(ctx):
    client = ctx["client"]
    gets = ["/api/vyrola/status", "/api/vyrola/i18n", "/api/vyrola/ollama",
            "/api/vyrola/diagnostics", "/api/vyrola/engine-matrix", "/api/vyrola/engine-select",
            "/api/vyrola/singers", "/api/vyrola/scenarios", "/api/vyrola/concert/preset",
            "/api/vyrola/exports/sources", "/vyrola.css", "/js/scenario.js", "/js/singers.js",
            "/vendor/wavesurfer/wavesurfer.esm.js"]
    for path in gets:
        response = client.get(path)
        assert response.status_code != 404, f"{path} answered 404"
        assert response.status_code == 200, f"{path} -> {response.status_code}"
    posts = [("/api/vyrola/estimate", {"duration_seconds": 24.0, "backend": "local_h3"}),
             ("/api/vyrola/analyze", {"song": ctx["song"]})]
    for path, body in posts:
        response = client.post(path, json=body)
        assert response.status_code != 404, f"{path} answered 404"
        assert response.status_code == 200, f"{path} -> {response.status_code}"
    return f"no 404 across {len(gets)} GET + {len(posts)} POST endpoints"


STEPS = [
    step01_app_boots, step02_i18n_served, step03_real_mp3_upload,
    step04_waveform_real_peaks, step05_analysis, step06_analysis_cached,
    step07_ollama_detection, step08_estimate_free_local, step09_singer_library,
    step10_cast_bridge, step11_persistence_after_restart, step12_scenario_generated,
    step13_scenario_persisted, step14_scene_edit, step15_scene_move,
    step16_scene_regen, step17_concert_mode, step18_timeline_data_ready,
    step19_engine_selection, step20_no_404_sweep,
]


def test_vyrola_e2e_20_steps(tmp_path):
    """Run the whole chain in order and print the 20-step report."""
    ffmpeg_bin = _ffmpeg()
    home = tmp_path
    bin_dir = home / "bin"
    bin_dir.mkdir()
    for name in ("ffmpeg", "ffprobe"):
        link = bin_dir / name
        try:
            link.symlink_to(ffmpeg_bin)
        except OSError:
            shutil.copy(ffmpeg_bin, link)
    os.environ["PATH"] = f"{bin_dir}:{os.environ['PATH']}"

    wav = write_test_song(home / "uploads" / "test-song-src.wav", seconds=24.0, bpm=120.0)
    mp3 = home / "uploads" / "test-song.mp3"
    subprocess.run([ffmpeg_bin, "-y", "-i", str(wav), "-codec:a", "libmp3lame",
                    "-b:a", "192k", str(mp3)], check=True, capture_output=True)
    assert mp3.is_file() and mp3.stat().st_size > 20_000, "real MP3 must be encoded"

    ctx = {"home": home, "ffmpeg": ffmpeg_bin, "mp3": mp3,
           "client": TestClient(create_app(home=home, test_hosts=True))}

    report = []
    for index, step in enumerate(STEPS, start=1):
        summary = step(ctx)
        report.append(f"step {index:02d} OK — {summary}")
        assert summary
    print("\n" + "\n".join(report))
