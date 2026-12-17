"""MISSION FINALE automated tests — Phases 4, 5 & 6 (bugs, perf, hybrid, brand text, SITEVORYX)."""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from mmv.vyrola import (
    benchmark,
    brand_text,
    cache,
    demo_sitevoryx,
    hybrid_video,
    image_gen,
    models_registry,
    perf_profile,
    smart_install,
)
from mmv.vyrola.video_engines import (
    GenerationRequest,
    fastmetal,
    fastmetal_preencode,
    fastwan,
    ffmpeg_motion,
    phosphene,
    resolve_engine,
    select_video_engine,
)


def _make_fake_fastmetal_checkpoint(root: Path, name: str = "FastMetal-5B-QAD", *, complete: bool = True) -> Path:
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    if complete:
        (d / "mlx_dit.safetensors").write_bytes(b"\x00" * 2048)
        (d / "mlx_dit.json").write_text(json.dumps({"quant": "int8"}), encoding="utf-8")
        (d / "text_encoder").mkdir(exist_ok=True)
        (d / "text_encoder" / "model-00001.safetensors").write_bytes(b"\x00" * 2048)
        (d / "tokenizer").mkdir(exist_ok=True)
        (d / "tokenizer" / "tokenizer_config.json").write_text("{}", encoding="utf-8")
        (d / "vae").mkdir(exist_ok=True)
        (d / "vae" / "diffusion_pytorch_model.safetensors").write_bytes(b"\x00" * 2048)
    return d


def test_fastmetal_detects_ai_engines_and_rejects_empty_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("VYROLA_FASTVIDEO_REPO", raising=False)
    monkeypatch.delenv("VYROLA_FASTMETAL_MODELS", raising=False)
    monkeypatch.delenv("VYROLA_FASTMETAL_MODEL", raising=False)

    repo = tmp_path / "AI-ENGINES" / "FastVideo"
    (repo / "examples" / "inference" / "basic").mkdir(parents=True)
    (repo / "examples" / "inference" / "basic" / "mlx_wan22_generate.py").write_text("# stub\n", encoding="utf-8")
    (repo / ".venv" / "bin").mkdir(parents=True)
    py = repo / ".venv" / "bin" / "python"
    py.write_text("#!/bin/sh\necho 0.2.0\n", encoding="utf-8")
    py.chmod(py.stat().st_mode | stat.S_IEXEC)

    assert fastmetal.find_repo() == repo
    assert fastmetal.find_venv_python(repo) == py

    models_dir = tmp_path / "AI-ENGINES" / "models" / "fastmetal"
    # Empty directory MUST NOT be accepted as a valid checkpoint
    _make_fake_fastmetal_checkpoint(models_dir, "FastMetal-1.3B-QAD", complete=False)
    assert fastmetal.find_local_models() == []

    # Complete checkpoint IS accepted
    _make_fake_fastmetal_checkpoint(models_dir, "FastMetal-5B-QAD", complete=True)
    assert fastmetal.find_local_models() == ["FastMetal-5B-QAD"]

    # models_registry also reports real full size (19.5 GB, Apache-2.0) and downloaded=True
    reg = {m["id"]: m for m in models_registry.list_models(tmp_path)["models"]}
    assert reg["fastmetal_5b_qad"]["downloaded"] is True
    assert reg["fastmetal_5b_qad"]["size_gb"] == pytest.approx(19.5, abs=0.2)
    assert reg["fastmetal_5b_qad"]["commercial_status"] == "ok"
    assert reg["fastmetal_1_3b_qad"]["downloaded"] is False


def test_fastmetal_5b_build_command_matches_upstream_cli(tmp_path):
    eng = fastmetal.FastMetalEngine()
    ckpt = str(_make_fake_fastmetal_checkpoint(tmp_path, "FastMetal-5B-QAD"))
    req = GenerationRequest(
        prompt="A serene minimalist studio",
        seconds=2.0,
        fps=16,
        aspect="9:16",
        resolution="auto",
        mode="turbo",
        seed=42,
        output=str(tmp_path / "out.mp4"),
    )
    cmd = eng.build_command(req, model_root=ckpt, model_key="fastmetal_5b", ram_gb=16.0, metrics_json="/tmp/m.json")
    assert "--mlx-checkpoint" in cmd
    assert "--text-encoder-root" in cmd
    assert "--vae-root" in cmd
    assert "--model-root" not in cmd  # mlx_wan22_generate.py rejects --model-root!
    assert "--num-inference-steps" not in cmd
    assert "--num-frames" in cmd
    nf = int(cmd[cmd.index("--num-frames") + 1])
    assert (nf - 1) % 4 == 0
    w = int(cmd[cmd.index("--width") + 1])
    h = int(cmd[cmd.index("--height") + 1])
    assert w % 32 == 0 and h % 32 == 0
    assert h > w  # 9:16 portrait preserved!
    assert "--decode-backend" in cmd and cmd[cmd.index("--decode-backend") + 1] == "taehv"
    assert "--text-encoder-device" in cmd and cmd[cmd.index("--text-encoder-device") + 1] == "cpu"
    assert "--prompt-cache" in cmd
    assert "--compile" in cmd
    assert "--fast" in cmd and "--fast-factor" in cmd  # turbo mode enables RIFE
    assert "--fast-spatial" not in cmd
    assert "--refine" not in cmd

    # Premium mode disables RIFE by default
    req_prem = GenerationRequest(prompt="Studio", seconds=2.0, fps=16, aspect="16:9", mode="premium", quality="balanced")
    cmd_p = eng.build_command(req_prem, model_root=ckpt, model_key="fastmetal_5b", ram_gb=36.0)
    assert "--fast" not in cmd_p
    assert int(cmd_p[cmd_p.index("--width") + 1]) >= 1280  # 36 GB Mac NOT capped to M2 16 GB!


def test_fastmetal_stderr_objc_filter_and_metrics_parser():
    raw = (
        "objc[1234]: Class AVFFrameReceiver is implemented in both /a/cv2.so and /b/av.so.\n"
        "One of the two will be used. Which one is undefined.\n"
        "Real warning line\n"
    )
    clean, warns = fastmetal.filter_stderr_warnings(raw)
    assert clean == "Real warning line"
    assert len(warns) == 1 and "2" in warns[0]

    m_cold = fastmetal.parse_fastmetal_metrics(
        {"prompt_encode_s": 89.664, "denoise_s": 29.095, "decode_s": 2.281, "peak_gib": 5.994},
        wall_seconds=127.55, model_key="fastmetal_5b", rss_mb=850.0,
    )
    assert m_cold["prompt_cache_hit"] is False
    assert m_cold["run_kind"] == "new_prompt"
    assert m_cold["peak_mlx_gib"] == 5.994

    m_warm = fastmetal.parse_fastmetal_metrics(
        {"prompt_encode_s": 0.12, "denoise_s": 28.9, "decode_s": 2.2},
        wall_seconds=34.0, model_key="fastmetal_5b",
    )
    assert m_warm["prompt_cache_hit"] is True
    assert m_warm["run_kind"] == "cached_prompt"


def test_fastwan_rejects_image_on_t2v_model(tmp_path):
    img = tmp_path / "ref.png"
    Image.new("RGB", (64, 64), (255, 0, 0)).save(img)
    eng = fastwan.FastWanEngine()
    req = GenerationRequest(prompt="test", start_image=str(img))
    with pytest.raises(ValueError, match="T2V-only"):
        eng.build_command(req, model_path=str(tmp_path), model_key="fastwan21_1_3b")
    cmd, env = eng.build_command(req, model_path=str(tmp_path), model_key="fastwan22_5b")
    assert "--image-path" in cmd
    assert env.get("HF_HUB_OFFLINE") == "1"


def test_select_engine_honesty_and_auto_resolution():
    mac_16 = {"family": "mac_apple_silicon", "ram_gb": 16.0, "gpu": {"apple_silicon": True}}
    # Empty models list -> MUST NOT pick fastmetal!
    statuses_empty = [
        {"name": "fastmetal", "installed": True, "running": True, "models": []},
        {"name": "ffmpeg_motion", "installed": True, "running": True, "models": []},
    ]
    assert select_video_engine(mac_16, statuses_list=statuses_empty)["chosen"] == "ffmpeg_motion"

    # With verified model: T2V picks fastmetal, I2V MUST skip fastmetal!
    statuses_ok = [
        {"name": "fastmetal", "installed": True, "running": True, "models": ["FastMetal-5B-QAD"]},
        {"name": "ffmpeg_motion", "installed": True, "running": True, "models": []},
    ]
    assert select_video_engine(mac_16, statuses_list=statuses_ok, require_i2v=False)["chosen"] == "fastmetal"
    assert select_video_engine(mac_16, statuses_list=statuses_ok, require_i2v=True)["chosen"] == "ffmpeg_motion"

    # Native Windows prefers WanGP over WSL2 FastWan when both are ready
    win_nv = {"family": "windows_nvidia", "ram_gb": 32.0, "gpu": {"nvidia_gpus": ["RTX 4090"], "nvidia_vram_gb": 24.0}}
    statuses_win = [
        {"name": "fastwan", "installed": True, "running": True, "models": ["FastWan2.1-T2V-1.3B"]},
        {"name": "wangp", "installed": True, "running": True, "models": ["wan22.safetensors"]},
        {"name": "ffmpeg_motion", "installed": True, "running": True, "models": []},
    ]
    assert select_video_engine(win_nv, statuses_list=statuses_win)["chosen"] == "wangp"

    # resolve_engine("auto") never returns None
    eng, name = resolve_engine("auto")
    assert eng is not None and name == "ffmpeg_motion"


def test_phosphene_parse_resolution_respects_aspects():
    assert phosphene._parse_resolution("720p", 4.0, aspect="9:16")[1] > phosphene._parse_resolution("720p", 4.0, aspect="9:16")[0]
    assert phosphene._parse_resolution("720p", 4.0, aspect="1:1") == (768, 768)
    assert phosphene._parse_resolution("640x352", 4.0) == (640, 352)


def test_ffmpeg_motion_preserves_9_16_and_1_1_dimensions(tmp_path):
    img = tmp_path / "src.png"
    Image.new("RGB", (640, 480), (40, 80, 120)).save(img)
    eng = ffmpeg_motion.FFmpegMotionEngine()
    out_916 = tmp_path / "v916.mp4"
    res = eng.render_clip(img, out_916, seconds=1.0, motion="zoom_in", fps=8, width=360, height=640)
    assert out_916.is_file() and out_916.stat().st_size > 1000
    assert res["resolution"] == "360x640"

    # Probe real frame dimensions via ffmpeg -i stderr (imageio-ffmpeg does not ship ffprobe)
    ff = ffmpeg_motion._ffmpeg()
    probe = subprocess.run([ff, "-i", str(out_916)], capture_output=True, text=True)
    assert "360x640" in probe.stderr


def test_brand_text_guard_overlay_mockup_and_ffmpeg(tmp_path):
    terms = brand_text.extract_protected_terms("Pub pour SITEVORYX — «Votre liberté»")
    assert "SITEVORYX" in terms
    fixed = brand_text.enforce_exact_terms("Découvrez VORYX et sitevorix dès maintenant !", ["SITEVORYX"])
    assert fixed == "Découvrez SITEVORYX et SITEVORYX dès maintenant !"
    chk = brand_text.check_brand_accuracy("Bienvenue chez VORYX", ["SITEVORYX"])
    assert chk["ok"] is False and "SITEVORYX" in chk["corrected"]

    san = brand_text.sanitize_video_prompt_for_clean_text('Studio desk with text: "SITEVORYX"')
    assert "no garbled text" in san["video_prompt"]
    assert "SITEVORYX" in san["overlay_texts"]

    ov = brand_text.render_text_overlay(
        tmp_path / "ov.png", 360, 640,
        brand="SITEVORYX", title="Votre site, votre liberté.", price="Achat unique", cta="Découvrir",
    )
    assert ov.is_file() and Image.open(ov).mode == "RGBA" and Image.open(ov).size == (360, 640)

    shot = tmp_path / "shot.png"
    Image.new("RGB", (640, 400), (20, 24, 34)).save(shot)
    mock = brand_text.render_screen_mockup(shot, tmp_path / "mock.png", 360, 640, device="laptop")
    assert mock.is_file() and Image.open(mock).size == (360, 640)

    # Verify FFmpeg overlay preserves FULL video duration (not truncated to 1 frame!)
    raw = tmp_path / "raw.mp4"
    ffmpeg_motion.FFmpegMotionEngine().render_clip(shot, raw, seconds=2.0, fps=10, width=360, height=640)
    final = tmp_path / "final.mp4"
    brand_text.apply_overlays_ffmpeg(raw, [{"path": str(ov), "start": 0.2, "end": 1.8}], final)
    probe = subprocess.run([ffmpeg_motion._ffmpeg(), "-i", str(final)], capture_output=True, text=True).stderr
    assert "360x640" in probe and "Duration: 00:00:02.0" in probe, probe

    # Apply RGBA overlay onto a real 1s FFmpeg clip
    clip = tmp_path / "base.mp4"
    ffmpeg_motion.FFmpegMotionEngine().render_clip(mock, clip, seconds=1.0, motion="drift", fps=8, width=360, height=640)
    final = tmp_path / "final.mp4"
    brand_text.apply_overlays_ffmpeg(clip, [{"path": str(ov), "start": 0.0, "end": 1.0}], final)
    assert final.is_file() and final.stat().st_size > 1000


def test_image_gen_excludes_non_commercial_and_is_honest(tmp_path):
    with pytest.raises(ValueError, match="excluded"):
        image_gen.generate_image("a cat", tmp_path / "x.png", model_id="flux2-klein-9b")
    res = image_gen.generate_image("a cat", tmp_path / "x.png", model_id="flux2_klein_4b")
    assert res["ok"] is False and res["is_ai_image"] is False
    assert not (tmp_path / "x.png").exists()


def test_hybrid_video_planner_honesty():
    mac_fm = [
        {"name": "fastmetal", "installed": True, "running": True, "models": ["FastMetal-5B-QAD"]},
        {"name": "ffmpeg_motion", "installed": True, "running": True, "models": []},
    ]
    plan = hybrid_video.plan_project_chain(
        [
            {"index": 0, "prompt": "sunrise over ocean"},
            {"index": 1, "image_file": "my_photo.png"},
            {"index": 2, "device_mockup": "laptop"},
        ],
        mode="auto",
        video_statuses=mac_fm,
        image_status={"available": False},
    )
    assert plan["project_strategy"] == "hybrid_montage"
    assert plan["scenes"][0]["strategy"] == "t2v" and plan["scenes"][0]["engine"] == "fastmetal"
    # Scene 1 has an imported image -> MUST NOT route to T2V-only FastMetal!
    assert plan["scenes"][1]["engine"] == "ffmpeg_motion" and plan["scenes"][1]["is_ai_video"] is False
    # Scene 2 is a screenshot mockup -> stays crisp via FFmpeg, not warped by AI
    assert plan["scenes"][2]["strategy"] == "cinematic_image_animation"


def test_perf_profile_and_cache_extensions(tmp_path):
    assert "embedding" in cache.KINDS and "metrics" in cache.KINDS
    empty_est = perf_profile.estimate_scene_seconds(tmp_path, "fastmetal")
    assert empty_est["measured"] is False and empty_est["median_seconds"] is None

    perf_profile.record_measurement(
        tmp_path, "fastmetal",
        {"wall_clock_seconds": 127.5, "text_encode_seconds": 89.6, "prompt_cache_hit": False, "model_key": "fastmetal_5b"},
        resolution="640x352", mode="premium",
    )
    perf_profile.record_measurement(
        tmp_path, "fastmetal",
        {"wall_clock_seconds": 35.0, "text_encode_seconds": 0.1, "prompt_cache_hit": True, "model_key": "fastmetal_5b"},
        resolution="640x352", mode="premium",
    )
    cold = perf_profile.estimate_scene_seconds(tmp_path, "fastmetal", run_kind="new_prompt")
    warm = perf_profile.estimate_scene_seconds(tmp_path, "fastmetal", run_kind="cached_prompt")
    assert cold["median_seconds"] == 127.5
    assert warm["median_seconds"] == 35.0


def test_fastmetal_preencode_cache_inspection_and_offline_env(tmp_path, monkeypatch):
    cdir = tmp_path / "prompt_embeds"
    cdir.mkdir()
    (cdir / "wan22_abc.npy").write_bytes(b"\x00" * 100)
    (cdir / "def.npy").write_bytes(b"\x00" * 100)
    st = fastmetal_preencode.inspect_prompt_cache(cdir)
    assert st["entries"] == 2 and st["wan22_entries"] == 1 and st["wan21_entries"] == 1

    # Verify worker script has valid Python syntax
    compile(fastmetal_preencode._WORKER_SCRIPT, "<preencode_worker>", "exec")


def test_demo_sitevoryx_project_and_api_routes(tmp_path, monkeypatch):
    demo = demo_sitevoryx.build_sitevoryx_demo(tmp_path, aspect="9:16", render_clips=False)
    assert demo["ok"] is True
    assert demo["brand"] == "SITEVORYX"
    assert demo["slogan"] == "SITEVORYX — Votre site professionnel, votre liberté."
    assert demo["scene_count"] == 5
    assert "VORYX" not in demo["description_fr"].replace("SITEVORYX", "")
    assert Path(demo["subtitles_srt"]).is_file()
    assert Path(demo["screenshot_png"]).is_file()

    # Exercise FastAPI routes with engine="auto" (was crashing with Unknown video engine: auto!)
    from fastapi.testclient import TestClient
    from webapp.mondo_web import create_app

    client = TestClient(create_app(home=tmp_path, test_hosts=True))
    r = client.post("/api/vyrola/scene/render", json={
        "project_id": "demo-sitevoryx", "scene_index": 0, "engine": "auto",
        "title": "SITEVORYX", "prompt": "Test", "seconds": 1.0, "fps": 8,
        "width": 360, "height": 640, "aspect": "9:16",
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["engine"] == "ffmpeg_motion"
    assert body["resolution"] == "360x640"
    assert body["output_bytes"] > 1000

    assert client.get("/api/vyrola/performance/profile").status_code == 200
    assert client.get("/api/vyrola/image-gen/status").status_code == 200
    assert client.get("/api/vyrola/engines/fastmetal/cache").status_code == 200
    assert client.post("/api/vyrola/brand-text/check", json={"text": "VORYX", "terms": ["SITEVORYX"]}).json()["corrected"] == "SITEVORYX"
    rep = client.post("/api/vyrola/install/repair")
    assert rep.status_code == 200 and rep.json()["ok"] is True


def test_phase7_to_9_ui_redesign_and_no_truncation():
    root = Path(__file__).resolve().parents[1]
    html = (root / "webapp" / "index.html").read_text(encoding="utf-8")
    css = (root / "webapp" / "nexora.css").read_text(encoding="utf-8")
    js = (root / "webapp" / "js" / "home.js").read_text(encoding="utf-8")

    # Woman-with-headphones background removed from active DOM & CSS
    assert "nx-hero-art" not in html
    assert "hero-studio.webp" not in css

    # Official VYROLA ULTIMATE markers, 4+1 modes, adaptive preview, export pane, wizard button
    for marker in [
        "VYROLA ULTIMATE", "NEXORA MAGIC AI ENGINE", "nx-device-stage", "nx-aspect-pills",
        "nx-pane-4", "nx-expert-panel", "nx-wizard-btn", "nx-load-sitevoryx-btn",
        "MAGIC EXPRESS", "MAGIC TURBO", "MAGIC PREMIUM", "MAGIC CINEMA",
        "nx-scene-switcher", "nx-live-meta",
    ]:
        assert marker in html, f"missing UI marker: {marker}"

    # No scene description truncation bug in home.js
    assert ".slice(0, 120)" not in js
    # No cropping inside player
    assert "object-fit: contain" in css

