"""Tests for VYROLA UNIVERSAL AI ENGINE (Option 1A + Option 1B prep + Lot B fixes)."""
from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _make_stub_fastmetal_env(tmp_path: Path, *, persistent_hook: bool = False,
                             fail_in_worker: bool = False, sleep_s: float = 0.0) -> tuple[Path, Path, Path]:
    """Create a real fake FastVideo repo + fake mlx package on disk for separate-OS-process tests."""
    site = tmp_path / "site"
    mlx_dir = site / "mlx"
    mlx_dir.mkdir(parents=True, exist_ok=True)
    (mlx_dir / "core.py").write_text(
        textwrap.dedent("""
            class _Metal:
                @staticmethod
                def set_memory_limit(v): pass
                @staticmethod
                def set_cache_limit(v): pass
                @staticmethod
                def clear_cache(): pass
            metal = _Metal()
            def set_memory_limit(v): pass
            def set_cache_limit(v): pass
            def clear_cache(): pass
        """),
        encoding="utf-8",
    )
    (mlx_dir / "__init__.py").write_text("from . import core\n", encoding="utf-8")
    (site / "fastvideo.py").write_text("__version__ = '0.0-stub'\n", encoding="utf-8")
    repo = tmp_path / "FastVideo"
    scripts = repo / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    script = scripts / "wan21_mlx.py"
    hook_code = ""
    if persistent_hook:
        hook_code = textwrap.dedent("""
            def run_persistent(argv, model_cache=None):
                import argparse
                from pathlib import Path
                p = argparse.ArgumentParser()
                p.add_argument("--output", required=True)
                args, _ = p.parse_known_args(argv)
                if model_cache is not None:
                    model_cache["dit_loaded"] = True
                Path(args.output).write_bytes(b"PERSIST" * 512)
                return {"dit_resident": True}
        """)
    fail_code = "if os.environ.get('VYROLA_WORKER_ACTIVE') or 'fastmetal_worker' in str(sys.argv[0]): return" if fail_in_worker else ""
    script.write_text(
        textwrap.dedent(f"""\
            import argparse, json, os, sys, time
            from pathlib import Path
            import mlx
            def main():
                p = argparse.ArgumentParser()
                p.add_argument("--output", required=True)
                p.add_argument("--metrics-json", default="")
                p.add_argument("--metrics-file", default="")
                args, _ = p.parse_known_args()
                print("NOISY NON-JSON BANNER THAT MUST NOT BREAK JSONL STDOUT")
                sys.stdout.flush()
                if {sleep_s} > 0:
                    time.sleep({sleep_s})
                {fail_code}
                Path(args.output).write_bytes(b"MP4DATA" * 512)
                print("denoise: 1.25 s")
                print("vae decode: 0.40 s")
        """) + "\n" + hook_code + "\nif __name__ == '__main__':\n    main()\n",
        encoding="utf-8",
    )
    model_dir = tmp_path / "models" / "FastMetal-1.3B-QAD"
    model_dir.mkdir(parents=True, exist_ok=True)
    (model_dir / "config.json").write_text('{"model": "stub"}', encoding="utf-8")
    return site, repo, script


# ---------------------------------------------------------------------------
# 1. Real separate-OS-process FastMetalWorkerClient + FastMetalEngine wiring
# ---------------------------------------------------------------------------
def test_real_fastmetal_worker_two_jobs_cold_warm_and_stdout_isolation(tmp_path: Path, monkeypatch):
    from mmv.vyrola.video_engines.fastmetal_worker import FastMetalWorkerClient

    site, repo, script = _make_stub_fastmetal_env(tmp_path, persistent_hook=False)
    monkeypatch.setenv("PYTHONPATH", f"{site}{os.pathsep}{REPO}")
    client = FastMetalWorkerClient()
    try:
        st = client.start(sys.executable, repo=repo, ram_gb=16.0)
        assert st["ok"] is True
        pid0 = st["pid"]
        assert isinstance(pid0, int) and pid0 != os.getpid()

        out1 = tmp_path / "j1.mp4"
        r1 = client.send({
            "cmd": "generate", "script_path": str(script), "model_root": str(tmp_path),
            "family": "wan21", "cwd": str(repo), "cli_args": ["--output", str(out1)],
            "output_path": str(out1), "fast_rife": False,
        }, timeout=20)
        assert r1["ok"] is True
        assert out1.is_file() and out1.stat().st_size >= 1024
        assert r1["worker_pid"] == pid0
        assert r1["warm_runtime"] is False
        # Honest status: upstream mod.main() does NOT keep DiT weights resident!
        assert r1["dit_resident"] is False
        assert "NOISY NON-JSON BANNER" in r1["log_tail"]

        out2 = tmp_path / "j2.mp4"
        r2 = client.send({
            "cmd": "generate", "script_path": str(script), "model_root": str(tmp_path),
            "family": "wan21", "cwd": str(repo), "cli_args": ["--output", str(out2)],
            "output_path": str(out2), "fast_rife": False,
        }, timeout=20)
        assert r2["ok"] is True
        assert r2["worker_pid"] == pid0
        assert r2["warm_runtime"] is True
        assert r2["run_kind"] == "warm"
        assert r2["dit_resident"] is False

        # Ping reports runtime_warm=True, dit_resident=False honestly.
        ping = client.send({"cmd": "ping"}, timeout=5)
        assert ping["ok"] is True
        assert ping["runtime_warm"] is True
        assert ping["dit_resident"] is False
    finally:
        assert client.stop() is True


def test_real_fastmetal_worker_persistent_hook_reports_dit_resident(tmp_path: Path, monkeypatch):
    from mmv.vyrola.video_engines.fastmetal_worker import FastMetalWorkerClient

    site, repo, script = _make_stub_fastmetal_env(tmp_path, persistent_hook=True)
    monkeypatch.setenv("PYTHONPATH", f"{site}{os.pathsep}{REPO}")
    client = FastMetalWorkerClient()
    try:
        assert client.start(sys.executable, repo=repo, ram_gb=16.0)["ok"] is True
        out1 = tmp_path / "p1.mp4"
        r1 = client.send({
            "cmd": "generate", "script_path": str(script), "model_root": str(tmp_path),
            "family": "wan21", "cwd": str(repo), "cli_args": ["--output", str(out1)],
            "output_path": str(out1), "fast_rife": False,
        }, timeout=20)
        assert r1["ok"] is True
        assert r1["dit_resident"] is True
    finally:
        client.stop()


def test_real_fastmetal_worker_stop_cancels_without_deadlock(tmp_path: Path, monkeypatch):
    from mmv.vyrola.video_engines.fastmetal_worker import FastMetalWorkerClient

    site, repo, script = _make_stub_fastmetal_env(tmp_path, sleep_s=15.0)
    monkeypatch.setenv("PYTHONPATH", f"{site}{os.pathsep}{REPO}")
    client = FastMetalWorkerClient()
    assert client.start(sys.executable, repo=repo, ram_gb=16.0)["ok"] is True
    out1 = tmp_path / "cancel.mp4"
    res_box: dict = {}

    def _run():
        res_box["r"] = client.send({
            "cmd": "generate", "script_path": str(script), "model_root": str(tmp_path),
            "family": "wan21", "cwd": str(repo), "cli_args": ["--output", str(out1)],
            "output_path": str(out1), "fast_rife": False,
        }, timeout=30)

    th = threading.Thread(target=_run)
    th.start()
    time.sleep(0.35)
    t0 = time.monotonic()
    stopped = client.stop()
    th.join(timeout=5.0)
    dt = time.monotonic() - t0
    assert stopped is True
    assert not th.is_alive(), "stop() deadlocked or failed to wake send()"
    assert dt < 4.0
    assert res_box["r"]["ok"] is False


def test_fastmetal_engine_generate_worker_and_lota_fallback(tmp_path: Path, monkeypatch):
    from mmv.vyrola.video_engines import fastmetal, fastmetal_worker
    from mmv.vyrola.video_engines.base import EngineStatus, GenerationRequest

    site, repo, script = _make_stub_fastmetal_env(tmp_path, persistent_hook=False)
    model_dir = tmp_path / "models" / "FastMetal-1.3B-QAD"
    monkeypatch.setenv("PYTHONPATH", f"{site}{os.pathsep}{REPO}")
    monkeypatch.delenv("VYROLA_FASTMETAL_WORKER", raising=False)
    fastmetal_worker.stop_fastmetal_worker()

    eng = fastmetal.FastMetalEngine()
    monkeypatch.setattr(eng, "detect", lambda: EngineStatus(
        name="fastmetal", label="FastMetal", status="installed_untested",
        installed=True, running=False, models=["FastMetal-1.3B-QAD"],
        license_note_en="Apache-2.0", license_note_fr="Apache-2.0",
        detail_en="stub", detail_fr="stub",
    ))
    monkeypatch.setattr(eng, "resolve_model_root", lambda key="": str(model_dir))
    monkeypatch.setattr(fastmetal, "find_repo", lambda: repo)
    monkeypatch.setattr(fastmetal, "find_venv_python", lambda r=None: Path(sys.executable))
    monkeypatch.setattr(fastmetal, "find_script", lambda r, s: script)
    monkeypatch.setattr(eng, "build_command", lambda req, python_exe="", script_path="", **kw: [str(python_exe), str(script_path), "--output", str(req.output)])
    import mmv.nexora.resources as nx_res
    monkeypatch.setattr(nx_res, "total_ram_gb", lambda: 16.0)

    # 1. Explicit Lot A subprocess via use_worker=False
    out_lota = tmp_path / "lota.mp4"
    req_lota = GenerationRequest(prompt="test sunset", seconds=1.0, output=str(out_lota), engine_options={"use_worker": False})
    try:
        r_lota = eng.generate(req_lota)
    finally:
        eng.unload()
    assert r_lota.ok, r_lota
    assert r_lota.measured["execution_mode"] == "subprocess_lota"
    assert "stage_timings" in r_lota.measured

    # 2. VYROLA_FASTMETAL_WORKER=0 also forces Lot A subprocess
    monkeypatch.setenv("VYROLA_FASTMETAL_WORKER", "0")
    r_env = eng.generate(GenerationRequest(prompt="test sunset", seconds=1.0, output=str(tmp_path / "env_lota.mp4")))
    assert r_env.ok and r_env.measured["execution_mode"] == "subprocess_lota"
    monkeypatch.delenv("VYROLA_FASTMETAL_WORKER", raising=False)

    # 3. Default worker mode
    out_w = tmp_path / "worker.mp4"
    r_w = eng.generate(GenerationRequest(prompt="test sunset", seconds=1.0, output=str(out_w)))
    try:
        assert r_w.ok, r_w
        assert r_w.measured["execution_mode"] == "persistent_worker"
        assert isinstance(r_w.measured.get("worker_pid"), int)
    finally:
        eng.unload()

    # 4. Worker failure -> auto-fallback to Lot A subprocess
    out_fb = tmp_path / "fb.mp4"
    monkeypatch.setattr(fastmetal_worker.FastMetalWorkerClient, "send",
                        lambda self, req, timeout=1800: {"ok": False, "error": "simulated_crash", "fallback_cli": True})
    try:
        r_fb = eng.generate(GenerationRequest(prompt="test sunset", seconds=1.0, output=str(out_fb)))
        assert r_fb.ok, r_fb
        assert r_fb.measured["execution_mode"] == "subprocess_fallback_lota"
        assert any("Lot A" in w for w in r_fb.warnings)
    finally:
        eng.unload()


# ---------------------------------------------------------------------------
# 2. stable-diffusion.cpp (Option 1A) + LightX2V (Option 1B)
# ---------------------------------------------------------------------------
def test_sd_cpp_alignment_sizes_reuse_and_command(tmp_path: Path, monkeypatch):
    from mmv.vyrola.video_engines import sd_cpp
    from mmv.vyrola.video_engines.base import GenerationRequest

    assert sd_cpp.align_wan_frames(5.0, 24) == 121
    assert sd_cpp.align_wan_frames(2.0, 24) == 49
    assert sd_cpp.align_wan_frames(1.0, 16) == 17
    assert sd_cpp.align_wan_frames(0.05, 24) == 1

    assert sd_cpp.align_dimensions(0, 0, aspect="16:9", mode="auto", ram_gb=16) == (832, 480)
    assert sd_cpp.align_dimensions(0, 0, aspect="9:16", mode="auto", ram_gb=16) == (480, 832)
    assert sd_cpp.align_dimensions(0, 0, aspect="16:9", mode="cinema", ram_gb=64) == (1280, 704)
    w, h = sd_cpp.align_dimensions(850, 490)
    assert w % 32 == 0 and h % 32 == 0

    # Exact download sizes when empty
    empty = {"diffusion_models": [], "text_encoders": [], "vaes": []}
    p_q5 = sd_cpp.compute_download_plan(empty, t5_quant="Q5_K_M", has_binary=False)
    p_q4 = sd_cpp.compute_download_plan(empty, t5_quant="Q4_K_M", has_binary=False)
    p_q8 = sd_cpp.compute_download_plan(empty, t5_quant="Q8_0", has_binary=False)
    assert p_q5["weights_only_gb_decimal"] == 9.70
    assert p_q4["weights_only_gb_decimal"] == 9.21
    assert p_q8["weights_only_gb_decimal"] == 11.59
    assert p_q5["auto_download"] is False and p_q5["requires_user_confirmation"] is True

    # Reuse: having wan2.2_vae drops 1.41 GB
    with_vae = {"diffusion_models": [], "text_encoders": [], "vaes": [{"name": "wan2.2_vae.safetensors"}]}
    p_reuse = sd_cpp.compute_download_plan(with_vae, t5_quant="Q5_K_M", has_binary=True)
    assert p_reuse["weights_only_gb_decimal"] == 8.29

    # Asset scan ignores 0-byte stubs, detects valid weights, flags sharded diffusers honestly
    monkeypatch.setenv("VYROLA_SD_CPP_MODELS", str(tmp_path))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "empty_home"))
    (tmp_path / "zero.gguf").write_bytes(b"")
    (tmp_path / "FastWan2.2-TI2V-5B-Q6_K.gguf").write_bytes(b"X" * 2048)
    (tmp_path / "umt5-xxl-encoder-Q5_K_M.gguf").write_bytes(b"Y" * 2048)
    (tmp_path / "wan2.2_vae.safetensors").write_bytes(b"Z" * 2048)
    fm_vae = tmp_path / "FastMetal-5B-QAD" / "vae"
    fm_vae.mkdir(parents=True)
    (fm_vae / "diffusion_pytorch_model.safetensors").write_bytes(b"V" * 2048)
    scan = sd_cpp.scan_local_assets()
    assert scan["ready"] is True
    assert scan["diffusion_models"][0]["preset"] == "fastwan22_ti2v_5b"
    assert len(scan["non_reusable_existing"]) == 1

    # CLI builder: omits -n at CFG 1.0, includes -n at CFG 6.0, includes -i for I2V
    eng = sd_cpp.SdCppEngine()
    cmd_dist = eng.build_command(
        GenerationRequest(prompt="hero walks", start_image="/tmp/ref.png", seconds=2.0,
                          output="/tmp/o.mp4", engine_options={"negative_prompt": "logo"}),
        sd_cli="/usr/local/bin/sd-cli", diffusion_model="/m.gguf", text_encoder="/t5.gguf",
        vae="/vae.safetensors", preset_key="fastwan22_ti2v_5b", ram_gb=16.0,
    )
    assert "-M" in cmd_dist and "vid_gen" in cmd_dist
    assert "-i" in cmd_dist and "/tmp/ref.png" in cmd_dist
    assert "--offload-to-cpu" in cmd_dist
    assert "-n" not in cmd_dist

    cmd_base = eng.build_command(
        GenerationRequest(prompt="hero walks", seconds=2.0, output="/tmp/o.mp4",
                          engine_options={"negative_prompt": "logo"}),
        sd_cli="/usr/local/bin/sd-cli", diffusion_model="/m.gguf", text_encoder="/t5.gguf",
        vae="/vae.safetensors", preset_key="wan22_ti2v_5b", ram_gb=64.0,
    )
    assert "-n" in cmd_base and "logo" in cmd_base
    assert "--offload-to-cpu" not in cmd_base

    # Backends never claim runtime_verified without a real GPU run
    binfo = sd_cpp.detect_backends(None, profile={"system": "Darwin", "machine": "arm64", "gpu": {"apple_silicon": True}})
    assert binfo["recommended_backend"] == "metal"
    assert all(v["runtime_verified"] is False for v in binfo["backends"].values())


def test_sd_cpp_generate_with_stub_binary(tmp_path: Path, monkeypatch):
    from mmv.vyrola.video_engines import sd_cpp
    from mmv.vyrola.video_engines.base import GenerationRequest

    args_log = tmp_path / "args.json"
    fake_cli = tmp_path / "sd-cli"
    fake_cli.write_text(
        f"#!{sys.executable}\n" + textwrap.dedent(f"""\
            import json, sys
            from pathlib import Path
            Path({str(args_log)!r}).write_text(json.dumps(sys.argv[1:]))
            if "--help" in sys.argv:
                print("-M vid_gen --video-frames --fps -i --init-img")
                sys.exit(0)
            if "--version" in sys.argv:
                print("sd-cli stub 1.0")
                sys.exit(0)
            out = sys.argv[sys.argv.index("-o") + 1]
            Path(out).write_bytes(b"SDCPP_MP4" * 256)
        """),
        encoding="utf-8",
    )
    fake_cli.chmod(fake_cli.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("VYROLA_SD_CPP_BIN", str(fake_cli))
    monkeypatch.setenv("VYROLA_SD_CPP_MODELS", str(tmp_path))
    (tmp_path / "FastWan2.2-TI2V-5B-Q6_K.gguf").write_bytes(b"X" * 2048)
    (tmp_path / "umt5-xxl-encoder-Q5_K_M.gguf").write_bytes(b"Y" * 2048)
    (tmp_path / "wan2.2_vae.safetensors").write_bytes(b"Z" * 2048)
    ref = tmp_path / "ref.png"
    ref.write_bytes(b"PNG" * 64)
    out = tmp_path / "out.mp4"

    eng = sd_cpp.SdCppEngine()
    assert eng.detect().installed is True
    res = eng.generate(GenerationRequest(prompt="car drives smoothly", start_image=str(ref), seconds=1.0, output=str(out)))
    assert res.ok is True, res
    assert res.motion_kind == "ai"
    assert res.measured["is_true_i2v"] is True
    assert out.is_file() and out.stat().st_size > 100
    argv = json.loads(args_log.read_text())
    assert "-i" in argv and str(ref) in argv


def test_lightx2v_optional_and_platform_honesty(monkeypatch):
    from mmv.vyrola.video_engines import lightx2v
    from mmv.vyrola.video_engines.base import GenerationRequest

    eng = lightx2v.LightX2VEngine()
    assert eng.capabilities()["optional"] is True
    monkeypatch.setattr(lightx2v.platform, "system", lambda: "Darwin")
    assert eng.detect().status == "incompatible"
    monkeypatch.setattr(lightx2v.platform, "system", lambda: "Linux")
    monkeypatch.setattr(lightx2v, "_has_nvidia", lambda: False)
    assert eng.detect().status == "incompatible"
    monkeypatch.setattr(lightx2v, "_has_nvidia", lambda: True)
    monkeypatch.setattr(lightx2v, "find_lightx2v_python", lambda: None)
    assert eng.detect().status == "not_installed"

    cmd = eng.build_command(
        GenerationRequest(prompt="dancer", start_image="/tmp/a.png", output="/tmp/o.mp4"),
        python_exe="/opt/py", model_path="/models/wan", config_json="/tmp/c.json",
    )
    assert "--task" in cmd and "i2v" in cmd and "--image_path" in cmd


# ---------------------------------------------------------------------------
# 3. Universal selector, licenses, registry & continuity pipeline
# ---------------------------------------------------------------------------
def test_universal_selector_across_platforms():
    from mmv.vyrola.video_engines.universal_engine import select_universal_engine

    all_ready = [
        {"name": "fastmetal", "status": "installed_untested", "installed": True, "models": ["FastMetal-1.3B"]},
        {"name": "sd_cpp", "status": "installed_untested", "installed": True, "models": ["fastwan22_ti2v_5b:Q6_K"]},
        {"name": "lightx2v", "status": "installed_untested", "installed": True, "models": ["Wan2.2"]},
        {"name": "wangp", "status": "installed_untested", "installed": True, "models": ["wan22"]},
        {"name": "ffmpeg_motion", "status": "operational", "installed": True, "models": ["builtin"]},
    ]
    mac16 = {"family": "mac_apple_silicon", "ram_gb": 16, "gpu": {"apple_silicon": True}}
    assert select_universal_engine(profile=mac16, statuses_list=all_ready, require_i2v=False)["chosen_engine"] == "fastmetal"
    assert "fastmetal_lota" in select_universal_engine(profile=mac16, statuses_list=all_ready, require_i2v=False)["fallback_chain"]
    # True I2V on Mac NEVER selects FastMetal T2V-only!
    assert select_universal_engine(profile=mac16, statuses_list=all_ready, require_i2v=True)["chosen_engine"] == "sd_cpp"
    assert select_universal_engine(profile=mac16, statuses_list=all_ready, priority="continuity", scene_count=2)["chosen_engine"] == "sd_cpp"
    # Without sd_cpp/mlx/phosphene, continuity falls back honestly to ffmpeg_motion (never FastMetal!)
    only_fm = [s for s in all_ready if s["name"] in ("fastmetal", "ffmpeg_motion")]
    fb = select_universal_engine(profile=mac16, statuses_list=only_fm, require_i2v=True)
    assert fb["chosen_engine"] == "ffmpeg_motion" and fb["is_ai_video"] is False
    # Windows NVIDIA 24 GB -> lightx2v; 8 GB -> sd_cpp (not lightx2v)
    rtx24 = {"family": "windows_nvidia", "ram_gb": 64, "gpu": {"nvidia_gpus": ["RTX 4090"], "nvidia_vram_gb": 24}}
    rtx8 = {"family": "windows_nvidia", "ram_gb": 32, "gpu": {"nvidia_gpus": ["RTX 4060"], "nvidia_vram_gb": 8}}
    amd = {"family": "windows_amd", "ram_gb": 32, "gpu": {"amd_gpus": ["RX 7800 XT"], "amd_vram_gb": 16}}
    assert select_universal_engine(profile=rtx24, statuses_list=all_ready, require_i2v=True)["chosen_engine"] == "lightx2v"
    assert select_universal_engine(profile=rtx8, statuses_list=all_ready, require_i2v=True)["chosen_engine"] == "sd_cpp"
    assert select_universal_engine(profile=amd, statuses_list=all_ready, require_i2v=True)["chosen_engine"] == "sd_cpp"
    # Mac 8 GB & CPU-only -> ffmpeg_motion
    assert select_universal_engine(profile={"family": "mac_apple_silicon", "ram_gb": 8, "gpu": {}}, statuses_list=all_ready)["chosen_engine"] == "ffmpeg_motion"
    assert select_universal_engine(profile={"family": "linux_cpu", "ram_gb": 32, "gpu": {}}, statuses_list=all_ready)["chosen_engine"] == "ffmpeg_motion"


def test_models_registry_licenses_and_continuity_selection(tmp_path: Path):
    from mmv.vyrola.continuity_pipeline import select_best_i2v_for_continuity
    from mmv.vyrola.models_registry import MODEL_REGISTRY, confirm_download

    by_id = {m["id"]: m for m in MODEL_REGISTRY}
    for ok_id in ("fastwan22_ti2v_5b_gguf", "umt5_xxl_encoder_q5_gguf", "wan22_ti2v_5b_vae", "lightx2v_wan22_nvidia"):
        assert by_id[ok_id]["commercial_status"] == "ok"
    assert by_id["hunyuan_video_1_5"].get("blocked") is True
    with pytest.raises(ValueError):
        confirm_download(tmp_path, "hunyuan_video_1_5", confirmed=True)

    st_sd = [{"name": "sd_cpp", "installed": True, "status": "installed_untested"}]
    assert select_best_i2v_for_continuity(ram_gb=16, family="mac_apple_silicon", statuses=st_sd)["engine"] == "sd_cpp_fastwan22_ti2v_5b"
    st_lx = [{"name": "lightx2v", "installed": True, "status": "installed_untested"}]
    assert select_best_i2v_for_continuity(ram_gb=32, family="windows_nvidia", statuses=st_lx)["engine"] == "lightx2v_wan22_i2v"
    assert select_best_i2v_for_continuity(ram_gb=16, family="mac_apple_silicon", statuses=[])["is_ai_video"] is False


# ---------------------------------------------------------------------------
# 4. End-to-end API: StageProfiler + S1/S2/Final verification + universal routes
# ---------------------------------------------------------------------------
def test_e2e_api_multiscene_verify_outputs_and_profiler(tmp_path: Path):
    from fastapi.testclient import TestClient
    from webapp.mondo_web import create_app

    client = TestClient(create_app(home=tmp_path, test_hosts=True))

    # Universal routes respond cleanly
    ov = client.get("/api/vyrola/universal-engine").json()
    assert ov["brand"] == "VYROLA UNIVERSAL AI ENGINE"
    assert ov["sd_cpp_download_plan_recommended_q5"]["auto_download"] is False
    assert ov["lightx2v_option_1b"]["optional"] is True
    assert client.get("/api/vyrola/engines/sd-cpp/status").status_code == 200
    assert client.get("/api/vyrola/engines/lightx2v/status").status_code == 200
    sel = client.post("/api/vyrola/universal-engine/select", json={"mode": "auto", "priority": "balanced"}).json()
    assert "chosen_engine" in sel

    # 2-scene parallel run with real FFmpeg (ffmpeg_motion) + prep_seconds=12.0
    pid = "proj-uni-test"
    r = client.post(f"/api/vyrola/parallel/{pid}/run", json={
        "title": "Test Universel",
        "mode": "express",
        "engine": "ffmpeg_motion",
        "aspect": "16:9", "width": 320, "height": 180, "fps": 12,
        "prep_seconds": 12.0,
        "needs_images": False, "needs_video": True, "include_final_assembly": True,
        "credits_text": "",
        "scenes": [
            {"scene_id": "sc-001", "index": 0, "prompt": "blue ocean", "seconds": 1.2},
            {"scene_id": "sc-002", "index": 1, "prompt": "red desert", "seconds": 1.2},
        ],
    })
    assert r.status_code == 200, r.text
    assert r.json().get("profile_run_id")

    deadline = time.monotonic() + 30.0
    live_job = {}
    while time.monotonic() < deadline:
        live_job = client.get(f"/api/vyrola/live/{pid}").json().get("job") or {}
        if live_job.get("status") in ("done", "failed") and live_job.get("outputs_verified"):
            break
        time.sleep(0.15)
    assert live_job.get("status") == "done", live_job
    assert live_job.get("prep_s", 0) >= 12.0
    assert live_job.get("elapsed_s", 0) >= live_job.get("prep_s", 0)
    assert live_job.get("profile_run_id")
    assert "video_render" in (live_job.get("stage_summary") or {})
    assert "montage_mux" in (live_job.get("stage_summary") or {})

    ver = client.get(f"/api/vyrola/projects/{pid}/verify-outputs").json()
    assert ver["ok"] is True, ver
    assert ver["scene_count"] == 2
    assert ver["scenes"][0]["file"] != ver["scenes"][1]["file"]
    assert ver["final"]["distinct_from_scenes"] is True
    assert ver["final"]["duration_s"] >= 2.0


# ---------------------------------------------------------------------------
# 5. UI, NEON #nx-studio tail & 12-locale preservation
# ---------------------------------------------------------------------------
def test_neon_ui_and_12_locales_preserved():
    html = (REPO / "webapp" / "index.html").read_text(encoding="utf-8")
    tail = html[html.index('<div id="nx-studio"'):]
    assert len(tail) == 132453
    assert hashlib.sha256(tail.encode()).hexdigest()[:16] == "7e3cac9447d36284"
    for val in ('value="fastmetal_lota"', 'value="sd_cpp"', 'value="lightx2v"'):
        assert val in html

    locales_dir = REPO / "mmv" / "vyrola" / "locales"
    files = sorted(locales_dir.glob("*.json"))
    assert len(files) == 12
    ref_keys = set(json.loads(files[0].read_text(encoding="utf-8")).keys())
    assert len(ref_keys) == 358
    for f in files[1:]:
        assert set(json.loads(f.read_text(encoding="utf-8")).keys()) == ref_keys

    home_js = (REPO / "webapp" / "js" / "home.js").read_text(encoding="utf-8")
    assert "if (needsImages && uniquePrompts.length >= 2)" in home_js
