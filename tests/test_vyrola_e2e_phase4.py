"""VYROLA Phase 4 — the mandatory real checks A-G, run as one chain.

Environment honesty: this sandbox has no GPU, no AI video engine and no
browser. Therefore:
- real video outputs are produced with the FFmpeg camera-animation renderer
  (real frames, real MP4) and always labelled ``camera_animation`` — AI
  character motion is never simulated or claimed;
- engine adapters are exercised at contract level (detection honesty, error
  paths) and the report gives a reproducible hardware validation procedure;
- browser checks are DOM/CSS/i18n contracts; `tools/browser-check.mjs` runs
  the visual checks on the user's macOS/Windows machines.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vyrola_fixtures import write_test_song
from webapp.mondo_web import create_app

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "phase4"


def _ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _probe(ffmpeg: str, path: Path) -> str:
    result = subprocess.run([ffmpeg, "-i", str(path)], capture_output=True, text=True)
    return result.stderr


# ---- A — 10 s humoristic video from a provided image (real render + export) --
def checkA_humoristic_10s(ctx):
    client, home = ctx["client"], ctx["home"]
    santa = FIXTURES / "santa-stairs.jpg"
    assert santa.is_file(), "the provided Santa image must exist"
    with open(santa, "rb") as handle:
        response = client.post("/api/vyrola/images",
                               files=[("files", ("santa-stairs.jpg", handle, "image/jpeg"))])
    assert response.status_code == 200
    added = response.json()["added"][0]
    ctx["santa_file"] = added["file"]
    assert added["width"] > 0 and added["height"] > 0   # real image read via Pillow

    scenario = client.post("/api/vyrola/scenario/simple", json={
        "title": "Santa slips down the stairs",
        "description": "A cartoon Santa slips comically down the stairs, gets up unhurt and walks off laughing.",
        "project_type": "humoristic", "style_direction": "comedy slapstick",
        "duration_seconds": 10, "scene_seconds": 5}).json()
    assert scenario["music_required"] is False
    assert len(scenario["scenario"]["scenes"]) == 2
    ctx["santa_scenario"] = scenario["id"]

    clips = []
    for scene in scenario["scenario"]["scenes"]:
        result = client.post("/api/vyrola/scene/render", json={
            "project_id": "proj-a", "scene_index": scene["index"],
            "image_file": ctx["santa_file"],
            "motion": "the camera moves in slowly", "seconds": 5})
        assert result.status_code == 200, result.text
        data = result.json()
        assert data["motion_kind"] == "camera_animation"      # honest label
        assert "camera_animation_warning_en" in data          # never silent
        assert Path(data["output"]).is_file()
        clips.append(data["output"])

    queue = client.get("/api/vyrola/queue/proj-a").json()
    assert queue["done_count"] == 2 and queue["progress"] == 1.0

    montage = client.post("/api/vyrola/montage", json={
        "project_id": "proj-a", "clips": clips, "audio_tracks": []}).json()
    exported = home / "vyrola" / "exports" / montage["output"]
    assert exported.is_file() and exported.stat().st_size > 50_000
    probe = _probe(ctx["ffmpeg"], exported)
    assert "Video:" in probe and "h264" in probe
    duration = [float(part) for part in
                __import__("re").search(r"Duration: (\d+):(\d+):(\d+\.\d+)", probe).groups()]
    total = duration[0] * 3600 + duration[1] * 60 + duration[2]
    assert 8.5 <= total <= 11.5, total
    ctx["montage_a"] = str(exported)
    return f"10 s humoristic video rendered from the provided image ({exported.stat().st_size // 1024} KB MP4, camera-animation honesty)"


# ---- B — 15 s music clip: singer image + music, montage with audio ----------
def checkB_clip_15s_music(ctx):
    client = ctx["client"]
    singer = FIXTURES / "singer-stage.jpg"
    assert singer.is_file()
    with open(singer, "rb") as handle:
        response = client.post("/api/vyrola/images",
                               files=[("files", ("singer-stage.jpg", handle, "image/jpeg"))])
    assert response.status_code == 200
    singer_file = response.json()["added"][0]["file"]
    ctx["singer_file"] = singer_file

    with open(ctx["mp3"], "rb") as handle:
        imported = client.post("/api/upload/song",
                               files={"file": ("test-song.mp3", handle, "audio/mpeg")})
    assert imported.status_code == 200
    song = imported.json()["file"]

    analysis = client.post("/api/vyrola/analyze",
                           json={"song": song, "lyrics": "", "beats_per_bar": 4}).json()
    assert analysis["analysis"]["sections"] and analysis["analysis"]["beats"] > 20
    scenario = client.post("/api/vyrola/scenario", json={
        "analysis_id": analysis["id"], "title": "Stage clip", "target_scene_seconds": 5}).json()
    assert len(scenario["scenario"]["scenes"]) >= 3   # 24 s at ~5 s scenes

    trimmed = client.post("/api/vyrola/magic/trim",
                          json={"song": song, "start": 0, "seconds": 15}).json()
    assert trimmed["duration"] > 10

    clips = []
    for scene in scenario["scenario"]["scenes"][:3]:
        result = client.post("/api/vyrola/scene/render", json={
            "project_id": "proj-b", "scene_index": scene["index"],
            "image_file": singer_file, "motion": "zoom in", "seconds": 5})
        assert result.status_code == 200
        clips.append(result.json()["output"])

    montage = client.post("/api/vyrola/montage", json={
        "project_id": "proj-b", "clips": clips,
        "audio_tracks": [{"path": f"uploads/{song}", "kind": "music", "volume": 1.0}],
        "master_volume": 1.0, "fade_in": 0.5, "fade_out": 1.5}).json()
    exported = ctx["home"] / "vyrola" / "exports" / montage["output"]
    assert exported.is_file()
    probe = _probe(ctx["ffmpeg"], exported)
    assert "Video:" in probe and "Audio:" in probe       # real musical montage

    # Lip-sync honesty: nothing claims it is operational without a real engine.
    capabilities = ctx["client"].get("/api/vyrola/engines").json()
    ffmpeg_caps = [engine for engine in capabilities["engines"] if engine["name"] == "ffmpeg_motion"]
    assert ffmpeg_caps and "lip_sync" not in str(ffmpeg_caps[0].get("models", []))
    return f"15 s music clip assembled with real audio mix ({montage['audio_tracks']} track(s))"


# ---- C — Magic Short 30 s multi-image: storyboard, queue, montage, export ---
def checkC_short_30s_multi(ctx):
    client, home = ctx["client"], ctx["home"]
    scenario = client.post("/api/vyrola/scenario/simple", json={
        "title": "Multi image short", "description": "A festive short film moving between two characters.",
        "project_type": "short_film", "duration_seconds": 30, "scene_seconds": 6}).json()
    scenes = scenario["scenario"]["scenes"]
    assert len(scenes) == 5
    clips = []
    for index, scene in enumerate(scenes):
        image_file = ctx["santa_file"] if index % 2 == 0 else ctx["singer_file"]
        result = client.post("/api/vyrola/scene/render", json={
            "project_id": "proj-c", "scene_index": scene["index"],
            "image_file": image_file, "motion": "gentle drift", "seconds": 6})
        assert result.status_code == 200, result.text
        clips.append(result.json()["output"])
    queue = client.get("/api/vyrola/queue/proj-c").json()
    assert queue["done_count"] == 5 and queue["failed_count"] == 0

    montage = client.post("/api/vyrola/montage", json={
        "project_id": "proj-c", "clips": clips,
        "subtitles": [{"start": 0, "end": 4, "text": "Chapter one"}]}).json()
    source = home / "vyrola" / "exports" / montage["output"]
    assert source.is_file()

    # Ultra-premium export labels: native vs upscaled must stay distinguishable.
    copied = home / "outputs" / "short.mp4"
    copied.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(source, copied)
    exported = client.post("/api/vyrola/export", json={
        "source": "outputs/short.mp4", "aspect": "9:16", "quality": "full_hd",
        "attested": True}).json()
    assert "label_en" in exported and "label_fr" in exported
    final = home / "vyrola" / "exports" / exported["output"]
    assert final.is_file()
    return f"30 s multi-image Magic Short: 5 scenes queued + montage + export ({exported['label_en']})"


# ---- D — continuity across scenes (text control only, honestly) -------------
def checkD_continuity(ctx):
    client = ctx["client"]
    report = client.post("/api/vyrola/scenario/continuity",
                         json={"scenario_id": ctx["santa_scenario"]}).json()
    assert report["checks"] and report["disclaimer_en"] and report["disclaimer_fr"]
    assert "not a visual" in report["disclaimer_en"].lower() or "text" in report["disclaimer_en"].lower()
    labels = {check["label_en"] for check in report["checks"]}
    assert any("character" in label.lower() for label in labels)
    return f"continuity report: {len(report['checks'])} text-level checks with visual-gap disclaimer"


# ---- E — resume: finished scenes are never lost ----------------------------
def checkE_resume(ctx):
    client = ctx["client"]
    queue = client.post("/api/vyrola/queue/proj-c/sync", json={
        "scenes": [{"index": i, "number": i + 1} for i in range(6)]}).json()
    done_before = queue["done_count"]
    assert done_before == 5                                # 5 scenes rendered in check C
    client.post("/api/vyrola/queue/proj-c/mark",
                json={"scene_index": 5, "state": "failed", "error": "simulated interruption"})
    interrupted = client.get("/api/vyrola/queue/proj-c").json()
    assert interrupted["done_count"] == done_before        # finished scenes preserved
    assert interrupted["failed_count"] == 1

    retry = client.post("/api/vyrola/queue/proj-c/retry-failed").json()
    states = {job["scene_index"]: job["state"] for job in retry["jobs"]}
    assert states[5] == "pending" and states[0] == "done"

    paused = client.post("/api/vyrola/queue/proj-c/pause", json={"paused": True}).json()
    assert paused["paused"] is True
    resumed = client.post("/api/vyrola/queue/proj-c/pause", json={"paused": False}).json()
    assert resumed["paused"] is False
    return "interruption/resume keeps finished scenes, retries only failures, pause works"


# ---- F — UI contracts (browser not available here: DOM/CSS/i18n level) ------
def checkF_ui_contracts(ctx):
    client = ctx["client"]
    page = client.get("/").text
    assert "panel-magic" in page and "magic-step-config" in page
    assert 'id="magic-image-input"' in page and "image/jpeg" in page
    assert "magic-motion-warning" in page                    # honesty banner
    assert 'id="magic-render-scenes"' in page and 'id="magic-montage-btn"' in page
    css = client.get("/vyrola.css").text
    assert ".shell.magic-solo" in css and "minmax(0, 1fr)" in css   # full-width fix
    js = client.get("/js/magic.js").text
    assert "magic-solo" in js and "renderImageLibrary" in js and "assembleMontage" in js

    en = client.get("/api/vyrola/i18n?lang=en").json()["strings"]
    fr = client.get("/api/vyrola/i18n?lang=fr").json()["strings"]
    for key in ("magic.images_title", "magic.motion_warning", "magic.queue_title",
                "magic.benchmark", "magic.highlight", "magic.models_title",
                "magic.render_scenes", "magic.montage", "magic.animate_scene"):
        assert en.get(key) and fr.get(key), key
    return "full-width Magic layout, image import, queue/montage controls and FR/EN strings present"


# ---- G — compatibility honesty (adapters, contracts, error mechanisms) -----
def checkG_compat_honest(ctx):
    client = ctx["client"]
    engines = client.get("/api/vyrola/engines").json()
    by_name = {engine["name"]: engine for engine in engines["engines"]}
    assert by_name["ffmpeg_motion"]["status"] == "installed_tested"
    # On this Linux sandbox neither Mac nor Windows engines can run — the
    # adapter must say so honestly instead of pretending.
    assert by_name["phosphene"]["status"] in ("incompatible", "theoretical")
    assert by_name["wangp"]["status"] in ("incompatible", "theoretical")
    assert engines["machine"]["family"] and engines["chosen"] == "ffmpeg_motion"
    assert len(engines["production_modes"]) == 3
    for engine in engines["engines"]:
        assert set(engine) >= {"name", "status", "license_note_en", "license_note_fr"}

    models = client.get("/api/vyrola/models").json()
    for model in models["models"]:
        assert model["size_gb"] > 0 and model["license"] and model["test_status"]
    no_confirm = client.post("/api/vyrola/models/confirm",
                             json={"model_id": "wan22_ti2v_5B", "confirmed": False})
    assert no_confirm.status_code >= 400                 # explicit confirmation required

    # Benchmark on this machine: real measured numbers only.
    bench = client.post("/api/vyrola/benchmark",
                        json={"image_file": ctx["santa_file"], "seconds": 5}).json()
    assert bench["measured"]["render_seconds"] > 0
    assert bench["measured"]["output_bytes"] > 0
    assert bench["estimate_next"]["ranges"][0]["estimated_render_minutes"][1] > 0
    return (f"engine honesty verified + model registry + benchmark measured "
            f"{bench['measured']['render_seconds']}s for 5 s of video")


# ---- H — packaging: the wheel ships the Phase-4 modules --------------------
def checkH_packaging(ctx):
    import zipfile
    wheel = ctx["wheel"]
    assert wheel and wheel.is_file()
    names = zipfile.ZipFile(wheel).namelist()
    for expected in ("mmv/vyrola/video_engines/base.py", "mmv/vyrola/video_engines/phosphene.py",
                     "mmv/vyrola/video_engines/wangp.py", "mmv/vyrola/image_direct.py",
                     "mmv/vyrola/render_queue.py", "mmv/vyrola/montage.py",
                     "mmv/vyrola/benchmark.py", "mmv/vyrola/models_registry.py"):
        assert any(name.endswith(expected) for name in names), expected
    return f"wheel {wheel.name} ships the video-engine adapters and Magic modules"


# ---- I — no regression of phases 1-3 ---------------------------------------
def checkI_no_regression(ctx):
    repo = Path(__file__).resolve().parent.parent
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/", "-o", "addopts=", "-q", "--no-header",
         "-k", "(vyrola or e2e) and not test_phase4 and not test_phase3_24_checks and not test_phase5_no_regression"],
        capture_output=True, text=True, cwd=str(repo))
    output = result.stdout + result.stderr
    last = [line for line in output.splitlines() if "passed" in line or "failed" in line]
    assert last and "failed" not in last[-1], output[-1500:]
    return f"phases 1-3 suites still green ({last[-1].strip()})"


CHECKS = [checkA_humoristic_10s, checkB_clip_15s_music, checkC_short_30s_multi,
          checkD_continuity, checkE_resume, checkF_ui_contracts,
          checkG_compat_honest, checkH_packaging, checkI_no_regression]


def test_phase4_magic_engine_universal(tmp_path_factory):
    """Run the Phase-4 mandatory checks A-I in order and print the report."""
    repo = Path(__file__).resolve().parent.parent
    ffmpeg_bin = _ffmpeg()

    wheel_dir = tmp_path_factory.mktemp("wheels")
    build = subprocess.run([sys.executable, "-m", "pip", "wheel", ".", "--no-deps",
                            "-w", str(wheel_dir)], capture_output=True, text=True, cwd=str(repo))
    assert build.returncode == 0, build.stderr[-800:]
    wheel = next(wheel_dir.glob("*.whl"), None)

    home = tmp_path_factory.mktemp("vyrola-p4-e2e")
    (home / "uploads").mkdir()
    (home / "outputs").mkdir()
    bin_dir = home / "bin"
    bin_dir.mkdir()
    for name in ("ffmpeg", "ffprobe"):
        try:
            (bin_dir / name).symlink_to(ffmpeg_bin)
        except OSError:
            shutil.copy(ffmpeg_bin, bin_dir / name)
    os.environ["PATH"] = f"{bin_dir}:{os.environ['PATH']}"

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
    assert len(report) == len(CHECKS)
