"""Aspect-ratio export presets and runner.

Reuses the studio's final encode quality (libx264, CRF 6, slow preset, AAC 320k —
see :mod:`mmv.final_assembly`) and adds the four Vyrola delivery shapes in Full HD
and 4K: 9:16, 16:9, 1:1 and 4:5. Scaling uses a fit-and-pad filter so nothing is
ever cropped away silently.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

# (width, height) at Full HD class and 4K class for each delivery shape.
ASPECTS = {
    "9:16": {"full_hd": (1080, 1920), "4k": (2160, 3840)},
    "16:9": {"full_hd": (1920, 1080), "4k": (3840, 2160)},
    "1:1": {"full_hd": (1080, 1080), "4k": (2160, 2160)},
    "4:5": {"full_hd": (1080, 1350), "4k": (2160, 2700)},
}
QUALITIES = ("full_hd", "4k")
ENCODE_ARGS = ["-c:v", "libx264", "-crf", "6", "-preset", "slow", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart"]


def export_command(input_path: str | Path, output_path: str | Path, aspect: str, quality: str = "full_hd",
                   *, ffmpeg: str = "ffmpeg", mute: bool = False) -> list[str]:
    """Build the ffmpeg command for one export preset (also used for cost-free preview)."""
    if aspect not in ASPECTS:
        raise ValueError(f"Unknown aspect {aspect!r} — choose one of {', '.join(ASPECTS)}")
    if quality not in QUALITIES:
        raise ValueError("Quality must be full_hd or 4k")
    width, height = ASPECTS[aspect][quality]
    scale = (f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
             f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,fps=24,setsar=1")
    command = [ffmpeg, "-nostdin", "-y", "-v", "error", "-i", str(input_path), "-vf", scale]
    if mute:
        command += ["-an"]
    else:
        command += ENCODE_ARGS
    command.append(str(Path(output_path).resolve()))
    return command


def export_clip(input_path: str | Path, output_path: str | Path, aspect: str, quality: str = "full_hd",
                *, ffmpeg: str = "ffmpeg", timeout: int = 3600, dry_run: bool = False) -> dict:
    """Run (or preview) one export. Returns the command and result metadata."""
    input_path = Path(input_path)
    if not input_path.is_file():
        raise ValueError("Input video not found")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = export_command(input_path, output_path, aspect, quality, ffmpeg=ffmpeg)
    result = {"command": command, "aspect": aspect, "quality": quality,
              "output": str(output_path), "ran": False, "dry_run": dry_run}
    if dry_run:
        return result
    command[0] = shutil.which(ffmpeg) or ffmpeg
    completed = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    if completed.returncode != 0:
        raise ValueError(f"ffmpeg export failed: {completed.stderr.strip()[:400]}")
    result["ran"] = True
    result["bytes"] = output_path.stat().st_size if output_path.is_file() else 0
    return result
