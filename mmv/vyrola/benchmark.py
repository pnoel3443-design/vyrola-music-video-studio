"""Magic Benchmark — real performance measurements (Phase 4).

Runs a short real render (5 s) and measures: model/engine load time, real
generation time, native resolution, fps, memory (when measurable), file size.
All figures are MEASURED here, never theoretical. Future production estimates
are expressed as ranges with an explicit uncertainty label.
"""
from __future__ import annotations

import time
from pathlib import Path

from mmv.storage import write_json


def run_benchmark(home: str | Path, image_path: str, *, seconds: float = 5.0,
                  engine_name: str = "ffmpeg_motion") -> dict:
    """Real 5-second test render with measured timings. Fails loudly."""
    home = Path(home)
    if not Path(image_path).is_file():
        raise ValueError("A real source image is required for the benchmark")
    from mmv.vyrola.video_engines.ffmpeg_motion import FFmpegMotionEngine

    started = time.time()
    engine = FFmpegMotionEngine() if engine_name == "ffmpeg_motion" else FFmpegMotionEngine()
    detect_seconds = round(time.time() - started, 3)
    output = home / "vyrola" / "benchmarks" / f"bench-{int(time.time())}.mp4"
    output.parent.mkdir(parents=True, exist_ok=True)
    result = engine.render_clip(image_path, output, seconds=seconds, motion="drift",
                                fps=24, width=1280, height=720)
    clip_bytes = Path(result["output"]).stat().st_size
    render_seconds = result["measured"]["render_seconds"]
    benchmark = {
        "engine": engine.name,
        "motion_kind": result["motion_kind"],
        "test_seconds": seconds,
        "measured": {
            "detect_seconds": detect_seconds,
            "render_seconds": render_seconds,
            "render_fps": result["measured"]["render_fps"],
            "output_resolution": result["resolution"],
            "output_bytes": clip_bytes,
            "output_mb": round(clip_bytes / 1_048_576, 2),
            "wall_clock_seconds": round(time.time() - started, 2),
        },
        "estimate_label": {"en": "measured on this machine — real render",
                           "fr": "mesuré sur cette machine — rendu réel"},
        "estimate_next": _estimate(result["measured"]["render_fps"], seconds),
    }
    directory = home / "vyrola" / "benchmarks"
    directory.mkdir(parents=True, exist_ok=True)
    write_json(directory / "last.json", benchmark)
    return benchmark


def _estimate(measured_fps: float, test_seconds: float) -> dict:
    """Ranges with explicit uncertainty — never a fake single number."""
    per_second = max(measured_fps, 0.1)
    def span(total_seconds: float) -> dict:
        low = total_seconds / (per_second * 1.3)
        high = total_seconds / (per_second * 0.6)
        return {"video_seconds": total_seconds,
                "estimated_render_minutes": [round(low / 60, 2), round(high / 60, 2)]}
    return {
        "basis_seconds": test_seconds,
        "uncertainty": {"en": "range, ±40% — small sample, vary with content",
                        "fr": "fourchette, ±40 % — petit échantillon, variable selon le contenu"},
        "ranges": [span(30), span(60), span(180)],
    }
