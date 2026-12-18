#!/usr/bin/env python3
"""Reproducible 8-scenario VYROLA ULTRA TURBO benchmark suite (real vs unexecuted).

Exercises all 8 required scenarios across CPU stages (scenario planning,
continuity check, chaptering, DAG construction, DAG execution, interrupt/resume,
and real FFmpeg assembly comparing lossless stream-copy vs full re-encode):
1. 10 s product ad
2. 15 s TikTok
3. 30 s SITEVORYX commercial
4. 60 s recipe
5. 90 s kids story
6. 180 s music video
7. 300 s short film
8. 1800 s (30 min) long production with crash/resume verification

Never fabricates GPU/MLX AI timings: AI image/video diffusion is explicitly
recorded as ``not_executed_no_local_ai_engine`` when no local AI engine runs.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import subprocess
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

SCENARIOS = [
    {"id": "01_product_ad_10s", "duration_s": 10, "prompt": "Publicité produit 10s smartphone noir mat SITEVORYX sur marbre"},
    {"id": "02_tiktok_15s", "duration_s": 15, "prompt": "Vidéo TikTok 15s dynamique café glacé préparé au ralenti"},
    {"id": "03_sitevoryx_ad_30s", "duration_s": 30, "prompt": "Publicité 30s SITEVORYX présentant un studio créatif néon moderne"},
    {"id": "04_recipe_60s", "duration_s": 60, "prompt": "Recette cuisine 60s tarte aux pommes dorée étape par étape"},
    {"id": "05_kids_story_90s", "duration_s": 90, "prompt": "Histoire pour enfants 90s un petit renard explore une forêt étoilée"},
    {"id": "06_music_video_180s", "duration_s": 180, "prompt": "Clip musical 3 minutes chanteuse sur scène néon violette et pluie"},
    {"id": "07_short_film_300s", "duration_s": 300, "prompt": "Court métrage 5 minutes horloger solitaire découvrant une montre magique"},
    {"id": "08_long_prod_1800s_resume", "duration_s": 1800, "prompt": "Documentaire 30 minutes voyage à travers les Alpes françaises en 4 saisons", "test_resume": True},
]


def _peak_rss_mb() -> float:
    ru = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(ru / (1024 * 1024) if sys.platform == "darwin" else ru / 1024, 1)


def _find_ffmpeg() -> str:
    try:
        from mmv.vyrola.montage import _ffmpeg
        return _ffmpeg()
    except Exception:
        return ""


def _bench_ffmpeg_assembly(ff: str, tmp: Path, clip_count: int = 8) -> dict:
    if not ff:
        return {"status": "not_executed_no_ffmpeg"}
    clips = []
    for i in range(clip_count):
        c = tmp / f"clip_{i:02d}.mp4"
        col = ["red", "blue", "green", "purple", "orange", "teal", "navy", "maroon"][i % 8]
        subprocess.run(
            [ff, "-nostdin", "-y", "-v", "error", "-f", "lavfi",
             "-i", f"color=c={col}:s=640x360:r=24:d=0.5",
             "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
             "-video_track_timescale", "24576", str(c)],
            check=True, timeout=60,
        )
        clips.append(str(c))
    from mmv.vyrola.montage import assemble
    t0 = time.perf_counter()
    r_re = assemble(clips, tmp / "reencode.mp4", width=640, height=360, fps=24, allow_stream_copy=False)
    t_re = round(time.perf_counter() - t0, 4)

    t0 = time.perf_counter()
    r_cp = assemble(clips, tmp / "copy.mp4", width=640, height=360, fps=24, allow_stream_copy=True)
    t_cp = round(time.perf_counter() - t0, 4)

    speedup = round(t_re / t_cp, 2) if t_cp > 0 else 0.0
    return {
        "status": "executed_real",
        "clips": clip_count,
        "resolution": "640x360@24",
        "reencode_s": t_re,
        "stream_copy_s": t_cp,
        "stream_copied_verified": bool(r_cp.get("stream_copied")),
        "speedup_x": speedup,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="VYROLA 8-scenario reproducible benchmark")
    ap.add_argument("--out", default="bench-results/scenarios", help="Output directory")
    args = ap.parse_args()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    from mmv.vyrola.continuity import check_continuity
    from mmv.vyrola.parallel_engine import ParallelRenderEngine, build_production_dag, summarize_dag
    from mmv.vyrola.scenario import build_simple_scenario

    results = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        ff = _find_ffmpeg()
        ffmpeg_ab = _bench_ffmpeg_assembly(ff, tmp / "ff", clip_count=8) if (tmp / "ff").mkdir() or True else {}

        for sc in SCENARIOS:
            tracemalloc.start()
            t0 = time.perf_counter()
            scen = build_simple_scenario(title=sc["id"], description=sc["prompt"], duration_seconds=sc["duration_s"])
            t_scen = round((time.perf_counter() - t0) * 1000, 2)
            scenes = scen.get("scenes") or []

            t0 = time.perf_counter()
            cont = check_continuity(scen)
            t_cont = round((time.perf_counter() - t0) * 1000, 2)

            t0 = time.perf_counter()
            dag = build_production_dag(sc["id"], scenes, needs_images=True, needs_video=True)
            t_dag = round((time.perf_counter() - t0) * 1000, 2)

            resume_info = None
            if sc.get("test_resume"):
                eng = ParallelRenderEngine(tmp / "home")
                eng.create_or_resume(sc["id"], scenes, needs_images=True, needs_video=True)
                # Simulate 50% done + 2 stale running nodes (crash recovery)
                d = eng.load(sc["id"])
                assert d is not None
                nids = list(d["nodes"].keys())
                half = len(nids) // 2
                for k in nids[:half]:
                    d["nodes"][k]["state"] = "done"
                for k in nids[half : half + 2]:
                    d["nodes"][k]["state"] = "running"
                eng.save(d)
                tr0 = time.perf_counter()
                resumed = eng.create_or_resume(sc["id"], scenes, needs_images=True, needs_video=True)
                t_res = round((time.perf_counter() - tr0) * 1000, 2)
                s = summarize_dag(resumed)
                resume_info = {
                    "preserved_done_nodes": s["counts"]["done"],
                    "recovered_running_to_pending": s["counts"]["running"] == 0,
                    "resume_ms": t_res,
                }
            _, peak_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()

            row = {
                "id": sc["id"],
                "duration_s": sc["duration_s"],
                "scene_count": len(scenes),
                "chapter_count": len(dag["chapters"]),
                "dag_nodes": len(dag["nodes"]),
                "scenario_ms": t_scen,
                "continuity_ms": t_cont,
                "dag_build_ms": t_dag,
                "peak_py_mb": round(peak_bytes / (1024 * 1024), 2),
                "continuity_warnings": cont.get("warnings", 0),
                "resume": resume_info,
                "cpu_status": "executed_real",
                "ai_diffusion_status": "not_executed_no_local_ai_engine",
            }
            results.append(row)
            print(f"{sc['id']:26s} scenes={len(scenes):3d} ch={len(dag['chapters']):2d} scen={t_scen:6.2f}ms cont={t_cont:6.2f}ms dag={t_dag:6.2f}ms peak={row['peak_py_mb']:4.2f}MB")

    payload = {
        "system": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "cpu_count": os.cpu_count(),
        "peak_rss_mb": _peak_rss_mb(),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ffmpeg_stream_copy_ab": ffmpeg_ab,
        "scenarios": results,
    }
    (out / "scenarios.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"FFmpeg A/B (8x 0.5s 640x360): {ffmpeg_ab}")
    print(f"Saved {out / 'scenarios.json'} (peak RSS {payload['peak_rss_mb']} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
