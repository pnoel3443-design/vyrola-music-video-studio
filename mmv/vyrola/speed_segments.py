"""Optional scene segmentation (2-3 s chunks) & last-frame extraction (Chantier 1).

When enabled by the user (OFF by default), splits scenes longer than 3 s into
balanced 2-3 s segments, chains them via the extracted last frame when the engine
supports true I2V (or a short crossfade otherwise), and uses FFmpeg ``-c copy``
whenever streams are compatible.
"""
from __future__ import annotations

import math
import subprocess
from pathlib import Path
from typing import Any


def split_scene_segments(seconds: float, *, max_segment_s: float = 3.0, min_segment_s: float = 2.0) -> list[float]:
    """Split ``seconds`` into balanced 2-3 s segments (returns ``[seconds]`` if ``<= max_segment_s``)."""
    dur = max(0.5, float(seconds or 0.0))
    hi = max(1.0, float(max_segment_s))
    if dur <= hi + 1e-6:
        return [round(dur, 2)]
    count = max(2, math.ceil(dur / hi))
    while count > 2 and (dur / count) < min_segment_s:
        count -= 1
    base = round(dur / count, 2)
    segs = [base] * (count - 1)
    segs.append(round(dur - sum(segs), 2))
    return segs


def extract_last_frame(video_path: str | Path, out_png: str | Path) -> Path:
    """Extract the final video frame as a PNG (used for I2V chaining & Extend)."""
    from .montage import _ffmpeg
    src = Path(video_path)
    dst = Path(out_png)
    if not src.is_file():
        raise FileNotFoundError(f"Video not found: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    ff = _ffmpeg()
    subprocess.run(
        [ff, "-nostdin", "-y", "-v", "error", "-sseof", "-0.12", "-i", str(src),
         "-update", "1", "-frames:v", "1", str(dst)],
        check=True,
    )
    if not dst.is_file() or dst.stat().st_size == 0:
        # Fallback for very short clips: grab first frame instead of failing.
        subprocess.run(
            [ff, "-nostdin", "-y", "-v", "error", "-i", str(src),
             "-frames:v", "1", str(dst)],
            check=True,
        )
    return dst


def join_segments(
    clips: list[str | Path],
    out_path: str | Path,
    *,
    width: int = 832,
    height: int = 480,
    fps: int = 24,
    supports_i2v: bool = False,
    crossfade_s: float = 0.18,
    hardware: bool = True,
    quality_mode: str = "auto",
) -> dict[str, Any]:
    """Join rendered segments: ``-c copy`` when compatible (I2V), or short ``xfade`` otherwise."""
    from . import montage
    paths = [str(Path(c)) for c in clips if Path(c).is_file()]
    if not paths:
        raise ValueError("No segment clips to join")
    dst = Path(out_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if len(paths) == 1:
        if Path(paths[0]).resolve() != dst.resolve():
            dst.write_bytes(Path(paths[0]).read_bytes())
        return {"ok": True, "output": str(dst), "method": "single", "stream_copied": True, "segments": 1}

    if supports_i2v or crossfade_s <= 0.0:
        res = montage.assemble(
            paths, dst, width=width, height=height, fps=fps,
            allow_stream_copy=True, hardware=hardware, quality_mode=quality_mode,
        )
        return {
            "ok": True, "output": str(dst),
            "method": "stream_copy" if res.get("stream_copied") else "reencode_concat",
            "stream_copied": bool(res.get("stream_copied")), "segments": len(paths),
        }

    # Short xfade between non-I2V segments (video-only).
    ff = montage._ffmpeg()
    durs: list[float] = []
    for p in paths:
        sig = montage.probe_stream_signature(ff, p)
        durs.append(max(0.4, float(sig.get("duration") or 2.0)))
    fade = min(float(crossfade_s), min(durs) * 0.4)
    cmd = [ff, "-nostdin", "-y", "-v", "error"]
    for p in paths:
        cmd += ["-i", p]
    parts: list[str] = []
    for i in range(len(paths)):
        parts.append(f"[{i}:v]scale={width}:{height}:flags=lanczos,fps={fps},format=yuv420p,settb=AVTB[v{i}]")
    prev = "[v0]"
    offset = durs[0] - fade
    for i in range(1, len(paths)):
        nxt = f"[x{i}]" if i < len(paths) - 1 else "[vout]"
        parts.append(f"{prev}[v{i}]xfade=transition=fade:duration={fade:.3f}:offset={max(0.05, offset):.3f}{nxt}")
        prev = nxt
        offset += durs[i] - fade
    cmd += ["-filter_complex", ";".join(parts), "-map", "[vout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(dst)]
    subprocess.run(cmd, check=True)
    return {"ok": True, "output": str(dst), "method": "xfade", "crossfade_s": round(fade, 3),
            "stream_copied": False, "segments": len(paths)}
