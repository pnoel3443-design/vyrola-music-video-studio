#!/usr/bin/env python3
"""Reproducible Apple Silicon (Mac M2 16 GB+) FastMetal & FLUX.2 A/B benchmark.

Measures COLD, WARM, and SUCCESSIVE runs separately at identical parameters,
recording per-stage timings via ``mmv.vyrola.profiler.StageProfiler``, RAM/swap
snapshots, and explicit encoder verification.

Notes on honesty:
- Does NOT count ``--compute-precision float16`` as a new gain (the user's
  39.66 s / 71.39 s M2 baselines already used ``float16``).
- Does NOT compare different scenes or resolutions as a strict A/B.
- ``--dry-run`` verifies local model discovery, commands, and worker IPC without
  requiring Apple Silicon / MLX / FastVideo.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mmv.vyrola import export as vy_export
from mmv.vyrola import magic_image_engine as mie
from mmv.vyrola.profiler import StageProfiler, classify_run_kind
from mmv.vyrola.video_engines import fastmetal, machine_profile
from mmv.vyrola.video_engines.base import GenerationRequest
from mmv.vyrola.video_engines.fastmetal_worker import FastMetalWorkerClient

DEFAULT_PROMPT = (
    "Slow smooth dolly-in on a sleek silver sports coupe parked in a minimalist "
    "enclosed architectural showroom, soft overhead studio reflections gliding across "
    "polished metal, completely unbranded smooth grille with no emblem, no badge, "
    "no license plate, empty room with no people, no text."
)


def main() -> int:
    ap = argparse.ArgumentParser(description="VYROLA Lot B — FastMetal & FLUX.2 Mac M2 A/B benchmark")
    ap.add_argument("--dry-run", action="store_true", help="Inspect installed models, plans, commands & worker IPC without running MLX")
    ap.add_argument("--runs", type=int, default=3, help="Number of consecutive runs (1=cold, 2=warm, 3+=successive)")
    ap.add_argument("--mode", default="turbo", choices=["express", "turbo", "auto", "premium", "cinema"])
    ap.add_argument("--aspect", default="16:9", choices=["16:9", "9:16", "1:1", "4:5"])
    ap.add_argument("--seconds", type=float, default=5.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="", help="Optional JSON report path")
    args = ap.parse_args()

    prof = machine_profile()
    ram_gb = float(prof.get("ram_gb") or 16.0)
    home = ROOT / "home"
    report: dict = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "dry_run": bool(args.dry_run),
        "profile": prof,
        "params": {
            "prompt": DEFAULT_PROMPT, "mode": args.mode, "aspect": args.aspect,
            "seconds": args.seconds, "seed": args.seed, "runs": args.runs,
            "float16_counted_as_new_gain": False,
        },
        "flux2_local": mie.find_local_flux2_model("flux2_klein_4b"),
        "flux2_plan": mie.plan_image_run(mode=args.mode, aspect=args.aspect, ram_gb=ram_gb),
        "fastmetal_models": fastmetal.compare_installed_models(ram_gb=ram_gb),
        "encoders_verified": vy_export.detect_hardware_encoders(refresh=True, verify_runtime=True),
        "runs": [],
    }

    # Always verify persistent FastMetal worker stdio IPC using current Python.
    ipc = FastMetalWorkerClient()
    t0 = time.perf_counter()
    started = ipc.start(sys.executable, ram_gb=ram_gb)
    ping = ipc.send({"cmd": "ping"}) if started.get("ok") else {"ok": False}
    stopped = ipc.stop()
    report["worker_ipc_check"] = {
        "ok": bool(started.get("ok") and ping.get("pong") and stopped),
        "elapsed_s": round(time.perf_counter() - t0, 4),
    }

    if args.dry_run:
        # Print exact planned CLI commands for each model key.
        cmds: dict[str, list[str] | str] = {}
        eng = fastmetal.FastMetalEngine()
        for m in report["fastmetal_models"]:
            if not m["installed"]:
                cmds[m["model_key"]] = "not_installed_locally"
                continue
            try:
                with tempfile.TemporaryDirectory() as td:
                    req = GenerationRequest(
                        prompt=DEFAULT_PROMPT, aspect=args.aspect, mode=args.mode,
                        seconds=args.seconds, seed=args.seed, resolution="auto",
                        options={"model_path": m["local_path"], "ram_gb": ram_gb},
                    )
                    cmds[m["model_key"]] = eng.build_command(req, Path(td) / "out.mp4")
            except Exception as exc:                          # noqa: BLE001
                cmds[m["model_key"]] = f"error: {exc}"
        report["planned_commands"] = cmds
    else:
        if prof.get("family") != "mac_apple_silicon":
            report["error"] = "Real FastMetal MLX benchmark requires Apple Silicon (macOS arm64). Re-run on Mac M2 or pass --dry-run."
        else:
            installed = [m for m in report["fastmetal_models"] if m["installed"] and m["fits_ram"]]
            if not installed:
                report["error"] = "No installed FastMetal model fits available RAM."
            else:
                py_fm = fastmetal.find_fastvideo_python()
                eng = fastmetal.FastMetalEngine()
                with tempfile.TemporaryDirectory() as td:
                    for m in installed:
                        for idx in range(args.runs):
                            rk = "cold" if idx == 0 else ("warm" if idx == 1 else "successive")
                            sp = StageProfiler(home=home, run_id=f"bench-{m['model_key']}-{idx+1}", kind="fastmetal", model_key=m["model_key"], run_kind=rk)
                            out_mp4 = Path(td) / f"{m['model_key']}-r{idx+1}.mp4"
                            req = GenerationRequest(
                                prompt=DEFAULT_PROMPT, aspect=args.aspect, mode=args.mode,
                                seconds=args.seconds, seed=args.seed, resolution="auto",
                                options={"model_path": m["local_path"], "ram_gb": ram_gb},
                            )
                            cmd = eng.build_command(req, out_mp4)
                            with sp.span("total_cli"):
                                proc = subprocess.run(cmd, capture_output=True, text=True)
                            parsed = fastmetal.parse_stage_timings((proc.stdout or "") + "\n" + (proc.stderr or ""))
                            for sk, sv in parsed.items():
                                sp.record(sk, sv)
                            sp.meta.update({"model": m["model_key"], "rc": proc.returncode, "py": str(py_fm or "")})
                            saved = sp.save()
                            report["runs"].append(saved)

    txt = json.dumps(report, indent=2, ensure_ascii=False)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(txt, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(txt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
