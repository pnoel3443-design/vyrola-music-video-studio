"""Aspect-ratio export presets, framing modes and FFmpeg runner.

Reuses the studio's final encode quality (libx264, CRF 6, slow preset, AAC 320k —
see :mod:`mmv.final_assembly`) and supports four delivery shapes (9:16, 16:9,
1:1, 4:5) across 480p, 720p, Full HD (1080p) and 4K, with fit modes ``pad``
(ajustement), ``crop`` (recadrage) and ``fill`` (remplissage).
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

ASPECTS = {
    "9:16": {
        "480p": (480, 854),
        "720p": (720, 1280),
        "full_hd": (1080, 1920),
        "4k": (2160, 3840),
    },
    "16:9": {
        "480p": (854, 480),
        "720p": (1280, 720),
        "full_hd": (1920, 1080),
        "4k": (3840, 2160),
    },
    "1:1": {
        "480p": (480, 480),
        "720p": (720, 720),
        "full_hd": (1080, 1080),
        "4k": (2160, 2160),
    },
    "4:5": {
        "480p": (480, 600),
        "720p": (720, 900),
        "full_hd": (1080, 1350),
        "4k": (2160, 2700),
    },
}
QUALITIES = ("480p", "720p", "full_hd", "4k")
QUALITY_ALIASES = {"1080p": "full_hd", "hd": "720p", "sd": "480p", "uhd": "4k"}
FIT_MODES = ("pad", "crop", "fill")

VIDEO_ENCODE_ARGS = ["-c:v", "libx264", "-crf", "6", "-preset", "slow", "-pix_fmt", "yuv420p"]
AUDIO_ENCODE_ARGS = ["-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart"]
ENCODE_ARGS = [*VIDEO_ENCODE_ARGS, *AUDIO_ENCODE_ARGS]


def normalize_quality(quality: str) -> str:
    q = str(quality or "full_hd").strip().lower()
    return QUALITY_ALIASES.get(q, q)


def resolve_ffmpeg(ffmpeg: str = "ffmpeg") -> str:
    if ffmpeg and Path(ffmpeg).is_file():
        return str(ffmpeg)
    found = shutil.which(ffmpeg or "ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:                                  # pragma: no cover
        raise ValueError("FFmpeg is required for export — install FFmpeg or imageio-ffmpeg.") from exc


def _scale_filter(width: int, height: int, fit: str, fps: int) -> str:
    if fit == "crop":
        core = (f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop={width}:{height}")
    elif fit == "fill":
        core = f"scale={width}:{height}:flags=lanczos"
    else:
        core = (f"scale={width}:{height}:force_original_aspect_ratio=decrease:flags=lanczos,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black")
    return f"{core},fps={fps},setsar=1"


def export_command(input_path: str | Path, output_path: str | Path, aspect: str, quality: str = "full_hd",
                   *, ffmpeg: str = "ffmpeg", mute: bool = False, fit: str = "pad",
                   fps: int = 24, fast_preset: bool = False) -> list[str]:
    """Build the ffmpeg command for one export preset (also used for cost-free preview)."""
    if aspect not in ASPECTS:
        raise ValueError(f"Unknown aspect {aspect!r} — choose one of {', '.join(ASPECTS)}")
    quality = normalize_quality(quality)
    if quality not in QUALITIES:
        raise ValueError(f"Quality must be one of {', '.join(QUALITIES)}")
    if fit not in FIT_MODES:
        raise ValueError(f"Fit mode must be one of {', '.join(FIT_MODES)}")
    fps = max(1, min(120, int(fps or 24)))
    width, height = ASPECTS[aspect][quality]
    scale = _scale_filter(width, height, fit, fps)
    command = [ffmpeg, "-nostdin", "-y", "-v", "error", "-i", str(input_path), "-vf", scale]
    v_args = list(VIDEO_ENCODE_ARGS)
    if fast_preset:
        idx = v_args.index("slow")
        v_args[idx] = "veryfast"
    command += v_args
    if mute:
        command += ["-an", "-movflags", "+faststart"]
    else:
        command += AUDIO_ENCODE_ARGS
    command.append(str(Path(output_path).resolve()))
    return command


def _probe_resolution(path: Path, ffmpeg: str) -> tuple[int, int] | None:
    try:
        exe = resolve_ffmpeg(ffmpeg)
        completed = subprocess.run([exe, "-i", str(path)],
                                   capture_output=True, text=True, timeout=60)
        match = re.search(r"Stream\s+#[^\n]*Video:[^\n]*?,\s*(\d{2,5})x(\d{2,5})(?:\D|$)",
                          completed.stderr or "")
        if match:
            return int(match.group(1)), int(match.group(2))
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return None


def export_clip(input_path: str | Path, output_path: str | Path, aspect: str, quality: str = "full_hd",
                *, ffmpeg: str = "ffmpeg", mute: bool = False, fit: str = "pad",
                fps: int = 24, fast_preset: bool = False,
                timeout: int = 3600, dry_run: bool = False) -> dict:
    """Run (or preview) one export. Returns the command and honest resolution metadata."""
    input_path = Path(input_path)
    if not input_path.is_file():
        raise ValueError("Input video not found")
    quality = normalize_quality(quality)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = export_command(input_path, output_path, aspect, quality,
                             ffmpeg=ffmpeg, mute=mute, fit=fit, fps=fps, fast_preset=fast_preset)
    width, height = ASPECTS[aspect][quality]
    source = _probe_resolution(input_path, ffmpeg)
    if source is None:
        resolution_kind = "unknown"
        upscaled = False
        label_en = f"{quality} (source resolution unknown — target {width}x{height})"
        label_fr = f"{quality} (résolution source inconnue — cible {width}x{height})"
    elif (source[0] * source[1]) < (width * height):
        resolution_kind = "upscaled"
        upscaled = True
        label_en = f"{quality} (upscaled from {source[0]}x{source[1]} via Lanczos)"
        label_fr = f"{quality} (agrandi depuis {source[0]}x{source[1]} via Lanczos)"
    elif (source[0] * source[1]) > (width * height):
        resolution_kind = "downscaled"
        upscaled = False
        label_en = f"{quality} (downscaled from {source[0]}x{source[1]})"
        label_fr = f"{quality} (réduit depuis {source[0]}x{source[1]})"
    else:
        resolution_kind = "native"
        upscaled = False
        label_en = f"{quality} (native {width}x{height})"
        label_fr = f"{quality} (natif {width}x{height})"

    result = {
        "command": command,
        "aspect": aspect,
        "quality": quality,
        "fit": fit,
        "fps": fps,
        "output": str(output_path),
        "ran": False,
        "dry_run": dry_run,
        "target_resolution": f"{width}x{height}",
        "source_resolution": f"{source[0]}x{source[1]}" if source else "unknown",
        "upscaled": upscaled,
        "resolution_kind": resolution_kind,
        "label_en": label_en,
        "label_fr": label_fr,
    }
    if dry_run:
        return result
    command[0] = resolve_ffmpeg(ffmpeg)
    completed = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    if completed.returncode != 0:
        raise ValueError(f"ffmpeg export failed: {completed.stderr.strip()[:400]}")
    result["ran"] = True
    result["bytes"] = output_path.stat().st_size if output_path.is_file() else 0
    return result
