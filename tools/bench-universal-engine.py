#!/usr/bin/env python3
"""Reproducible benchmark harness for VYROLA UNIVERSAL AI ENGINE.

IMPORTANT HONESTY NOTE:
- Default mode measures **real OS process startup / import overhead** (stubbed ``mlx``
  & FastVideo script), **universal selector logic**, and **real FFmpeg multi-scene
  assembly** on CPU. It explicitly sets ``gpu_executed: false`` and MUST NOT be
  reported as GPU denoising speedup.
- On a real Mac Apple Silicon / NVIDIA / AMD machine, pass ``--real-fastmetal`` or
  ``--real-sd-cpp`` (not yet automated here without installed weights) to record real
  wall-clock and per-stage timings into ``StageProfiler``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
import textwrap
import time
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))


def bench_worker_vs_subprocess(*, jobs: int = 3, import_delay_s: float = 0.12, gen_delay_s: float = 0.02) -> dict[str, Any]:
    """Compare real persistent FastMetalWorkerClient vs fresh Lot A subprocess.Popen."""
    from mmv.vyrola.video_engines.fastmetal_worker import FastMetalWorkerClient

    with tempfile.TemporaryDirectory(prefix="vyrola-bench-fm-") as td:
        tmp = Path(td)
        fake_pkg = tmp / "fake_site"
        mlx_dir = fake_pkg / "mlx"
        mlx_dir.mkdir(parents=True)
        (mlx_dir / "core.py").write_text(
            textwrap.dedent(f"""
                import time
                time.sleep({import_delay_s})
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
        (fake_pkg / "fastvideo.py").write_text("__version__ = '0.0-stub'\n", encoding="utf-8")
        script = tmp / "stub_fastmetal.py"
        script.write_text(
            textwrap.dedent(f"""
                import argparse, sys, time
                from pathlib import Path
                import mlx  # pays simulated MLX import once per OS process
                def main():
                    p = argparse.ArgumentParser()
                    p.add_argument("--output", required=True)
                    p.add_argument("--metrics-file", default="")
                    args, _ = p.parse_known_args()
                    print("banner: non-json stdout noise from fastmetal")
                    time.sleep({gen_delay_s})
                    Path(args.output).write_bytes(b"\\x00" * 4096)
                    print("stage: denoise 0.02s")
                if __name__ == "__main__":
                    main()
            """),
            encoding="utf-8",
        )
        env = dict(os.environ)
        env["PYTHONPATH"] = f"{fake_pkg}{os.pathsep}{REPO}{os.pathsep}{env.get('PYTHONPATH', '')}"

        # 1. Lot A: fresh subprocess per job
        sub_times: list[float] = []
        sub_pids: list[int] = []
        t_sub0 = time.perf_counter()
        for i in range(jobs):
            out_f = tmp / f"sub-{i}.mp4"
            t0 = time.perf_counter()
            p = subprocess.Popen([sys.executable, str(script), "--output", str(out_f)],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
            p.communicate(timeout=30)
            assert p.returncode == 0 and out_f.is_file()
            sub_pids.append(p.pid)
            sub_times.append(round(time.perf_counter() - t0, 4))
        sub_total = round(time.perf_counter() - t_sub0, 4)

        # 2. Persistent FastMetalWorkerClient (real separate OS process)
        old_pp = os.environ.get("PYTHONPATH")
        os.environ["PYTHONPATH"] = env["PYTHONPATH"]
        client = FastMetalWorkerClient()
        w_times: list[float] = []
        w_pids: list[int] = []
        w_warm: list[bool] = []
        try:
            t_w0 = time.perf_counter()
            st = client.start(sys.executable, repo=tmp, ram_gb=16.0)
            assert st.get("ok"), st
            for i in range(jobs):
                out_f = tmp / f"wrk-{i}.mp4"
                t0 = time.perf_counter()
                r = client.send({
                    "cmd": "generate", "script_path": str(script), "model_root": str(tmp),
                    "family": "wan21", "cwd": str(tmp), "cli_args": ["--output", str(out_f)],
                    "output_path": str(out_f), "fast_rife": False,
                }, timeout=30)
                assert r.get("ok"), r
                w_pids.append(int(r.get("worker_pid") or 0))
                w_warm.append(bool(r.get("warm_runtime", False)))
                w_times.append(round(time.perf_counter() - t0, 4))
            w_total = round(time.perf_counter() - t_w0, 4)
        finally:
            client.stop()
            if old_pp is None:
                os.environ.pop("PYTHONPATH", None)
            else:
                os.environ["PYTHONPATH"] = old_pp

    return {
        "name": "worker_vs_subprocess_process_overhead",
        "gpu_executed": False,
        "simulated_import_delay_s": import_delay_s,
        "simulated_gen_delay_s": gen_delay_s,
        "jobs": jobs,
        "lota_subprocess": {"total_s": sub_total, "per_job_s": sub_times, "distinct_pids": len(set(sub_pids))},
        "persistent_worker": {"total_s": w_total, "per_job_s": w_times, "distinct_pids": len(set(w_pids)),
                              "warm_runtime_flags": w_warm},
        "overhead_saved_s": round(sub_total - w_total, 4),
        "note": "Measures Python + MLX import/process overhead ONLY (stubbed weights). Not a GPU denoising benchmark.",
    }


def bench_selector_matrix() -> dict[str, Any]:
    """Verify VYROLA UNIVERSAL AI ENGINE decisions across 8 representative hardware profiles."""
    from mmv.vyrola.video_engines.universal_engine import select_universal_engine

    all_ready = [
        {"name": "fastmetal", "status": "installed_untested", "installed": True, "models": ["FastMetal-1.3B"]},
        {"name": "sd_cpp", "status": "installed_untested", "installed": True, "models": ["fastwan22_ti2v_5b:Q6_K"]},
        {"name": "lightx2v", "status": "installed_untested", "installed": True, "models": ["Wan2.2-TI2V-5B"]},
        {"name": "wangp", "status": "installed_untested", "installed": True, "models": ["wan22"]},
        {"name": "ffmpeg_motion", "status": "operational", "installed": True, "models": ["builtin"]},
    ]
    cases = [
        ("mac_m2_16_t2v", {"family": "mac_apple_silicon", "ram_gb": 16, "gpu": {"apple_silicon": True}}, {"require_i2v": False}),
        ("mac_m2_16_i2v", {"family": "mac_apple_silicon", "ram_gb": 16, "gpu": {"apple_silicon": True}}, {"require_i2v": True}),
        ("mac_m2_16_continuity", {"family": "mac_apple_silicon", "ram_gb": 16, "gpu": {"apple_silicon": True}}, {"priority": "continuity", "scene_count": 2}),
        ("mac_8_t2v", {"family": "mac_apple_silicon", "ram_gb": 8, "gpu": {"apple_silicon": True}}, {}),
        ("win_rtx4090_24_i2v", {"family": "windows_nvidia", "ram_gb": 64, "gpu": {"nvidia_gpus": ["RTX 4090"], "nvidia_vram_gb": 24}}, {"require_i2v": True}),
        ("win_rtx4060_8_i2v", {"family": "windows_nvidia", "ram_gb": 32, "gpu": {"nvidia_gpus": ["RTX 4060"], "nvidia_vram_gb": 8}}, {"require_i2v": True}),
        ("win_amd_vulkan_i2v", {"family": "windows_amd", "ram_gb": 32, "gpu": {"amd_gpus": ["RX 7800 XT"], "amd_vram_gb": 16}}, {"require_i2v": True}),
        ("cpu_only", {"family": "linux_cpu", "ram_gb": 16, "gpu": {}}, {}),
    ]
    rows = []
    t0 = time.perf_counter()
    for label, prof, kw in cases:
        pick = select_universal_engine(profile=prof, statuses_list=all_ready, **kw)
        rows.append({"case": label, "chosen": pick["chosen_engine"], "is_ai": pick["is_ai_video"],
                     "supports_i2v": pick["supports_true_i2v"], "fallbacks": pick["fallback_chain"][:3]})
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    return {"name": "universal_selector_matrix", "gpu_executed": False, "elapsed_ms": elapsed_ms, "rows": rows}


def bench_ffmpeg_multiscene_integrity() -> dict[str, Any]:
    """Generate 2 distinct clips with real FFmpeg and assemble a verified Final MP4."""
    from mmv.vyrola import montage

    ff = montage._ffmpeg()
    with tempfile.TemporaryDirectory(prefix="vyrola-bench-mux-") as td:
        tmp = Path(td)
        c1, c2, fin = tmp / "s1.mp4", tmp / "s2.mp4", tmp / "final.mp4"
        t0 = time.perf_counter()
        for out_p, color in ((c1, "0x114488"), (c2, "0x883322")):
            subprocess.run(
                [ff, "-nostdin", "-y", "-v", "error", "-f", "lavfi",
                 "-i", f"color=c={color}:s=640x360:r=24:d=1.5",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out_p)],
                check=True,
            )
        t_gen = time.perf_counter() - t0
        t1 = time.perf_counter()
        res = montage.assemble([str(c1), str(c2)], fin, width=640, height=360, fps=24,
                               allow_stream_copy=True, hardware=False, quality_mode="auto")
        t_mux = time.perf_counter() - t1

        def _h(p: Path) -> str:
            return hashlib.sha256(p.read_bytes()).hexdigest()[:12]

        sig = montage.probe_stream_signature(ff, str(fin))
        return {
            "name": "ffmpeg_multiscene_integrity",
            "gpu_executed": False,
            "gen_2clips_s": round(t_gen, 3),
            "assemble_s": round(t_mux, 3),
            "stream_copied": bool(res.get("stream_copied")),
            "s1_sha": _h(c1), "s2_sha": _h(c2), "final_sha": _h(fin),
            "all_distinct": len({_h(c1), _h(c2), _h(fin)}) == 3,
            "final_bytes": fin.stat().st_size,
            "final_duration_s": round(float(sig.get("duration") or res.get("duration") or 0.0), 2),
        }


def main() -> int:
    ap = argparse.ArgumentParser(description="VYROLA UNIVERSAL AI ENGINE reproducible benchmark")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--out", default="", help="Optional JSON output path")
    args = ap.parse_args()

    from mmv.vyrola.video_engines.sd_cpp import compute_download_plan

    report = {
        "brand": "VYROLA UNIVERSAL AI ENGINE",
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "gpu_executed": False,
        "environment": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        "benchmarks": [
            bench_worker_vs_subprocess(jobs=max(2, args.jobs)),
            bench_selector_matrix(),
            bench_ffmpeg_multiscene_integrity(),
        ],
        "sd_cpp_download_sizes_gb": {
            "recommended_q5": compute_download_plan({"diffusion_models": [], "text_encoders": [], "vaes": []}, t5_quant="Q5_K_M", has_binary=False)["weights_only_gb_decimal"],
            "compact_q4": compute_download_plan({"diffusion_models": [], "text_encoders": [], "vaes": []}, t5_quant="Q4_K_M", has_binary=False)["weights_only_gb_decimal"],
            "high_q8": compute_download_plan({"diffusion_models": [], "text_encoders": [], "vaes": []}, t5_quant="Q8_0", has_binary=False)["weights_only_gb_decimal"],
        },
        "disclaimer": "CPU-only benchmark in sandbox. Never report process-overhead savings as GPU video denoising speedups.",
    }
    txt = json.dumps(report, indent=2, ensure_ascii=False)
    print(txt)
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(txt + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
