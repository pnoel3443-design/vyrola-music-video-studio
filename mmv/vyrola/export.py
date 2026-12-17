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
FIT_MODES = ("pad", "crop", "fill", "smart_crop")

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


def _scale_filter(width: int, height: int, fit: str, fps: int,
                  *, focus_x: float = 0.5, focus_y: float = 0.5) -> str:
    if fit in ("crop", "smart_crop"):
        fx = max(0.0, min(1.0, float(focus_x)))
        fy = max(0.0, min(1.0, float(focus_y)))
        if fit == "smart_crop" and (abs(fx - 0.5) > 0.01 or abs(fy - 0.5) > 0.01):
            x_expr = f"max(0,min(iw-{width},iw*{fx:.3f}-{width}/2))"
            y_expr = f"max(0,min(ih-{height},ih*{fy:.3f}-{height}/2))"
            core = (f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
                    f"crop={width}:{height}:'{x_expr}':'{y_expr}'")
        else:
            core = (f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
                    f"crop={width}:{height}")
    elif fit == "fill":
        core = f"scale={width}:{height}:flags=lanczos"
    else:
        core = (f"scale={width}:{height}:force_original_aspect_ratio=decrease:flags=lanczos,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black")
    return f"{core},fps={fps},setsar=1"


def detect_smart_crop_focus(path: Path, ffmpeg: str = "ffmpeg") -> tuple[float, float]:
    """Estimate normalized ``(focus_x, focus_y)`` via Pillow edge-saliency centroid on sampled frames."""
    import tempfile
    try:
        import numpy as np
        from PIL import Image, ImageFilter
        exe = resolve_ffmpeg(ffmpeg)
        with tempfile.TemporaryDirectory(prefix="vyrola-sc-") as td:
            pat = str(Path(td) / "f%02d.png")
            subprocess.run(
                [exe, "-nostdin", "-y", "-v", "error", "-i", str(path),
                 "-vf", "fps=1,scale=256:-2", "-frames:v", "3", pat],
                capture_output=True, text=True, timeout=60,
            )
            frames = sorted(Path(td).glob("f*.png"))
            if not frames:
                return 0.5, 0.5
            xs: list[float] = []
            ys: list[float] = []
            for fp in frames:
                with Image.open(fp) as im:
                    edges = np.asarray(im.convert("L").filter(ImageFilter.FIND_EDGES), dtype=np.float32)
                    # Suppress tiny noise below 70th percentile so background does not flatten centroid.
                    thr = float(np.percentile(edges, 70))
                    weights = np.clip(edges - thr, 0.0, None)
                    total = float(weights.sum())
                    if total <= 1e-3:
                        continue
                    h, w = weights.shape
                    gx = np.linspace(0.0, 1.0, w, dtype=np.float32)
                    gy = np.linspace(0.0, 1.0, h, dtype=np.float32)
                    xs.append(float((weights.sum(axis=0) * gx).sum() / total))
                    ys.append(float((weights.sum(axis=1) * gy).sum() / total))
            if xs and ys:
                return round(sum(xs) / len(xs), 3), round(sum(ys) / len(ys), 3)
    except Exception:                                         # noqa: BLE001
        pass
    return 0.5, 0.5


def probe_media(path: str | Path, ffmpeg: str = "ffmpeg") -> dict:
    """Probe width, height, duration, fps, audio presence & size via ``ffmpeg -i`` (no ffprobe needed)."""
    p = Path(path)
    info = {
        "exists": p.is_file(),
        "bytes": p.stat().st_size if p.is_file() else 0,
        "width": None,
        "height": None,
        "duration": None,
        "fps": None,
        "has_audio": False,
        "has_video": False,
    }
    if not p.is_file() or info["bytes"] == 0:
        return info
    try:
        exe = resolve_ffmpeg(ffmpeg)
        completed = subprocess.run([exe, "-i", str(p)], capture_output=True, text=True, timeout=60)
        err = completed.stderr or ""
        mv = re.search(r"Stream\s+#[^\n]*Video:([^\n]*)", err)
        if mv:
            info["has_video"] = True
            vline = mv.group(1)
            mres = re.search(r",\s*(\d{2,5})x(\d{2,5})(?:\D|$)", vline)
            if mres:
                info["width"] = int(mres.group(1))
                info["height"] = int(mres.group(2))
            mfps = re.search(r"([\d.]+)\s*fps", vline)
            if mfps:
                info["fps"] = round(float(mfps.group(1)), 3)
        md = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", err)
        if md:
            info["duration"] = round(int(md.group(1)) * 3600 + int(md.group(2)) * 60 + float(md.group(3)), 3)
        info["has_audio"] = bool(re.search(r"Stream\s+#[^\n]*Audio:", err))
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return info


def export_command(input_path: str | Path, output_path: str | Path, aspect: str, quality: str = "full_hd",
                   *, ffmpeg: str = "ffmpeg", mute: bool = False, fit: str = "pad",
                   fps: int = 24, fast_preset: bool = False,
                   focus_x: float = 0.5, focus_y: float = 0.5) -> list[str]:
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
    scale = _scale_filter(width, height, fit, fps, focus_x=focus_x, focus_y=focus_y)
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
                watermark_config: dict | None = None,
                timeout: int = 3600, dry_run: bool = False) -> dict:
    """Run (or preview) one export with optional smart_crop & watermark. Probes output honestly."""
    input_path = Path(input_path)
    if not input_path.is_file():
        raise ValueError("Input video not found")
    quality = normalize_quality(quality)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    focus_x, focus_y = (0.5, 0.5)
    if fit == "smart_crop" and not dry_run:
        focus_x, focus_y = detect_smart_crop_focus(input_path, ffmpeg=ffmpeg)
    command = export_command(input_path, output_path, aspect, quality,
                             ffmpeg=ffmpeg, mute=mute, fit=fit, fps=fps, fast_preset=fast_preset,
                             focus_x=focus_x, focus_y=focus_y)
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
        "focus": [focus_x, focus_y] if fit == "smart_crop" else None,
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
    exe = resolve_ffmpeg(ffmpeg)
    command[0] = exe
    completed = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    if completed.returncode != 0:
        raise ValueError(f"ffmpeg export failed: {completed.stderr.strip()[:400]}")
    if watermark_config and watermark_config.get("enabled"):
        from . import watermark as wm_mod
        wm_tmp = output_path.with_name(f".{output_path.stem}-wm{output_path.suffix}")
        wm_cfg = dict(watermark_config)
        wm_cfg.setdefault("fast_preset", fast_preset)
        wm_res = wm_mod.apply_watermark(output_path, wm_tmp, wm_cfg, ffmpeg=exe, timeout=timeout)
        if wm_res.get("applied") and wm_tmp.is_file() and wm_tmp.stat().st_size > 0:
            wm_tmp.replace(output_path)
            result["watermark"] = {
                "applied": True,
                "mode": wm_res.get("mode"),
                "smart_corner": wm_res.get("smart_corner", ""),
            }
        else:
            wm_tmp.unlink(missing_ok=True)
    result["ran"] = True
    probe = probe_media(output_path, exe)
    result["probe"] = probe
    result["bytes"] = probe["bytes"]
    if probe.get("width") and probe.get("height"):
        result["actual_resolution"] = f"{probe['width']}x{probe['height']}"
    if not probe["exists"] or probe["bytes"] == 0 or not probe["has_video"]:
        raise ValueError("FFmpeg produced an empty or unreadable export video.")
    return result
