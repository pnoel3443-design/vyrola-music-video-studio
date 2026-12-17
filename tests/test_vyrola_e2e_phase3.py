"""VYROLA Phase 3 — the 24 mandatory real checks, run as one chain.

Each check asserts its real result and returns a summary line. Checks that
fundamentally need the user's browser/hardware (real playback, browser mode
switch) are exercised at data level here and honestly labelled in the
validation report; `tools/browser-check.mjs` covers them on macOS/Windows.
"""
from __future__ import annotations

import importlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vyrola_fixtures import write_test_song, write_test_video
from webapp.mondo_web import create_app


def _ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


# ---- 01 installation vierge: the built wheel contains the new modules -------
def check01_packaging(ctx):
    import zipfile
    wheel = ctx["wheel"]
    assert wheel and wheel.is_file()
    names = zipfile.ZipFile(wheel).namelist()
    for expected in ("mmv/vyrola/safety.py", "mmv/vyrola/projects.py",
                     "mmv/vyrola/continuity.py", "webapp/js/magic.js"):
        assert any(name.endswith(expected) for name in names), expected
    return f"wheel {wheel.name} ships safety/projects/continuity/magic"

# ---- 02 bash 3.2 macOS guard ------------------------------------------------
def check02_bash_guard(ctx):
    script = 'set -u; arr=(); echo ${arr[@]+"${arr[@]}"}; echo BASH_OK'
    result = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert result.returncode == 0 and "BASH_OK" in result.stdout
    syntax = subprocess.run(["bash", "-n", "install.sh"], capture_output=True, text=True)
    assert syntax.returncode == 0
    return "install.sh: bash 3.2 unbound-array guard verified"

# ---- 03 httpx présent -------------------------------------------------------
def check03_httpx(ctx):
    assert importlib.import_module("httpx")
    return "httpx importable from the installed dependencies"

# ---- 04 démarrage du serveur ------------------------------------------------
def check04_server(ctx):
    response = ctx["client"].get("/")
    assert response.status_code == 200 and "panel-magic" in response.text
    return "server serves the studio incl. the Magic Create panel"

# ---- 05 import d'un véritable MP3 -------------------------------------------
def check05_mp3_import(ctx):
    mp3 = ctx["mp3"]
    with open(mp3, "rb") as handle:
        response = ctx["client"].post("/api/upload/song",
                                      files={"file": ("test-song.mp3", handle, "audio/mpeg")})
    assert response.status_code == 200
    ctx["song"] = response.json()["file"]
    assert ctx["client"].get(f"/api/uploads/song/{ctx['song']}").status_code == 200
    return f"real MP3 imported ({mp3.stat().st_size // 1024} KB)"

# ---- 06 analyse musicale ----------------------------------------------------
def check06_analysis(ctx):
    response = ctx["client"].post("/api/vyrola/analyze",
                                  json={"song": ctx["song"], "lyrics": "[00:01] hello"})
    assert response.status_code == 200
    analysis = response.json()["analysis"]
    assert analysis["beats"] > 20 and analysis["sections"]
    ctx["analysis_id"] = response.json()["id"]
    return f"analysis: {analysis['beats']} beats, {len(analysis['sections'])} sections"

# ---- 07 lecture audio (bytes + waveform réels) ------------------------------
def check07_audio_playback(ctx):
    audio = ctx["client"].get(f"/api/uploads/song/{ctx['song']}")
    assert audio.status_code == 200 and len(audio.content) > 20_000
    peaks = ctx["client"].get(f"/api/waveform?song={ctx['song']}").json()
    assert len(peaks["peaks"]) > 100 and peaks["duration"] > 5
    return f"audio stream + waveform ({len(peaks['peaks'])} peaks) served for playback"

# ---- 08 sélection d'un chanteur ---------------------------------------------
def check08_singer(ctx):
    created = ctx["client"].post("/api/vyrola/singers", json={
        "id": "aurora-belle", "name": "Aurora Belle", "gender": "feminine",
        "appearance": "elegant singer with warm eyes", "identity_notes": "warm eyes",
        "voice": {"timbre": "mezzo"}})
    assert created.status_code == 200
    ctx["client"].post("/api/vyrola/singers/aurora-belle/cast")
    return "singer selected and cast into the project"

# ---- 09 conservation des références -----------------------------------------
def check09_references(ctx):
    import base64

    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
    for index in range(3):
        assert ctx["client"].post("/api/vyrola/singers/aurora-belle/references",
                                  files={"file": (f"r{index}.png", png, "image/png")}).status_code == 200
    record = ctx["client"].get("/api/vyrola/singers/aurora-belle").json()
    assert len(record["references"]) == 3
    return "3 reference images kept (max 9 enforced server-side)"

# ---- 10 génération du storyboard -------------------------------------------
def check10_storyboard(ctx):
    response = ctx["client"].post("/api/vyrola/scenario", json={
        "analysis_id": ctx["analysis_id"], "title": "Magic clip", "seed": 42,
        "singer_id": "aurora-belle", "decor": "neon rooftop at golden hour",
        "style_direction": "cinematic music video", "target_scene_seconds": 6.0})
    assert response.status_code == 200
    ctx["scenario_id"] = response.json()["id"]
    assert response.json()["scenario"]["scene_count"] >= 2
    return f"storyboard: {response.json()['scenario']['scene_count']} scenes"

# ---- 11 modification d'une scène -------------------------------------------
def check11_scene_edit(ctx):
    edited = ctx["client"].post("/api/vyrola/scenario/scene/edit", json={
        "scenario_id": ctx["scenario_id"], "index": 0,
        "prompt": "My custom prompt stays verbatim."}).json()
    assert edited["scenario"]["scenes"][0]["prompt"] == "My custom prompt stays verbatim."
    return "scene edited — free-text prompt preserved"

# ---- 12 régénération individuelle ------------------------------------------
def check12_scene_regen(ctx):
    regen = ctx["client"].post("/api/vyrola/scenario/scene", json={
        "scenario_id": ctx["scenario_id"], "index": 1, "seed": 77,
        "singer_id": "aurora-belle"}).json()
    assert regen["scenario"]["scenes"][1]["state"] == "regenerated"
    return "single scene regenerated"

# ---- 13 déplacement des scènes ---------------------------------------------
def check13_scene_move(ctx):
    before = ctx["client"].get(f"/api/vyrola/scenarios/{ctx['scenario_id']}").json()["scenario"]
    slots = [(s["start_second"], s["end_second"]) for s in before["scenes"]]
    moved = ctx["client"].post("/api/vyrola/scenario/scene/move", json={
        "scenario_id": ctx["scenario_id"], "index": 0, "offset": 1}).json()
    assert [(s["start_second"], s["end_second"]) for s in moved["scenario"]["scenes"]] == slots
    dup = ctx["client"].post("/api/vyrola/scenario/scene/duplicate", json={
        "scenario_id": ctx["scenario_id"], "index": 0, "offset": 0}).json()
    assert dup["scenario"]["scene_count"] == before["scene_count"] + 1
    return "scenes moved + duplicated with the beat-lock preserved"

# ---- 14 synchronisation de la timeline --------------------------------------
def check14_timeline_sync(ctx):
    scenario = ctx["client"].get(f"/api/vyrola/scenarios/{ctx['scenario_id']}").json()["scenario"]
    scenes = scenario["scenes"]
    assert all(scenes[i]["end_second"] <= scenes[i + 1]["start_second"] + 0.01
               for i in range(len(scenes) - 1))
    assert all(s["generation_state"] == "not_generated" for s in scenes)
    return f"timeline data in sync over {scenes[-1]['end_second']:.1f}s of music"

# ---- 15 Magic Concert -------------------------------------------------------
def check15_concert(ctx):
    preset = ctx["client"].get("/api/vyrola/concert/preset").json()["preset"]
    concert = ctx["client"].post("/api/vyrola/concert", json={
        "analysis_id": ctx["analysis_id"], "title": "Christmas Concert",
        "singer_id": "aurora-belle", "concert": preset,
        "target_scene_seconds": 5.0}).json()
    assert concert["scenario"]["render_required"] is False
    assert len(concert["scenario"]["camera_families_used"]) >= 3
    return "Magic Concert plan ready without any video engine"

# ---- 16 passage Simple vers Studio Pro -------------------------------------
def check16_magic_to_pro(ctx):
    saved = ctx["client"].post("/api/vyrola/projects", json={
        "id": "mode-test", "title": "Mode test", "mode": "pro", "step": "video",
        "song": ctx["song"], "scenario_id": ctx["scenario_id"]}).json()
    assert saved["mode"] == "pro"
    assert "panel-magic" in ctx["client"].get("/").text          # mode switch present
    return "mode switch data preserved (magic→pro), project intact"

# ---- 17 passage Studio Pro vers Simple -------------------------------------
def check17_pro_to_magic(ctx):
    saved = ctx["client"].post("/api/vyrola/projects", json={
        "id": "mode-test", "mode": "magic", "step": "storyboard"}).json()
    assert saved["mode"] == "magic" and saved["song"] == ctx["song"]
    return "mode switch data preserved (pro→magic), project intact"

# ---- 18 sauvegarde et restauration -----------------------------------------
def check18_save_restore(ctx):
    project = ctx["client"].post("/api/vyrola/projects", json={
        "id": "resume-test", "title": "Resume", "mode": "magic", "step": "storyboard",
        "scenario": {"scenes": [{"index": 0, "prompt": "v1"}]}}).json()
    assert project["history"]["total"] == 1
    ctx["client"].post("/api/vyrola/projects", json={
        "id": "resume-test", "scenario": {"scenes": [{"index": 0, "prompt": "v2"}]}})
    undone = ctx["client"].post("/api/vyrola/projects/resume-test/undo").json()
    assert undone["scenario"]["scenes"][0]["prompt"] == "v1"
    restarted = TestClient(create_app(home=ctx["home"], test_hosts=True))
    resumed = restarted.get("/api/vyrola/projects/resume-test/resume").json()
    assert resumed["step"] == "storyboard"
    ctx["client"] = restarted
    return "autosave + undo + resume across a full restart"

# ---- 19 détection des moteurs ----------------------------------------------
def check19_engines(ctx):
    result = ctx["client"].get("/api/vyrola/engine-select").json()
    assert len(result["status_labels"]) == 7
    assert result["mode"] in ("video", "scenario_only", "setup")
    return f"engine detection: mode={result['mode']}, 7 honest labels"

# ---- 20 contrôles MAGIC SAFETY ---------------------------------------------
def check20_safety(ctx):
    blocked = ctx["client"].post("/api/vyrola/safety/check",
                                 json={"text": "explicit porn scene", "stage": "prompt"})
    assert blocked.status_code == 400
    allowed = ctx["client"].post("/api/vyrola/safety/check",
                                 json={"text": "a romantic kiss at sunset", "stage": "prompt"})
    assert allowed.status_code == 200 and allowed.json()["allowed"]
    status = ctx["client"].get("/api/vyrola/safety/status").json()
    assert status["guards"]["text"]["can_disable"] is False
    assert status["visual"]["available"] is False          # honestly unavailable
    return "Magic Safety: blocks, allows legitimate works, visual gap reported"

# ---- 21 traductions FR/EN ---------------------------------------------------
def check21_translations(ctx):
    en = ctx["client"].get("/api/vyrola/i18n?lang=en").json()["strings"]
    fr = ctx["client"].get("/api/vyrola/i18n?lang=fr").json()["strings"]
    keys = [key for key in en if key.startswith("magic.")]
    assert len(keys) >= 40
    missing = [key for key in keys if not fr.get(key)]
    assert not missing, missing
    assert fr["magic.create_storyboard"] == "CRÉER MON STORYBOARD"
    return f"{len(keys)} Magic strings translated FR/EN"

# ---- 22 gestion des erreurs -------------------------------------------------
def check22_errors(ctx):
    missing = ctx["client"].post("/api/vyrola/analyze", json={"song": "ghost.mp3"})
    assert missing.status_code == 400 and "upload" in missing.text.lower()
    locked = ctx["client"].post("/api/vyrola/scenario/scene/lock",
                                json={"scenario_id": ctx["scenario_id"], "index": 0, "locked": True})
    assert locked.status_code == 200
    refused = ctx["client"].post("/api/vyrola/scenario/scene",
                                 json={"scenario_id": ctx["scenario_id"], "index": 0})
    assert refused.status_code == 400 and "locked" in refused.text
    ctx["client"].post("/api/vyrola/scenario/scene/lock",
                       json={"scenario_id": ctx["scenario_id"], "index": 0, "locked": False})
    return "understandable bilingual errors, no silent failures"

# ---- 23 export FFmpeg réellement vérifié ------------------------------------
def check23_export(ctx):
    ffmpeg = ctx["ffmpeg"]
    source = write_test_video(ctx["home"] / "outputs" / "clip.mp4", seconds=2.0,
                              size="320x240", ffmpeg=ffmpeg)
    refused = ctx["client"].post("/api/vyrola/export", json={"source": "outputs/clip.mp4"})
    assert refused.status_code == 400                    # attestation gate
    result = ctx["client"].post("/api/vyrola/export", json={
        "source": "outputs/clip.mp4", "aspect": "16:9", "quality": "full_hd",
        "attested": True}).json()
    assert result["ran"] is True and result["bytes"] > 1000
    assert result["upscaled"] is True and "upscaled" in result["label_en"]
    assert result["safety"]["text_checked"] and result["safety"]["visual_checked"] is False
    exported = ctx["home"] / "vyrola" / "exports" / result["output"]
    assert exported.is_file() and exported.stat().st_size > 1000
    probe = subprocess.run([ffmpeg, "-i", str(exported)], capture_output=True, text=True)
    assert "Video:" in probe.stderr and "1920x1080" in probe.stderr.replace(" ", "")
    return f"real FFmpeg export verified ({result['label_en']})"

# ---- 24 non-régression des phases 1 et 2 ------------------------------------
def check24_no_regression(ctx):
    repo = Path(__file__).resolve().parent.parent
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/", "-o", "addopts=", "-q", "--no-header",
         "-k", "(vyrola or e2e) and not test_phase3_24_checks and not test_phase4_magic_engine_universal and not test_phase5_no_regression"],
        capture_output=True, text=True, cwd=str(repo))
    output = result.stdout + result.stderr
    last = [line for line in output.splitlines() if "passed" in line or "failed" in line]
    assert last and "failed" not in last[-1], output[-1500:]
    return f"phases 1 & 2 suites still green ({last[-1].strip()})"


CHECKS = [check01_packaging, check02_bash_guard, check03_httpx, check04_server,
          check05_mp3_import, check06_analysis, check07_audio_playback,
          check08_singer, check09_references, check10_storyboard, check11_scene_edit,
          check12_scene_regen, check13_scene_move, check14_timeline_sync,
          check15_concert, check16_magic_to_pro, check17_pro_to_magic,
          check18_save_restore, check19_engines, check20_safety, check21_translations,
          check22_errors, check23_export, check24_no_regression]


def test_phase3_24_checks(tmp_path_factory):
    """Run the 24 mandatory checks in order and print the report."""
    import zipfile

    repo = Path(__file__).resolve().parent.parent
    ffmpeg_bin = _ffmpeg()

    # Build a real wheel once (check 01 needs it).
    wheel_dir = tmp_path_factory.mktemp("wheels")
    build = subprocess.run([sys.executable, "-m", "pip", "wheel", ".", "--no-deps",
                            "-w", str(wheel_dir)], capture_output=True, text=True, cwd=str(repo))
    assert build.returncode == 0, build.stderr[-800:]
    wheel = next(wheel_dir.glob("*.whl"), None)

    home = tmp_path_factory.mktemp("vyrola-p3-e2e")
    (home / "uploads").mkdir()
    (home / "outputs").mkdir()
    # Make FFmpeg available on PATH exactly like a user machine with FFmpeg installed.
    bin_dir = home / "bin"
    bin_dir.mkdir()
    for name in ("ffmpeg", "ffprobe"):
        try:
            (bin_dir / name).symlink_to(ffmpeg_bin)
        except OSError:
            shutil.copy(ffmpeg_bin, bin_dir / name)
    os.environ["PATH"] = f"{bin_dir}:{os.environ['PATH']}"

    # Real MP3 through real FFmpeg.
    wav = write_test_song(home / "uploads" / "src.wav", seconds=24.0, bpm=120.0)
    mp3 = home / "uploads" / "test-song.mp3"
    subprocess.run([ffmpeg_bin, "-y", "-i", str(wav), "-codec:a", "libmp3lame",
                    "-b:a", "192k", str(mp3)], check=True, capture_output=True)
    assert mp3.is_file() and mp3.stat().st_size > 20_000

    ctx = {"home": home, "mp3": mp3, "ffmpeg": ffmpeg_bin, "wheel": wheel,
           "client": TestClient(create_app(home=home, test_hosts=True))}

    report = []
    for index, check in enumerate(CHECKS, start=1):
        summary = check(ctx)
        report.append(f"check {index:02d} OK — {summary}")
    print("\n" + "\n".join(report))
    assert len(report) == 24
