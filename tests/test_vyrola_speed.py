"""Tests for Chantier 1 — Vitesse (TURBO, compile guard, RIFE, segments, upscaler, bench-speed)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest import mock

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from mmv.vyrola import perf_profile, speed_segments, upscale
from mmv.vyrola.video_engines.base import GenerationRequest
from mmv.vyrola.video_engines.fastmetal import parse_stage_timings, plan_fastmetal_run
from mmv.vyrola.video_engines.fastwan import parse_fastwan_stage_timings, plan_fastwan_run
from mmv.vyrola.video_engines.mlx_video import MlxVideoEngine


def test_fastmetal_turbo_and_compile_only_multi_scene():
    req_single = GenerationRequest(
        prompt="car", seconds=5.0, mode="turbo", resolution="720p", aspect="16:9",
        engine_options={"compile_only_multi_scene": True, "scene_count": 1},
    )
    p1 = plan_fastmetal_run(req_single, ram_gb=16.0, pressure_level="normal", swap_used_mb=0.0)
    assert p1["model_key"] == "fastmetal_1_3b"
    assert (p1["width"], p1["height"]) == (640, 352)
    assert p1["compile_dit"] is False
    assert p1["decode_backend"] == "taehv"
    assert p1["fast_rife"] is True

    req_multi = GenerationRequest(
        prompt="car", seconds=5.0, mode="turbo", resolution="720p", aspect="16:9",
        engine_options={"compile_only_multi_scene": True, "scene_count": 3},
    )
    p3 = plan_fastmetal_run(req_multi, ram_gb=16.0, pressure_level="normal", swap_used_mb=0.0)
    assert p3["compile_dit"] is True


def test_fastmetal_reduced_fps_rife_and_no_double_interp_and_premium_untouched():
    req = GenerationRequest(
        prompt="car", seconds=4.0, mode="turbo",
        engine_options={"reduced_fps_rife": "12_to_24"},
    )
    p = plan_fastmetal_run(req, ram_gb=16.0, pressure_level="normal")
    assert p["fps"] == 12 and p["fast_rife"] is True and p["fast_factor"] == 2 and p["target_fps"] == 24

    req_guard = GenerationRequest(
        prompt="car", seconds=4.0, mode="turbo",
        engine_options={"reduced_fps_rife": "12_to_24", "already_interpolated": True},
    )
    pg = plan_fastmetal_run(req_guard, ram_gb=16.0, pressure_level="normal")
    assert pg["fast_rife"] is False

    # PREMIUM must NEVER be throttled by reduced_fps_rife or compile_only_multi_scene
    req_prem = GenerationRequest(
        prompt="car", seconds=5.0, mode="premium", resolution="720p", fps=24,
        engine_options={"reduced_fps_rife": "6_to_24", "compile_only_multi_scene": True, "scene_count": 1},
    )
    pp = plan_fastmetal_run(req_prem, ram_gb=36.0, pressure_level="normal")
    assert pp["fps"] == 24 and pp["compile_dit"] is True and pp["fast_rife"] is False


def test_fastmetal_swap_warning_and_unified_stage_timings():
    req = GenerationRequest(prompt="x", seconds=3.0, mode="auto")
    p = plan_fastmetal_run(req, ram_gb=16.0, pressure_level="normal", swap_used_mb=3072.0)
    assert p["swap_warning"] is True
    log = (
        "text encoder load 1.2s\nprompt encode 0.4s\ndit load 2.5s\n"
        "mlx compile 4.1s\ndenoise 18.0s\nvae decode 3.3s\nrife 2x 1.1s\nupscale 0.8s\nsaved in 0.2s\n"
    )
    t_mac = parse_stage_timings(log)
    t_nv = parse_fastwan_stage_timings(log)
    assert t_mac["compile"] == 4.1 and t_mac["upscale"] == 0.8
    assert t_nv == t_mac
    norm = perf_profile.normalize_stage_timings(t_mac)
    assert set(norm.keys()) == set(perf_profile.UNIFIED_STAGE_KEYS)


def test_fastwan_plan_turbo_fp8_vs_fp16():
    req = GenerationRequest(prompt="car", seconds=5.0, mode="turbo", engine_options={"reduced_fps_rife": "12_to_24"})
    p4090 = plan_fastwan_run(req, vram_gb=24.0, compute_sm=89)
    assert p4090["precision"] == "fp8" and p4090["fps"] == 12 and p4090["rife_factor"] == 2 and (p4090["width"], p4090["height"]) == (640, 352)
    p3060 = plan_fastwan_run(req, vram_gb=12.0, compute_sm=86)
    assert p3060["precision"] == "bf16" and (p3060["width"], p3060["height"]) == (640, 352)
    p2080 = plan_fastwan_run(req, vram_gb=8.0, compute_sm=75)
    assert p2080["precision"] == "fp16"


def test_mlx_video_uses_engine_options_and_output():
    eng = MlxVideoEngine()
    req = GenerationRequest(prompt="hi", output="/tmp/x.mp4", engine_options={})
    with mock.patch.object(eng, "detect") as md:
        md.return_value = mock.Mock(installed=True, models=["Wan2.2"])
        res = eng.generate(req)
    assert res.ok is False and "expérimental" in res.message_fr.lower()


def test_speed_segments_split_and_real_ffmpeg_join_and_upscale(tmp_path: Path):
    assert speed_segments.split_scene_segments(2.5) == [2.5]
    segs = speed_segments.split_scene_segments(5.0)
    assert len(segs) == 2 and all(2.0 <= s <= 3.0 for s in segs) and abs(sum(segs) - 5.0) < 0.05
    segs8 = speed_segments.split_scene_segments(8.0)
    assert len(segs8) == 3 and abs(sum(segs8) - 8.0) < 0.05

    from mmv.vyrola.montage import _ffmpeg
    ff = _ffmpeg()
    clips = []
    for i, col in enumerate(("0x223344", "0x443322")):
        c = tmp_path / f"seg{i}.mp4"
        subprocess.run(
            [ff, "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={col}:s=320x180:d=1.0:r=24",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", str(c)], check=True,
        )
        clips.append(c)
    last_png = speed_segments.extract_last_frame(clips[0], tmp_path / "last.png")
    assert last_png.is_file() and last_png.stat().st_size > 100

    out_copy = tmp_path / "joined_copy.mp4"
    rc = speed_segments.join_segments(clips, out_copy, width=320, height=180, fps=24, supports_i2v=True, hardware=False)
    assert rc["ok"] and out_copy.is_file()

    out_xf = tmp_path / "joined_xf.mp4"
    rx = speed_segments.join_segments(clips, out_xf, width=320, height=180, fps=24, supports_i2v=False, crossfade_s=0.15, hardware=False)
    assert rx["ok"] and rx["method"] == "xfade" and out_xf.is_file()

    out_up = tmp_path / "upscaled.mp4"
    with mock.patch.object(upscale, "_find_realesrgan", return_value=None):
        ru = upscale.single_pass_scale_and_encode(clips[0], out_up, width=640, height=360, fps=24, upscaler="quality_ai", hardware=False)
    assert ru["ok"] and ru["upscaler_used"] == "fast_lanczos" and ru["warning"] and out_up.is_file()


def test_speed_api_endpoints(tmp_path: Path):
    from webapp.mondo_web import create_app
    app = create_app(home=tmp_path, test_hosts=True)
    client = TestClient(app)
    r_up = client.get("/api/vyrola/upscalers")
    assert r_up.status_code == 200 and len(r_up.json()["choices"]) == 2
    r_bd = client.get("/api/vyrola/perf/breakdown/proj-none")
    assert r_bd.status_code == 200 and r_bd.json()["measured"] is False
    assert len(r_bd.json()["breakdown"]) == len(perf_profile.UNIFIED_STAGE_KEYS)
    r_est = client.post("/api/vyrola/speed/estimate", json={"engine": "fastmetal", "mode": "turbo", "scene_count": 3})
    assert r_est.status_code == 200 and r_est.json()["plan"]["model_key"] == "fastmetal_1_3b"


def test_bench_speed_cli_generates_json_and_html(tmp_path: Path):
    out_json = tmp_path / "ab.json"
    out_html = tmp_path / "ab.html"
    import sys
    proc = subprocess.run(
        [sys.executable, "tools/bench-speed.py", "--engine", "ffmpeg_motion",
         "--seconds", "1.0", "--runs", "1", "--out", str(out_json), "--html", str(out_html)],
        capture_output=True, text=True, check=True,
    )
    assert "BENCH_SPEED_OK" in proc.stdout
    data = json.loads(out_json.read_text(encoding="utf-8"))
    assert data["gpu_executed"] is False and "turbo" in data["profiles"] and "current" in data["profiles"]
    html_txt = out_html.read_text(encoding="utf-8")
    assert "data:image/png;base64," in html_txt and "PAS" in html_txt
