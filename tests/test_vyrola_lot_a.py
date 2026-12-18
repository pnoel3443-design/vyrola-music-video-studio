"""Lot A automated regression & end-to-end tests.

Covers:
- Lot A1: hardware encoder detection metadata & runtime fallback cascade,
  CINEMA software libx264 lock, single-pass multi-format export byte parity,
  parallel stream probing, lossless -c:v copy montage with audio ducking,
  parallel FFmpegMotionEngine (is_ai_video=False), parallel_engine idle-save
  guard & transitive skip propagation.
- Lot A2: FastAPI routes wired end-to-end (real HTTP 404s, parallel DAG run &
  selective refine synced to LiveProductionStore, RenderQueue live sync,
  empty-body queue start, multipart reference upload + asset serving,
  continuity visual inspection pack + HTML/PNG URLs + path confinement,
  5-layer multilingual persistence, publish-copy hashtag_language, image
  engine status/preencode/draft_and_refine_plans, single-pass batch export).
- Lot A3: UI modal/control anchors & #nx-studio tail preservation.
"""
from __future__ import annotations

import hashlib
import io
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from PIL import Image

from mmv.vyrola import export as vy_export
from mmv.vyrola import magic_image_engine as mie
from mmv.vyrola import montage as vy_montage
from mmv.vyrola import parallel_engine as pe
from mmv.vyrola.video_engines.ffmpeg_motion import FFmpegMotionEngine


def _make_sample_mp4(path: Path, seconds: float = 1.0, color: str = "blue", size: str = "320x180") -> Path:
    ff = vy_export.resolve_ffmpeg()
    if not ff:
        pytest.skip("ffmpeg not available")
    cmd = [
        ff, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"color=c={color}:s={size}:r=24:d={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={seconds}",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-shortest", str(path),
    ]
    subprocess.run(cmd, check=True)
    return path


def _make_wav(path: Path, seconds: float = 1.5, freq: int = 330) -> Path:
    ff = vy_export.resolve_ffmpeg()
    if not ff:
        pytest.skip("ffmpeg not available")
    subprocess.run([
        ff, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=44100:duration={seconds}",
        str(path),
    ], check=True)
    return path


# ------------------------------------------------------------------ Lot A1
def test_hardware_encoder_detection_and_cinema_lock() -> None:
    info = vy_export.detect_hardware_encoders(refresh=True)
    assert info["detection_note"] == "compiled_in_until_runtime_verified"
    assert "h264" in info and "preferred_h264" in info

    # CINEMA mode always locks software libx264 (never drops to HW encoder).
    args, enc, is_hw = vy_export.select_video_encode_args(
        hardware=True, quality_mode="cinema", fast_preset=False, crf=6,
    )
    assert enc == "libx264" and is_hw is False
    assert "libx264" in args and "6" in args

    # hardware=False also picks libx264.
    args_sw, enc_sw, is_hw_sw = vy_export.select_video_encode_args(hardware=False, quality_mode="balanced")
    assert enc_sw == "libx264" and is_hw_sw is False


def test_single_pass_export_matches_sequential_byte_for_byte(tmp_path: Path) -> None:
    ff = vy_export.resolve_ffmpeg()
    src = _make_sample_mp4(tmp_path / "src.mp4", seconds=1.2, color="0x112244")
    specs = [
        {"aspect": "16:9", "quality": "480p", "fit": "crop"},
        {"aspect": "9:16", "quality": "480p", "fit": "pad"},
    ]
    sp_dir = tmp_path / "sp"
    sp_res = vy_export.export_multiformat_single_pass(
        src, sp_dir, specs, ffmpeg=ff, fast_preset=True, dry_run=False, hardware=False, quality_mode="balanced",
    )
    sp_outs = sp_res["outputs"]
    assert len(sp_outs) == 2
    seq_dir = tmp_path / "seq"
    for i, (s, b) in enumerate(zip(specs, sp_outs)):
        a = vy_export.export_clip(
            src, seq_dir / f"o{i}.mp4",
            aspect=s["aspect"], quality=s["quality"], fit=s["fit"],
            fast_preset=True, dry_run=False, hardware=False, quality_mode="balanced",
        )
        assert b["bytes"] > 500
        assert Path(a["output"]).read_bytes() == Path(b["output"]).read_bytes()


def test_montage_parallel_probe_and_stream_copy_with_ducking(tmp_path: Path) -> None:
    ff = vy_export.resolve_ffmpeg()
    c1 = _make_sample_mp4(tmp_path / "c1.mp4", seconds=1.0, color="red")
    c2 = _make_sample_mp4(tmp_path / "c2.mp4", seconds=1.0, color="green")
    music = _make_wav(tmp_path / "music.wav", seconds=2.5, freq=220)
    voice = _make_wav(tmp_path / "voice.wav", seconds=1.5, freq=660)

    serial = vy_montage.probe_streams_parallel(ff, [c1, c2], max_workers=1)
    parallel = vy_montage.probe_streams_parallel(ff, [c1, c2], max_workers=2)
    assert len(serial) == len(parallel) == 2
    assert serial[0].get("vcodec") == parallel[0].get("vcodec")

    out = tmp_path / "out.mp4"
    res = vy_montage.assemble(
        [c1, c2], out,
        audio_tracks=[
            {"path": str(music), "kind": "music", "volume": 0.7},
            {"path": str(voice), "kind": "voice", "volume": 1.0},
        ],
        allow_stream_copy=True, duck_music=True, hardware=False,
    )
    assert out.is_file() and out.stat().st_size > 1000
    assert res["stream_copied"] is True


def test_ffmpeg_motion_parallel_is_honestly_not_ai(tmp_path: Path) -> None:
    img = tmp_path / "frame.png"
    Image.new("RGB", (320, 180), (168, 85, 247)).save(img)
    eng = FFmpegMotionEngine()
    jobs = [
        {"image": img, "output": tmp_path / "m1.mp4", "seconds": 0.8, "width": 320, "height": 180, "hardware": False},
        {"image": img, "output": tmp_path / "m2.mp4", "seconds": 0.8, "width": 320, "height": 180, "hardware": False},
    ]
    outs = eng.render_clips_parallel(jobs, max_workers=2)
    assert len(outs) == 2
    for o in outs:
        assert o["is_ai_video"] is False
        assert Path(o["output"]).is_file() and Path(o["output"]).stat().st_size > 500


def test_parallel_engine_transitive_skip_and_selective_refine(tmp_path: Path) -> None:
    engine = pe.ParallelRenderEngine(tmp_path)
    dag = pe.build_production_dag(
        "p-skip",
        [{"scene_id": "sc-001", "seconds": 2.0, "engine": "ffmpeg_motion"}],
        mode="express", needs_images=False, needs_video=True, needs_qa=False, include_final_assembly=True,
    )
    engine.save(dag)
    calls = {"save_count": 0}
    orig_save = engine.save

    def counted_save(d):
        calls["save_count"] += 1
        return orig_save(d)

    engine.save = counted_save  # type: ignore[method-assign]
    summary = engine.run(
        "p-skip",
        handlers={
            "prompt": lambda n, d: {"ok": True},
            "video": lambda n, d: (_ for _ in ()).throw(RuntimeError("boom")),
            "chapter": lambda n, d: {"ok": True},
            "assemble": lambda n, d: {"ok": True},
        },
        gpu_slots=1, cpu_slots=2,
    )
    assert summary["status"] in ("failed", "partial_failed")
    loaded = engine.load("p-skip")
    assert loaded["nodes"]["chapter:ch-001"]["state"] == "skipped"
    assert loaded["nodes"]["assemble:final"]["state"] == "skipped"
    # Should not spin-write disk when nothing changed.
    assert calls["save_count"] < 20


def test_magic_image_draft_and_refine_plans_preserve_native_lock() -> None:
    pair = mie.draft_and_refine_plans(aspect="16:9", refine_mode="premium")
    draft_p, ref_p = pair["draft"], pair["refine"]
    assert draft_p["use_kv_cache"] is False
    assert ref_p["use_kv_cache"] is False
    assert ref_p["max_sequence_length"] == 512
    assert ref_p["preserves_native_quality"] is True
    assert draft_p["width"] <= ref_p["width"]

    from mmv.vyrola.mflux_worker import PersistentMfluxWorker
    worker = PersistentMfluxWorker()
    assert worker.handle({"cmd": "ping"})["ok"] is True
    pre = worker.handle({"cmd": "preencode", "prompts": []})
    assert pre["ok"] is True and pre["encoded"] == 0


# ------------------------------------------------------------------ Lot A2
def test_lot_a2_http_end_to_end(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient
    from webapp.mondo_web import create_app

    client = TestClient(create_app(home=tmp_path, test_hosts=True))

    # Real HTTP 404 (not NameError from missing HTTPException import).
    assert client.get("/api/vyrola/parallel/missing-id").status_code == 404
    assert client.get("/api/vyrola/live/missing-id").status_code == 404

    # Status / encoders / preencode.
    st = client.get("/api/vyrola/image-engine/status").json()
    assert "worker" in st and "hardware_encoders" in st
    assert "preferred_h264" in client.get("/api/vyrola/export/encoders").json()
    pe_res = client.post("/api/vyrola/image-engine/preencode", json={"prompts": ["hello"]}).json()
    assert "skipped" in pe_res

    # Reference multipart upload + asset download.
    buf = io.BytesIO()
    Image.new("RGB", (96, 96), (255, 0, 60)).save(buf, format="PNG")
    buf.seek(0)
    up = client.post(
        "/api/vyrola/references/upload",
        data={"name": "Jacket", "category": "clothes", "project_id": "e2e"},
        files={"file": ("jacket.png", buf, "image/png")},
    ).json()
    assert up["ok"]
    assert client.get(up["reference"]["image_url"]).status_code == 200

    # Continuity pack + HTML/PNG URLs + outside-home path rejected.
    img_dir = tmp_path / "vyrola" / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (128, 72), (0, 217, 255)).save(img_dir / "s1.png")
    bad = client.post("/api/vyrola/continuity/inspect-pack", json={
        "project_id": "e2e",
        "items": [{"scene_id": "sc-001", "reference_image": "/etc/passwd"}],
    })
    assert bad.status_code in (400, 403, 422, 500)
    pack = client.post("/api/vyrola/continuity/inspect-pack", json={
        "project_id": "e2e",
        "items": [{"scene_id": "sc-001", "generated_image": "s1.png"}],
    }).json()
    assert client.get(pack["html_url"]).status_code == 200
    assert client.get(pack["sheet_url"]).status_code == 200
    client.post("/api/vyrola/continuity/review", json={"project_id": "e2e", "scene_id": "sc-001", "verdict": "approved"})
    assert client.get("/api/vyrola/continuity/reviews/e2e").json()["reviews"]["sc-001"]["verdict"] == "approved"

    # 5 independent language layers persisted.
    layers = {"ui": "fr", "content": "en", "narration": "ar", "descriptions": "de", "hashtags": "ko"}
    client.post("/api/vyrola/multilingual/layers", json={"layers": layers})
    assert client.get("/api/vyrola/multilingual/layers").json()["layers"] == layers

    # publish-copy accepts hashtag_language without error.
    pc = client.post("/api/vyrola/publish-copy", json={
        "brief": "Neon street dance", "title": "Pulse", "platform": "tiktok",
        "language": "fr", "description_language": "en", "hashtag_language": "es", "use_ollama": False,
    })
    assert pc.status_code == 200 and pc.json()["hashtags"]

    # Parallel DAG run -> LiveProductionStore sync -> selective refine -> single-pass batch export.
    run = client.post("/api/vyrola/parallel/e2e/run", json={
        "title": "E2E", "mode": "express", "engine": "ffmpeg_motion",
        "width": 320, "height": 180, "fps": 24, "hardware": False, "draft_mode": True,
        "scenes": [
            {"index": 0, "scene_id": "sc-001", "title": "One", "seconds": 0.8},
            {"index": 1, "scene_id": "sc-002", "title": "Two", "seconds": 0.8},
        ],
    }).json()
    assert run["started"] is True
    deadline = time.time() + 30
    pg = {}
    while time.time() < deadline:
        pg = client.get("/api/vyrola/parallel/e2e").json()
        if not pg["running"] and pg["summary"]["status"] in ("done", "failed", "partial_failed", "cancelled"):
            break
        time.sleep(0.15)
    assert pg["summary"]["status"] == "done"
    assert client.get("/api/vyrola/live/e2e").json()["job"]["status"] == "done"

    ref = client.post("/api/vyrola/parallel/e2e/refine", json={"scene_ids": ["sc-002"], "mode": "cinema"}).json()
    assert ref["ok"]
    nodes = client.get("/api/vyrola/parallel/e2e").json()["dag"]["nodes"]
    assert nodes["video:sc-001"]["state"] == "done"
    assert nodes["video:sc-002"]["state"] == "pending"
    assert nodes["video:sc-002"]["payload"]["mode"] == "cinema"

    be = client.post("/api/vyrola/export/batch", json={
        "source": "vyrola/exports/e2e-montage.mp4",
        "attested": True, "fast_preset": True, "single_pass": True, "hardware": False,
        "specs": [{"aspect": "16:9", "quality": "480p"}, {"aspect": "1:1", "quality": "480p"}],
    }).json()
    assert be["single_pass"] is True and be["count"] == 2

    # Empty-body queue start syncs LiveProductionStore cleanly.
    client.post("/api/vyrola/queue/q1/sync", json={"scenes": [{"index": 0, "title": "A", "seconds": 0.5, "width": 320, "height": 180, "engine": "ffmpeg_motion"}]})
    assert client.post("/api/vyrola/queue/q1/start").status_code == 200
    deadline = time.time() + 20
    while time.time() < deadline:
        if not client.get("/api/vyrola/queue/q1").json()["worker_running"]:
            break
        time.sleep(0.15)
    assert client.get("/api/vyrola/live/q1").json()["job"]["status"] == "done"


# ------------------------------------------------------------------ Lot A3
def test_lot_a3_ui_anchors_and_studio_tail_preserved() -> None:
    html = Path("webapp/index.html").read_text(encoding="utf-8")
    js = Path("webapp/js/home.js").read_text(encoding="utf-8")
    for el_id in (
        "nx-draft-mode", "nx-duck-music", "nx-refs-btn", "nx-inspect-btn",
        "nx-refine-btn", "nx-export-single-pass", "nx-export-hw",
        "nx-live-inspect-btn", "nx-live-resume-btn",
    ):
        assert f'id="{el_id}"' in html, f"missing {el_id}"
    for route in (
        "/api/vyrola/smart-pipeline", "/api/vyrola/parallel/",
        "/api/vyrola/export/batch", "/api/vyrola/export/encoders",
        "/api/vyrola/references", "/api/vyrola/continuity/inspect-pack",
        "/api/vyrola/multilingual/layers", "/api/vyrola/image-engine/preencode",
    ):
        assert route in js, f"home.js not calling {route}"
    tail = html[html.index('<div id="nx-studio"'):]
    assert hashlib.sha256(tail.encode("utf-8")).hexdigest()[:16] == "7e3cac9447d36284"
