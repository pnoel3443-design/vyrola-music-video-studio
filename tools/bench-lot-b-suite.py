#!/usr/bin/env python3
"""Reproducible Lot B CPU-verifiable benchmark suite (runs cleanly on Linux/macOS/Windows).

Measures ONLY genuinely executed operations on the current machine (never
fabricates GPU/MLX timings; long-duration DAG runs explicitly report
``simulated_gpu_execution: true`` because they benchmark DAG orchestration only).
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

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mmv.vyrola import continuity_pipeline, export, montage, parallel_engine, publish_copy, watermark
from mmv.vyrola.profiler import StageProfiler


def _make_sample_video(ffmpeg: str, path: Path, *, seconds: float = 2.0, width: int = 640, height: int = 360) -> None:
    subprocess.run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"testsrc2=size={width}x{height}:rate=24:duration={seconds}",
            "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={seconds}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(path),
        ],
        check=True, capture_output=True, timeout=60,
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="VYROLA Lot B — real CPU-verifiable benchmark suite")
    ap.add_argument("--out", default="", help="Optional JSON output file")
    args = ap.parse_args()

    ffmpeg = export.resolve_ffmpeg()
    t_suite = time.perf_counter()
    results: dict = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "ffmpeg": ffmpeg,
        "gpu_executed": False,
        "note": "CPU-only executed benchmarks. MLX/CUDA/VideoToolbox/NVENC require target hardware.",
    }

    # 1. Runtime hardware encoder verification
    t0 = time.perf_counter()
    enc_raw = export.detect_hardware_encoders(ffmpeg, refresh=True, verify_runtime=False)
    enc_ver = export.detect_hardware_encoders(ffmpeg, refresh=True, verify_runtime=True)
    results["encoder_verification"] = {
        "elapsed_s": round(time.perf_counter() - t0, 4),
        "compiled_in_h264": enc_raw.get("compiled_in_h264", []),
        "runtime_verified_h264": enc_ver.get("h264", []),
        "preferred_h264": enc_ver.get("preferred_h264"),
        "software_only": enc_ver.get("software_only"),
    }

    # 2. Editorial copy across 9 platforms x 12 languages (cold vs persistent cache)
    brief = "Voiture de sport coupé argent dans un showroom minimaliste, mouvement lent, sans personne, sans texte, sans logo, sans narration"
    with tempfile.TemporaryDirectory() as td:
        t0 = time.perf_counter()
        total_pairs = 0
        for plat in publish_copy.PLATFORMS:
            for lang in publish_copy.LANG_NAMES:
                publish_copy.build_publish_copy(
                    title="Coupé Argent", brief=brief, platform=plat, language=lang,
                    use_ollama=False, home=td, project_id="benchcar",
                )
                total_pairs += 1
        cold_s = time.perf_counter() - t0

        t0 = time.perf_counter()
        hits = 0
        for plat in publish_copy.PLATFORMS:
            for lang in publish_copy.LANG_NAMES:
                r = publish_copy.build_publish_copy(
                    title="Coupé Argent", brief=brief, platform=plat, language=lang,
                    use_ollama=False, home=td, project_id="benchcar",
                )
                if r.get("cache_hit"):
                    hits += 1
        warm_s = time.perf_counter() - t0
    results["editorial_copy_9x12"] = {
        "pairs": total_pairs,
        "cold_total_s": round(cold_s, 4),
        "cold_per_pair_ms": round(cold_s * 1000 / total_pairs, 3),
        "cached_total_s": round(warm_s, 4),
        "cached_hits": hits,
        "speedup_x": round(cold_s / max(1e-6, warm_s), 2),
    }

    # 3. 4-format single-pass export WITH burned-in dynamic watermark vs sequential
    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        src = td_p / "src.mp4"
        _make_sample_video(ffmpeg, src, seconds=2.0, width=640, height=360)
        specs = [
            {"aspect": "16:9", "quality": "720p", "fit": "crop"},
            {"aspect": "9:16", "quality": "720p", "fit": "crop"},
            {"aspect": "1:1", "quality": "720p", "fit": "crop"},
            {"aspect": "4:5", "quality": "720p", "fit": "crop"},
        ]
        wm_cfg = {"enabled": True, "text": "@DEMO", "mode": "alternating", "opacity": 0.6, "size_pct": 12.0, "interval_s": 1.0}
        t0 = time.perf_counter()
        sp_res = export.export_multiformat_single_pass(
            src, td_p / "out_wm", specs, ffmpeg=ffmpeg,
            quality_mode="turbo", fast_preset=True, hardware=False, watermark_config=wm_cfg,
        )
        wm_elapsed = time.perf_counter() - t0
        sizes = {}
        for item in (sp_res.get("outputs") or sp_res.get("files") or []):
            p = Path(item.get("path") or item.get("output") or "")
            if p.is_file():
                sizes[item.get("aspect", p.name)] = p.stat().st_size
    results["export_4fmt_with_watermark"] = {
        "ok": bool(sp_res.get("ok", bool(sizes))),
        "elapsed_s": round(wm_elapsed, 4),
        "output_sizes_bytes": sizes,
    }

    # 4. Parallel DAG build & scheduling across 5s -> 7200s (orchestration only — simulated_gpu_execution=True)
    dag_rows = []
    for dur_s in (5, 15, 30, 60, 300, 1800, 3600, 7200):
        n_scenes = max(1, min(720, round(dur_s / 5.0)))
        scenes = [{"scene_id": f"sc-{i:04d}", "index": i, "duration": dur_s / n_scenes, "prompt": f"scene {i}"} for i in range(n_scenes)]
        t0 = time.perf_counter()
        dag = parallel_engine.build_production_dag(
            f"dur-{dur_s}", scenes, needs_images=True, needs_video=True, needs_voice=False, needs_qa=False,
        )
        dag_rows.append({
            "duration_s": dur_s,
            "scenes": n_scenes,
            "nodes": len(dag.get("nodes", {})),
            "chapters": len(dag.get("chapters", [])),
            "build_ms": round((time.perf_counter() - t0) * 1000, 3),
        })
    results["dag_scaling_orchestration_only"] = {
        "simulated_gpu_execution": True,
        "rows": dag_rows,
    }

    # 5. Continuity cut-check across 10 synthetic 512x288 frames
    with tempfile.TemporaryDirectory() as td:
        imgs = []
        for i in range(10):
            p = Path(td) / f"f{i}.png"
            Image.new("RGB", (512, 288), (40 + i * 15, 45 + i * 10, 50 + i * 10)).save(p)
            imgs.append({"scene_id": f"sc-{i}", "image_path": str(p)})
        t0 = time.perf_counter()
        cuts = continuity_pipeline.check_cut_continuity(imgs)
        results["continuity_cut_check_10frames"] = {
            "cuts": cuts["cut_count"],
            "elapsed_s": round(time.perf_counter() - t0, 4),
        }

    # 6. Profiler overhead
    with tempfile.TemporaryDirectory() as td:
        sp = StageProfiler(home=td, run_id="overhead", kind="bench", run_kind="cold")
        with sp.span("noop"):
            pass
        rec = sp.save()
        results["profiler_smoke"] = {"total_s": rec.get("total_s") or rec.get("wall_s"), "saved": True}

    results["suite_total_s"] = round(time.perf_counter() - t_suite, 4)
    txt = json.dumps(results, indent=2, ensure_ascii=False)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(txt, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(txt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
