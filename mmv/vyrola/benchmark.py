"""Magic Benchmark — real, measured performance timings (never fabricated).

Measures each stage separately:
- ``detect_seconds`` (engine detection)
- ``render_seconds`` (real clip generation)
- ``montage_seconds`` (optional single-clip montage pass with credits)
- ``export_seconds`` (optional 720p/1080p FFmpeg export)
- ``total_seconds`` / ``wall_clock_seconds``
- ``peak_rss_mb`` (process peak RSS)
- ``render_fps`` & ``realtime_factor`` (``render_seconds / test_seconds``)

Future duration projections (5, 15, 30, 60, 180 s) multiply ``video_seconds``
by ``output_fps`` (fixing the prior 24× missing-fps bug) and are labelled as
explicit ±40 % uncertainty ranges.
"""
from __future__ import annotations

import time
from pathlib import Path

from mmv.nexora import resources as nx_res
from mmv.storage import write_json


def run_benchmark(home: str | Path, image_path: str | Path | None = None, *, seconds: float = 5.0,
                  engine_name: str = "ffmpeg_motion", fps: int = 24,
                  width: int = 1280, height: int = 720,
                  prompt: str = "", mode: str = "auto",
                  include_montage_export: bool = False) -> dict:
    """Run a real benchmark on this machine with measured numbers only.

    T2V-only engines (such as ``fastmetal``) do NOT require ``image_path``.
    """
    home = Path(home)
    seconds = max(1.0, min(60.0, float(seconds or 5.0)))
    fps = max(1, min(60, int(fps or 24)))
    target_name = (engine_name or "ffmpeg_motion").strip().lower()
    if target_name == "ffmpeg":
        target_name = "ffmpeg_motion"
    if target_name != "fastmetal":
        if not image_path or not Path(image_path).is_file():
            raise ValueError("A real source image is required for this benchmark engine")

    from mmv.vyrola.video_engines import get_engine
    from mmv.vyrola.video_engines.base import GenerationRequest

    engine = get_engine(target_name)
    if not engine:
        raise ValueError(f"Unknown engine for benchmark: {target_name}")

    wall_start = time.monotonic()
    det_start = time.monotonic()
    status = engine.detect()
    detect_seconds = round(time.monotonic() - det_start, 3)
    if not status.installed:
        raise ValueError(
            f"Cannot benchmark '{target_name}': engine is not installed ({status.detail_fr or status.detail_en})."
        )

    bench_dir = home / "vyrola" / "benchmarks"
    bench_dir.mkdir(parents=True, exist_ok=True)
    output = bench_dir / f"bench-{target_name}-{int(time.time())}.mp4"

    gen_start = time.monotonic()
    engine_measured: dict = {}
    cache_hit: bool | None = None
    if target_name == "ffmpeg_motion":
        result = engine.render_clip(image_path, output, seconds=seconds, motion="drift",
                                    fps=fps, width=width, height=height)
        out_file = Path(result["output"])
        motion_kind = result["motion_kind"]
        resolution = result["resolution"]
        render_seconds = float(result["measured"]["render_seconds"])
    else:
        req = GenerationRequest(
            prompt=prompt or "Cinematic test benchmark shot, gentle camera push-in, soft daylight",
            start_image="" if target_name == "fastmetal" else (str(image_path) if image_path else ""),
            seconds=seconds, resolution=f"{width}x{height}", width=width, height=height,
            fps=fps, mode=mode, output=str(output),
        )
        res = engine.generate(req)
        if not res.ok or not res.outputs or not Path(res.outputs[0]).is_file():
            raise ValueError(f"Benchmark render failed on {target_name}: {res.message_fr or res.message_en}")
        out_file = Path(res.outputs[0])
        motion_kind = res.motion_kind or "ai"
        resolution = res.resolution or f"{width}x{height}"
        render_seconds = round(time.monotonic() - gen_start, 3)
        engine_measured = dict(res.measured or {})
        cache_hit = res.cache_hit

    clip_bytes = out_file.stat().st_size
    total_frames = seconds * fps
    render_fps = round(total_frames / max(render_seconds, 0.001), 2)
    realtime_factor = round(render_seconds / seconds, 3)

    montage_seconds: float | None = None
    export_seconds: float | None = None
    if include_montage_export:
        from mmv.vyrola import export as vy_export, montage as vy_montage
        m_start = time.monotonic()
        m_out = bench_dir / f"bench-montage-{int(time.time())}.mp4"
        vy_montage.assemble([str(out_file)], m_out, credits_text="VYROLA Benchmark",
                            width=width, height=height, fps=fps)
        montage_seconds = round(time.monotonic() - m_start, 3)
        e_start = time.monotonic()
        e_out = bench_dir / f"bench-export-{int(time.time())}.mp4"
        vy_export.export_clip(m_out, e_out, "16:9", "720p", fps=fps, fast_preset=True)
        export_seconds = round(time.monotonic() - e_start, 3)

    wall_clock = round(time.monotonic() - wall_start, 3)
    measured = {
        "detect_seconds": detect_seconds,
        "render_seconds": round(render_seconds, 3),
        "montage_seconds": montage_seconds,
        "export_seconds": export_seconds,
        "render_fps": render_fps,
        "output_fps": fps,
        "realtime_factor": realtime_factor,
        "output_resolution": resolution,
        "output_bytes": clip_bytes,
        "output_mb": round(clip_bytes / 1_048_576, 2),
        "peak_rss_mb": nx_res.process_rss_mb(),
        "wall_clock_seconds": wall_clock,
        "prompt_cache_hit": cache_hit,
        "run_kind": engine_measured.get("run_kind", "n/a"),
        "engine_stages": engine_measured,
    }
    benchmark = {
        "engine": engine.name,
        "is_ai_video": target_name != "ffmpeg_motion",
        "motion_kind": motion_kind,
        "test_seconds": seconds,
        "measured": measured,
        "estimate_label": {
            "en": "measured on this machine — real render",
            "fr": "mesuré sur cette machine — rendu réel",
        },
        "estimate_next": _estimate(render_fps, seconds, output_fps=fps),
    }
    write_json(bench_dir / "last.json", benchmark)
    return benchmark


def _estimate(measured_fps: float, test_seconds: float, *, output_fps: int = 24) -> dict:
    """Extrapolate render time ranges for 5/15/30/60/180 s with ±40 % uncertainty.

    Converts ``video_seconds`` into total frames (``video_seconds * output_fps``)
    before dividing by ``measured_fps`` (frames per second).
    """
    fps_speed = max(float(measured_fps), 0.01)
    out_fps = max(1, int(output_fps or 24))

    def span(video_seconds: float) -> dict:
        frames = video_seconds * out_fps
        low_sec = frames / (fps_speed * 1.4)
        mid_sec = frames / fps_speed
        high_sec = frames / (fps_speed * 0.6)
        return {
            "video_seconds": video_seconds,
            "estimated_render_seconds": [round(low_sec, 1), round(high_sec, 1)],
            "estimated_render_minutes": [round(low_sec / 60, 2), round(high_sec / 60, 2)],
            "midpoint_seconds": round(mid_sec, 1),
        }

    return {
        "basis_seconds": test_seconds,
        "output_fps": out_fps,
        "measured_fps": fps_speed,
        "uncertainty": {
            "en": "range, ±40% — linear extrapolation from a short sample, NOT a guarantee",
            "fr": "fourchette, ±40 % — extrapolation linéaire depuis un court échantillon, PAS une garantie",
        },
        "ranges": [span(5), span(15), span(30), span(60), span(180)],
    }
