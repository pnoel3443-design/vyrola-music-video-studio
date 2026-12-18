"""Phase-5 tests — Ultra Premium shell, Phosphene real-API contract, NEXORA,
Magic Voice honesty and media reuse. The Phosphene integration is exercised
against a local fake server speaking the OFFICIAL HTTP contract
(phosphene.video/docs/api/, Dec 2026): real client code, simulated Mac side.
A real Mac run is prepared in tools/phosphene-mac-check.py.
"""
from __future__ import annotations

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import pytest
from fastapi.testclient import TestClient

from mmv.vyrola.video_engines.phosphene import (PhospheneEngine, frames_for_seconds)
from vyrola_fixtures import write_test_song
from webapp.mondo_web import create_app


# ---------------------------------------------------------------- UI shell
def test_ui_shell_contracts(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    import imageio_ffmpeg
    for name in ("ffmpeg", "ffprobe"):
        (bin_dir / name).symlink_to(imageio_ffmpeg.get_ffmpeg_exe())
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    client = TestClient(create_app(home=tmp_path, test_hosts=True))
    page = client.get("/").text
    for marker in ("nx-app", "nx-topbar", "nx-logo-title", "nx-sidebar", "nx-stepper",
                   "nx-cats", "nx-settings", "nx-create", "NEXORA MAGIC ENGINE",
                   "Projets récents", "nx-bottom", "MAGIC CREATE"):
        assert marker in page, marker
    css = client.get("/nexora.css").text
    assert "#ff0033" in css.lower()                    # official red palette
    # Phase 7 removed the invasive woman-with-headphones illustration from the active layout;
    # keep the legacy file served on disk below for backwards-compatible asset links.
    assert "nx-hero-art" not in page
    assert "prefers-reduced-motion" in css              # performance: effects reduction
    for asset in ("hero-studio.webp", "nexora-chip.webp", "cat-cuisine.webp",
                  "cat-music.webp", "cat-pub.webp", "cat-humour.webp",
                  "cat-cinema.webp", "cat-doc.webp"):
        assert client.get(f"/assets/vyrola/{asset}").status_code == 200, asset
    assert client.get("/js/home.js").status_code == 200
    mockup = Path("docs/design/vyrola-mockup-phase5.png")
    assert mockup.is_file()                             # official mock kept in repo


# ---------------------------------------------------- Phosphene frame rules
def test_phosphene_frames_rule():
    assert frames_for_seconds(5) == 121 and 121 % 8 == 1
    assert frames_for_seconds(7) == 169 and 169 % 8 == 1
    assert frames_for_seconds(10) == 241 and 241 % 8 == 1
    assert frames_for_seconds(5.2) % 8 == 1


# --------------------------------------------------- fake Phosphene server
class _FakePhosphene(BaseHTTPRequestHandler):
    """Speaks the official contract: /agents/info, /queue/add, /status, /stop."""
    submitted: dict = {}
    job_state = "queued"

    def _json(self, payload: dict, code: int = 200) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):                                     # noqa: N802
        if self.path.startswith("/agents/info"):
            self._json({"app": "phosphene", "version": "5.2.10",
                        "engines": {"ltx": {"available": True, "qualities": ["quick", "balanced", "standard", "high"],
                                            "lengths": ["5s", "7s", "10s"]}}})
        elif self.path.startswith("/status"):
            self._json({"running": _FakePhosphene.job_state == "running",
                        "paused": False,
                        "current": {"id": "j-1", "progress": {"pct": 42, "phase_label": "Denoising · step 5 / 10",
                                                               "elapsed_sec": 62.0, "remaining_sec": 84.0, "eta_sec": 14.0}}
                        if _FakePhosphene.job_state == "running" else None,
                        "queue": [] if _FakePhosphene.job_state != "queued" else [{"id": "j-1"}],
                        "history": [{"id": "j-1", "status": "done", "elapsed_sec": 548.0,
                                     "output_path": _FakePhosphene.output, "params": {"quality": "balanced"},
                                     "error": None}] if _FakePhosphene.job_state == "done" else [],
                        "log": []})
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):                                    # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode()
        if self.path.startswith("/queue/add"):
            form = {key: values[0] for key, values in parse_qs(body).items()}
            _FakePhosphene.submitted = form
            if form.get("quality") == "needs_licence":
                self._json({"ok": False, "code": "licence_required", "licence": "ltx",
                            "error": "accept the licence in Phosphene"}, 451)
                return
            _FakePhosphene.job_state = "queued"
            self._json({"ok": True, "id": "j-1"})
        elif self.path.startswith("/stop"):
            _FakePhosphene.job_state = "cancelled"
            self._json({"ok": True})
        else:
            self._json({"error": "not found"}, 404)

    def log_message(self, *args):                         # silence test output
        pass


@pytest.fixture()
def fake_phosphene(tmp_path_factory, monkeypatch):
    output = tmp_path_factory.mktemp("phos-out") / "clip.mp4"
    output.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 4096)
    _FakePhosphene.output = str(output)
    _FakePhosphene.job_state = "queued"
    _FakePhosphene.submitted = {}
    server = HTTPServer(("127.0.0.1", 0), _FakePhosphene)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("PHOSPHENE_URL", f"http://127.0.0.1:{server.server_address[1]}")
    yield {"output": output, "server": server}
    server.shutdown()


def test_phosphene_adapter_full_contract(fake_phosphene, tmp_path):
    """Detection → submit → progress → terminal result → import. Real client code."""
    engine = PhospheneEngine()
    status = engine.detect()
    assert status.status == "installed_untested" and status.version == "5.2.10"
    assert "Phosphene" in status.disclosure_en                  # WanGP-style disclosure kept

    # i2v with a personal image: absolute path, exact frame rule, balanced quality
    image = tmp_path / "singer.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    from mmv.vyrola.video_engines.base import GenerationRequest
    result = engine.submit(GenerationRequest(
        prompt="A blonde singer and a guitarist on a concert stage, natural movements",
        start_image=str(image), seconds=5, resolution="720p", quality="balanced", fps=24))
    assert result.ok and result.job_id == "j-1"
    form = _FakePhosphene.submitted
    assert form["mode"] == "i2v" and form["frames"] == "121"
    assert form["quality"] == "balanced" and form["enhance"] == "false"
    assert form["frame_rate"] == "24" and form["width"] == "1280" and form["height"] == "704"
    assert form["upscale"] == "fit_720p"                # final 1280x720 like the reference run
    assert form["image"] == str(image.resolve())               # real original, never regenerated

    # progress while running
    _FakePhosphene.job_state = "running"
    running = engine.job_status("j-1")
    assert running["state"] == "running" and running["pct"] == 42
    assert running["elapsed_sec"] == 62.0                       # real seconds from the panel

    # terminal state carries the REAL generation time (the 9'08" reference type)
    _FakePhosphene.job_state = "done"
    done = engine.job_status("j-1")
    assert done["state"] == "done" and done["elapsed_sec"] == 548.0
    imported = engine.import_result(done, tmp_path / "vyrola" / "imports" / "clip.mp4")
    assert imported and imported.is_file() and imported.stat().st_size > 4000

    # cancellation
    assert engine.stop("j-1") is True


def test_phosphene_licence_gate_never_bypassed(fake_phosphene):
    engine = PhospheneEngine()
    from mmv.vyrola.video_engines.base import GenerationRequest
    result = engine.submit(GenerationRequest(prompt="test", quality="needs_licence"))
    assert result.ok is False
    assert "accepted inside Phosphene" in result.message_en     # honest 451 handling
    assert "jamais" in result.message_fr


def test_phosphene_not_running_is_honest(monkeypatch):
    monkeypatch.setenv("PHOSPHENE_URL", "http://127.0.0.1:59999")
    monkeypatch.setenv("PHOSPHENE_DISCOVERY_DIR", "/nonexistent")
    engine = PhospheneEngine()
    status = engine.detect()
    assert status.status in ("theoretical", "incompatible")     # never fakes availability
    assert "not running" in status.detail_en or "Apple Silicon" in status.detail_en


# ---------------------------------------------------------------- NEXORA
def test_nexora_registry_honest():
    from mmv.nexora import aggregate_status, one_heavy_engine_at_a_time, resource_report
    snapshot = aggregate_status()
    ids = [engine["id"] for engine in snapshot["engines"]]
    assert ids == ["ollama", "comfyui", "fastmetal", "sd_cpp", "lightx2v", "fastwan", "mlx_video", "phosphene", "wangp", "ffmpeg", "voice", "safety"]
    by_id = {engine["id"]: engine for engine in snapshot["engines"]}
    assert by_id["safety"]["status"] == "installed_tested"
    assert by_id["phosphene"]["heavy"] and by_id["wangp"]["heavy"]
    for engine in snapshot["engines"]:
        assert engine["status"] in ("installed_tested", "installed_untested", "theoretical",
                                    "not_installed", "not_recommended", "incompatible", "paid_external")
    resources = resource_report()
    assert resources["machine"]["family"]
    first = one_heavy_engine_at_a_time("phosphene")
    second = one_heavy_engine_at_a_time("wangp")
    assert first["ok"] is True and second["ok"] is False       # one heavy engine at a time
    from mmv.nexora.resources import release_heavy_engine
    release_heavy_engine("phosphene")
    assert one_heavy_engine_at_a_time("wangp")["ok"] is True
    release_heavy_engine("wangp")


# ---------------------------------------------------------------- Magic Voice
def test_voice_honest_status_and_errors():
    from mmv.vyrola import voice
    status = voice.detect()
    assert status["status"] in ("installed_tested", "installed_untested", "not_installed")
    if not status["available"]:
        with pytest.raises(ValueError, match="No local voice engine"):
            voice.synthesize("Bonjour", "/tmp/voice-test.wav")
    assert "commercial" in status["license_en"].lower() or not status["license_en"]


# ------------------------------------------------- media reuse (reference TEST C)
def test_image_reused_without_regeneration(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"; bin_dir.mkdir()
    import imageio_ffmpeg
    for name in ("ffmpeg", "ffprobe"):
        (bin_dir / name).symlink_to(imageio_ffmpeg.get_ffmpeg_exe())
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    client = TestClient(create_app(home=tmp_path, test_hosts=True))
    original = Path("tests/fixtures/phase4/singer-stage.jpg").read_bytes()
    response = client.post("/api/vyrola/images",
                           files=[("files", ("singer-stage.jpg", original, "image/jpeg"))])
    added = response.json()["added"][0]
    library_file = tmp_path / "vyrola" / "images" / added["file"]
    assert library_file.read_bytes() == original                # original preserved bit for bit
    scenario = client.post("/api/vyrola/scenario/simple", json={
        "title": "Reuse", "description": "a singer on stage", "duration_seconds": 10}).json()
    client.post("/api/vyrola/scenario/scene/edit", json={
        "scenario_id": scenario["id"], "index": 0,
        "image_id": added["file"].replace(".jpg", ""), "motion": "zoom in"})
    render = client.post("/api/vyrola/scene/render", json={
        "project_id": "reuse", "scene_index": 0,
        "image_file": added["file"], "motion": "zoom in", "seconds": 5})
    assert render.status_code == 200
    assert render.json()["motion_kind"] == "camera_animation"   # honestly labelled, not fake AI
    assert library_file.read_bytes() == original                # still untouched after render


# ---------------------------------------------------------------- no regression
def test_phase5_no_regression():
    import subprocess, sys
    repo = Path(__file__).resolve().parent.parent
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/", "-o", "addopts=", "-q", "--no-header",
         "-k", "(vyrola or e2e) and not test_phase4 and not test_phase3_24_checks"
               " and not test_phase5_no_regression"],
        capture_output=True, text=True, cwd=str(repo))
    output = result.stdout + result.stderr
    last = [line for line in output.splitlines() if "passed" in line or "failed" in line]
    assert last and "failed" not in last[-1], output[-1500:]
