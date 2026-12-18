"""Aspect-ratio export presets, framing modes and FFmpeg runner.

Reuses the studio's final encode quality (libx264, CRF 6, slow preset, AAC 320k —
see :mod:`mmv.final_assembly`) and supports four delivery shapes (9:16, 16:9,
1:1, 4:5) across 480p, 720p, Full HD (1080p) and 4K, with fit modes ``pad``
(ajustement), ``crop`` (recadrage) and ``fill`` (remplissage).
"""
from __future__ import annotations

import platform
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable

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

_HW_LOCK = threading.RLock()
_ENCODER_CACHE: dict[str, set[str]] = {}
_FAILED_HW_ENCODERS: dict[str, set[str]] = {}

_HW_H264_BY_OS = {
    "darwin": ("h264_videotoolbox",),
    "windows": ("h264_nvenc", "h264_amf", "h264_qsv"),
    "linux": ("h264_nvenc", "h264_qsv", "h264_amf"),
}
_HW_HEVC_BY_OS = {
    "darwin": ("hevc_videotoolbox",),
    "windows": ("hevc_nvenc", "hevc_amf", "hevc_qsv"),
    "linux": ("hevc_nvenc", "hevc_qsv", "hevc_amf"),
}


_VERIFIED_HW_ENCODERS: dict[str, dict[str, bool]] = {}


def verify_hardware_encoder_runtime(ffmpeg: str, encoder: str, *, refresh: bool = False) -> bool:
    """Actually test-encode 2 tiny frames to prove a hardware encoder works at runtime."""
    enc = (encoder or "").strip().lower()
    if not enc or enc in ("libx264", "libx265"):
        return True
    try:
        exe = resolve_ffmpeg(ffmpeg)
    except ValueError:
        return False
    with _HW_LOCK:
        cached = None if refresh else _VERIFIED_HW_ENCODERS.get(exe, {}).get(enc)
    if cached is not None:
        return cached
    ok = False
    try:
        proc = subprocess.run(
            [
                exe, "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "color=c=black:s=128x128:r=10:d=0.2",
                "-frames:v", "2", "-pix_fmt", "yuv420p",
                "-c:v", enc, "-f", "null", "-",
            ],
            capture_output=True, text=True, timeout=10,
        )
        ok = proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        ok = False
    with _HW_LOCK:
        _VERIFIED_HW_ENCODERS.setdefault(exe, {})[enc] = ok
        if not ok:
            _FAILED_HW_ENCODERS.setdefault(exe, set()).add(enc)
    return ok


def detect_hardware_encoders(ffmpeg: str = "ffmpeg", *, refresh: bool = False, verify_runtime: bool = False) -> dict:
    """Detect FFmpeg hardware video encoders honestly (cached per executable).

    Note: listing an encoder in ``ffmpeg -encoders`` proves the FFmpeg build was
    compiled with it, not that a compatible GPU driver is present at runtime.
    Always invoke encodes through :func:`run_with_encoder_fallback` so missing
    drivers cleanly fall back to ``libx264``.
    """
    try:
        exe = resolve_ffmpeg(ffmpeg)
    except ValueError:
        exe = str(ffmpeg or "ffmpeg")
    plat = platform.system().lower()
    with _HW_LOCK:
        names = None if refresh else _ENCODER_CACHE.get(exe)
    if names is None:
        found: set[str] = set()
        try:
            proc = subprocess.run([exe, "-hide_banner", "-encoders"],
                                  capture_output=True, text=True, timeout=15)
            for line in (proc.stdout or "").splitlines():
                m = re.match(r"^\s*V[A-Z.]{5}\s+([a-zA-Z0-9_]+)\s", line)
                if m:
                    found.add(m.group(1).lower())
        except (OSError, subprocess.SubprocessError):
            pass
        with _HW_LOCK:
            _ENCODER_CACHE[exe] = found
            names = found
    with _HW_LOCK:
        failed = set(_FAILED_HW_ENCODERS.get(exe, set()))
    h264_order = _HW_H264_BY_OS.get(plat, ())
    hevc_order = _HW_HEVC_BY_OS.get(plat, ())
    h264_hw = [e for e in h264_order if e in names and e not in failed]
    hevc_hw = [e for e in hevc_order if e in names and e not in failed]
    verified_map: dict[str, bool] = {}
    if verify_runtime:
        for e in list(h264_hw) + list(hevc_hw):
            verified_map[e] = verify_hardware_encoder_runtime(exe, e, refresh=refresh)
        with _HW_LOCK:
            failed = set(_FAILED_HW_ENCODERS.get(exe, set()))
        h264_hw = [e for e in h264_hw if verified_map.get(e)]
        hevc_hw = [e for e in hevc_hw if verified_map.get(e)]
    else:
        with _HW_LOCK:
            verified_map = dict(_VERIFIED_HW_ENCODERS.get(exe, {}))
    return {
        "ffmpeg": exe,
        "platform": plat,
        "h264": h264_hw,
        "hevc": hevc_hw,
        "compiled_in_h264": [e for e in h264_order if e in names],
        "preferred_h264": h264_hw[0] if h264_hw else "libx264",
        "preferred_hevc": hevc_hw[0] if hevc_hw else "libx265",
        "software_only": not h264_hw and not hevc_hw,
        "failed_runtime": sorted(failed),
        "runtime_verified": verified_map,
        "detection_note": "runtime_verified" if verify_runtime else "compiled_in_until_runtime_verified",
    }


def mark_hardware_encoder_failed(ffmpeg: str, encoder: str) -> None:
    """Remember that a hardware encoder failed at runtime so future calls skip it."""
    try:
        exe = resolve_ffmpeg(ffmpeg)
    except ValueError:
        exe = str(ffmpeg or "ffmpeg")
    with _HW_LOCK:
        _FAILED_HW_ENCODERS.setdefault(exe, set()).add(encoder.lower())


def select_video_encode_args(
    ffmpeg: str = "ffmpeg",
    *,
    codec: str = "h264",
    quality_mode: str = "balanced",
    fast_preset: bool = False,
    crf: int = 18,
    hardware: bool = True,
) -> tuple[list[str], str, bool]:
    """Return ``(ffmpeg_video_args, encoder_name, is_hardware)``.

    ``CINEMA`` and ``lossless`` modes always keep deterministic software
    ``libx264``/``libx265`` CRF encoding for exact quality control.
    """
    qm = str(quality_mode or "balanced").strip().lower()
    use_hevc = str(codec or "h264").strip().lower() in ("hevc", "h265")
    sw_codec = "libx265" if use_hevc else "libx264"
    preset = "veryfast" if fast_preset else ("slow" if qm in ("cinema", "studio") else "medium")
    sw_args = ["-c:v", sw_codec, "-preset", preset, "-crf", str(int(crf)), "-pix_fmt", "yuv420p"]
    if not hardware or qm in ("cinema", "lossless", "studio"):
        return sw_args, sw_codec, False
    info = detect_hardware_encoders(ffmpeg)
    enc = info["preferred_hevc"] if use_hevc else info["preferred_h264"]
    if enc == sw_codec:
        return sw_args, sw_codec, False
    if enc.endswith("_videotoolbox"):
        qv = "68" if qm in ("premium", "high") else "60"
        return ["-c:v", enc, "-q:v", qv, "-allow_sw", "1", "-pix_fmt", "yuv420p"], enc, True
    if enc.endswith("_nvenc"):
        npreset = "p4" if fast_preset else ("p6" if qm in ("premium", "high") else "p5")
        cq = str(max(14, int(crf)))
        return ["-c:v", enc, "-preset", npreset, "-rc", "vbr", "-cq", cq, "-b:v", "0", "-pix_fmt", "yuv420p"], enc, True
    if enc.endswith("_amf"):
        aq = "speed" if fast_preset else ("quality" if qm in ("premium", "high") else "balanced")
        qp = max(14, int(crf))
        return ["-c:v", enc, "-quality", aq, "-rc", "cqp", "-qp_i", str(qp), "-qp_p", str(qp + 2), "-pix_fmt", "yuv420p"], enc, True
    if enc.endswith("_qsv"):
        qp = "veryfast" if fast_preset else "medium"
        gq = str(max(16, int(crf) + 2))
        return ["-c:v", enc, "-preset", qp, "-global_quality", gq, "-pix_fmt", "yuv420p"], enc, True
    return sw_args, sw_codec, False


def run_with_encoder_fallback(
    ffmpeg: str,
    cmd_builder: Callable[[list[str]], list[str]],
    *,
    codec: str = "h264",
    quality_mode: str = "balanced",
    fast_preset: bool = False,
    crf: int = 18,
    hardware: bool = True,
    timeout: int = 1800,
) -> tuple[subprocess.CompletedProcess, str, bool]:
    """Run an FFmpeg command, cascading across hardware encoders before ``libx264``/``libx265``."""
    tried: set[str] = set()
    while True:
        v_args, enc, is_hw = select_video_encode_args(
            ffmpeg, codec=codec, quality_mode=quality_mode,
            fast_preset=fast_preset, crf=crf, hardware=hardware and (len(tried) < 4),
        )
        if enc in tried:
            sw_args, sw_enc, _ = select_video_encode_args(
                ffmpeg, codec=codec, quality_mode=quality_mode,
                fast_preset=fast_preset, crf=crf, hardware=False,
            )
            proc = subprocess.run(cmd_builder(sw_args), capture_output=True, text=True, timeout=timeout)
            return proc, sw_enc, False
        tried.add(enc)
        proc = subprocess.run(cmd_builder(v_args), capture_output=True, text=True, timeout=timeout)
        if proc.returncode == 0 or not is_hw:
            return proc, enc, is_hw
        mark_hardware_encoder_failed(ffmpeg, enc)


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
                   focus_x: float = 0.5, focus_y: float = 0.5,
                   video_encode_args: list[str] | None = None) -> list[str]:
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
    if video_encode_args is not None:
        v_args = list(video_encode_args)
    else:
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


def _classify_resolution(source: tuple[int, int] | None, width: int, height: int, quality: str) -> tuple[str, bool, str, str]:
    if source is None:
        return (
            "unknown", False,
            f"{quality} (source resolution unknown — target {width}x{height})",
            f"{quality} (résolution source inconnue — cible {width}x{height})",
        )
    if (source[0] * source[1]) < (width * height):
        return (
            "upscaled", True,
            f"{quality} (upscaled from {source[0]}x{source[1]} via Lanczos)",
            f"{quality} (agrandi depuis {source[0]}x{source[1]} via Lanczos)",
        )
    if (source[0] * source[1]) > (width * height):
        return (
            "downscaled", False,
            f"{quality} (downscaled from {source[0]}x{source[1]})",
            f"{quality} (réduit depuis {source[0]}x{source[1]})",
        )
    return (
        "native", False,
        f"{quality} (native {width}x{height})",
        f"{quality} (natif {width}x{height})",
    )


def export_clip(input_path: str | Path, output_path: str | Path, aspect: str, quality: str = "full_hd",
                *, ffmpeg: str = "ffmpeg", mute: bool = False, fit: str = "pad",
                fps: int = 24, fast_preset: bool = False,
                hardware: bool = False, quality_mode: str = "balanced",
                watermark_config: dict | None = None,
                timeout: int = 3600, dry_run: bool = False) -> dict:
    """Run (or preview) one export with optional smart_crop, HW encoder & watermark. Probes output honestly."""
    input_path = Path(input_path)
    if not input_path.is_file():
        raise ValueError("Input video not found")
    quality = normalize_quality(quality)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    focus_x, focus_y = (0.5, 0.5)
    if fit == "smart_crop" and not dry_run:
        focus_x, focus_y = detect_smart_crop_focus(input_path, ffmpeg=ffmpeg)
    v_args: list[str] | None = None
    enc_name = "libx264"
    is_hw = False
    if hardware and not dry_run:
        v_args, enc_name, is_hw = select_video_encode_args(
            ffmpeg, quality_mode=quality_mode, fast_preset=fast_preset, crf=16, hardware=True,
        )
    command = export_command(input_path, output_path, aspect, quality,
                             ffmpeg=ffmpeg, mute=mute, fit=fit, fps=fps, fast_preset=fast_preset,
                             focus_x=focus_x, focus_y=focus_y, video_encode_args=v_args)
    width, height = ASPECTS[aspect][quality]
    source = _probe_resolution(input_path, ffmpeg)
    resolution_kind, upscaled, label_en, label_fr = _classify_resolution(source, width, height, quality)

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
        "encoder": enc_name,
        "hardware_accelerated": is_hw,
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
    if completed.returncode != 0 and is_hw:
        mark_hardware_encoder_failed(exe, enc_name)
        command = export_command(input_path, output_path, aspect, quality,
                                 ffmpeg=exe, mute=mute, fit=fit, fps=fps, fast_preset=fast_preset,
                                 focus_x=focus_x, focus_y=focus_y, video_encode_args=None)
        enc_name = "libx264"
        is_hw = False
        result["command"] = command
        result["encoder"] = enc_name
        result["hardware_accelerated"] = False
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


def export_multiformat_single_pass(
    input_path: str | Path,
    output_dir: str | Path,
    specs: list[dict],
    *,
    ffmpeg: str = "ffmpeg",
    fast_preset: bool = False,
    hardware: bool = True,
    quality_mode: str = "balanced",
    watermark_config: dict | None = None,
    timeout: int = 3600,
    dry_run: bool = False,
) -> dict:
    """Decode one master video ONCE and export all requested formats in a single FFmpeg pass."""
    src = Path(input_path)
    if not src.is_file():
        raise ValueError("Source video not found")
    if not specs:
        raise ValueError("At least one export spec is required")
    if len(specs) > 12:
        raise ValueError("Maximum 12 exports per batch")
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    exe = resolve_ffmpeg(ffmpeg) if not dry_run else str(ffmpeg or "ffmpeg")

    norm_specs: list[dict] = []
    needs_smart = False
    for spec in specs:
        aspect = str(spec.get("aspect", "16:9"))
        if aspect not in ASPECTS:
            raise ValueError(f"Unknown aspect {aspect!r} — choose one of {', '.join(ASPECTS)}")
        quality = normalize_quality(str(spec.get("quality", "full_hd")))
        if quality not in QUALITIES:
            raise ValueError(f"Quality must be one of {', '.join(QUALITIES)}")
        fit = str(spec.get("fit", "pad"))
        if fit not in FIT_MODES:
            raise ValueError(f"Fit mode must be one of {', '.join(FIT_MODES)}")
        fps = max(1, min(120, int(spec.get("fps", 24) or 24)))
        mute = bool(spec.get("mute", False))
        width, height = ASPECTS[aspect][quality]
        if fit == "smart_crop":
            needs_smart = True
        target = out_dir / f"{src.stem}-{aspect.replace(':', 'x')}-{quality}-{fit}.mp4"
        norm_specs.append({
            "aspect": aspect, "quality": quality, "fit": fit, "fps": fps,
            "mute": mute, "width": width, "height": height, "target": target,
        })

    src_probe = probe_media(src, exe) if not dry_run else {"has_audio": False, "width": None, "height": None}
    source = (src_probe["width"], src_probe["height"]) if (src_probe.get("width") and src_probe.get("height")) else None
    has_audio = bool(src_probe.get("has_audio"))
    focus_x, focus_y = (0.5, 0.5)
    if needs_smart and not dry_run:
        focus_x, focus_y = detect_smart_crop_focus(src, ffmpeg=exe)

    n = len(norm_specs)
    filters: list[str] = []
    if n > 1:
        split_outs = "".join(f"[sv{i}]" for i in range(n))
        filters.append(f"[0:v]split={n}{split_outs}")
    for i, sp in enumerate(norm_specs):
        src_lbl = f"[sv{i}]" if n > 1 else "[0:v]"
        sc = _scale_filter(sp["width"], sp["height"], sp["fit"], sp["fps"], focus_x=focus_x, focus_y=focus_y)
        filters.append(f"{src_lbl}{sc}[ov{i}]")
    fc = ";".join(filters)

    def _build_cmd(v_args: list[str]) -> list[str]:
        cmd = [exe, "-nostdin", "-y", "-v", "error", "-i", str(src), "-filter_complex", fc]
        for i, sp in enumerate(norm_specs):
            cmd += ["-map", f"[ov{i}]", *v_args]
            if has_audio and not sp["mute"]:
                cmd += ["-map", "0:a:0", *AUDIO_ENCODE_ARGS]
            else:
                cmd += ["-an", "-movflags", "+faststart"]
            cmd.append(str(sp["target"].resolve()))
        return cmd

    # Match VIDEO_ENCODE_ARGS (CRF 6) when software-encoding so single-pass vs multi-pass
    # remain identical-parameter comparisons; hardware paths use their own VBR/CQ mapping.
    target_crf = 16 if (hardware and quality_mode not in ("cinema", "lossless", "studio")) else 6
    preview_vargs, enc_name, is_hw = select_video_encode_args(
        exe, quality_mode=quality_mode if (hardware or not fast_preset) else "studio",
        fast_preset=fast_preset, crf=target_crf if hardware else 6, hardware=hardware and not dry_run,
    )
    if dry_run:
        outputs = []
        for sp in norm_specs:
            rk, up, le, lf = _classify_resolution(source, sp["width"], sp["height"], sp["quality"])
            outputs.append({
                "aspect": sp["aspect"], "quality": sp["quality"], "fit": sp["fit"], "fps": sp["fps"],
                "focus": [focus_x, focus_y] if sp["fit"] == "smart_crop" else None,
                "output": str(sp["target"]), "ran": False, "dry_run": True,
                "encoder": enc_name, "hardware_accelerated": is_hw,
                "target_resolution": f"{sp['width']}x{sp['height']}",
                "source_resolution": f"{source[0]}x{source[1]}" if source else "unknown",
                "upscaled": up, "resolution_kind": rk, "label_en": le, "label_fr": lf,
            })
        return {
            "count": len(outputs), "single_pass": True, "command": _build_cmd(preview_vargs),
            "encoder": enc_name, "hardware_accelerated": is_hw, "elapsed_s": 0.0, "outputs": outputs,
        }

    t0 = time.perf_counter()
    proc, enc_name, is_hw = run_with_encoder_fallback(
        exe, _build_cmd,
        quality_mode=quality_mode if hardware else "studio",
        fast_preset=fast_preset,
        crf=target_crf,
        hardware=hardware, timeout=timeout,
    )
    if proc.returncode != 0:
        raise ValueError(f"Single-pass multi-format export failed: {(proc.stderr or '').strip()[:400]}")

    outputs: list[dict] = []
    for sp in norm_specs:
        target = sp["target"]
        wm_info = None
        if watermark_config and watermark_config.get("enabled"):
            from . import watermark as wm_mod
            wm_tmp = target.with_name(f".{target.stem}-wm{target.suffix}")
            wm_cfg = dict(watermark_config)
            wm_cfg.setdefault("fast_preset", fast_preset)
            wm_res = wm_mod.apply_watermark(target, wm_tmp, wm_cfg, ffmpeg=exe, timeout=timeout)
            if wm_res.get("applied") and wm_tmp.is_file() and wm_tmp.stat().st_size > 0:
                wm_tmp.replace(target)
                wm_info = {"applied": True, "mode": wm_res.get("mode"), "smart_corner": wm_res.get("smart_corner", "")}
            else:
                wm_tmp.unlink(missing_ok=True)
        probe = probe_media(target, exe)
        if not probe["exists"] or probe["bytes"] == 0 or not probe["has_video"]:
            raise ValueError(f"Single-pass export produced empty file: {target.name}")
        rk, up, le, lf = _classify_resolution(source, sp["width"], sp["height"], sp["quality"])
        rec = {
            "aspect": sp["aspect"], "quality": sp["quality"], "fit": sp["fit"], "fps": sp["fps"],
            "focus": [focus_x, focus_y] if sp["fit"] == "smart_crop" else None,
            "output": str(target), "ran": True, "dry_run": False,
            "encoder": enc_name, "hardware_accelerated": is_hw, "single_pass": True,
            "target_resolution": f"{sp['width']}x{sp['height']}",
            "source_resolution": f"{source[0]}x{source[1]}" if source else "unknown",
            "actual_resolution": f"{probe['width']}x{probe['height']}" if probe.get("width") and probe.get("height") else f"{sp['width']}x{sp['height']}",
            "upscaled": up, "resolution_kind": rk, "label_en": le, "label_fr": lf,
            "probe": probe, "bytes": probe["bytes"],
        }
        if wm_info:
            rec["watermark"] = wm_info
        outputs.append(rec)

    return {
        "count": len(outputs),
        "single_pass": True,
        "encoder": enc_name,
        "hardware_accelerated": is_hw,
        "elapsed_s": round(time.perf_counter() - t0, 3),
        "outputs": outputs,
    }
