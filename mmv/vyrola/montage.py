"""Magic Montage — real FFmpeg assembly of scenes + multi-track audio.

Assembles rendered scene clips into one MP4 with normalized resolution/fps,
music / voice / dialogues / sound effects / ambience tracks (including per-track
start_seconds offsets via ``adelay``), per-track volumes and master fades,
optional crossfade transitions, subtitles (SRT burned when libass is available,
or preserved as SRT sidecar), and an optional Pillow-rendered credits end card.
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import textwrap
from pathlib import Path

from .export import _probe_resolution, run_with_encoder_fallback

TRACK_KINDS = ("music", "voice", "dialogue", "sfx", "ambience")
_SUBTITLES_FILTER_CACHE: dict[str, bool] = {}
_FFPROBE_CACHE: dict[str, str] = {}


def _ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:                                  # pragma: no cover
        raise ValueError("FFmpeg is required for montage.") from exc


def escape_concat_path(path: str | Path) -> str:
    """Escape a path for FFmpeg concat demuxer on POSIX and Windows."""
    posix = Path(path).resolve().as_posix()
    return posix.replace("'", r"'\''")


def escape_filter_path(path: str | Path) -> str:
    """Escape a path for FFmpeg libass ``subtitles='...'`` filter (incl. Windows C:/)."""
    posix = Path(path).resolve().as_posix()
    posix = posix.replace("\\", r"\\")
    posix = posix.replace(":", r"\:")
    posix = posix.replace("'", r"\'")
    posix = posix.replace("[", r"\[").replace("]", r"\]")
    posix = posix.replace(",", r"\,")
    return posix


def _has_subtitles_filter(ffmpeg: str) -> bool:
    if ffmpeg in _SUBTITLES_FILTER_CACHE:
        return _SUBTITLES_FILTER_CACHE[ffmpeg]
    try:
        out = subprocess.run([ffmpeg, "-hide_banner", "-filters"],
                             capture_output=True, text=True, timeout=15)
        ok = " subtitles " in (out.stdout or "")
    except (OSError, subprocess.SubprocessError):
        ok = False
    _SUBTITLES_FILTER_CACHE[ffmpeg] = ok
    return ok


def _resolve_ffprobe(ffmpeg: str) -> str:
    if ffmpeg in _FFPROBE_CACHE:
        return _FFPROBE_CACHE[ffmpeg]
    ff_path = Path(ffmpeg)
    cand_name = "ffprobe.exe" if ff_path.suffix.lower() == ".exe" else "ffprobe"
    sibling = ff_path.parent / cand_name
    found = str(sibling) if sibling.is_file() else (shutil.which("ffprobe") or "")
    _FFPROBE_CACHE[ffmpeg] = found
    return found


def _probe_duration(ffmpeg: str, path: str | Path, timeout: int = 120) -> float:
    probe = subprocess.run([ffmpeg, "-i", str(path)], capture_output=True, text=True,
                           timeout=timeout)
    match = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", probe.stderr or "")
    if not match:
        return 5.0
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def _render_credits_clip(ffmpeg: str, text: str, output_mp4: Path, width: int, height: int,
                         seconds: float = 2.5, fps: int = 24, *,
                         hardware: bool = True, quality_mode: str = "balanced") -> Path | None:
    """Render a clean Pillow dark end-card with credits text (no libfreetype needed)."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        return None
    card_png = output_mp4.with_suffix(".png")
    img = Image.new("RGB", (width, height), (12, 4, 7))
    draw = ImageDraw.Draw(img)
    # Subtle crimson cinema bar
    bar_h = max(4, height // 180)
    draw.rectangle([(width // 6, height // 2 - 70), (width - width // 6, height // 2 - 70 + bar_h)],
                   fill=(220, 20, 56))
    font = None
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "C:/Windows/Fonts/arialbd.ttf",
    ):
        if Path(candidate).is_file():
            try:
                font = ImageFont.truetype(candidate, max(20, width // 30))
                break
            except Exception:
                pass
    if font is None:
        font = ImageFont.load_default()
    wrapped = []
    for raw_line in text.strip().splitlines():
        wrapped.extend(textwrap.wrap(raw_line.strip(), width=38) or [""])
    wrapped = wrapped[:8]
    y = height // 2 - (len(wrapped) * 20)
    for line in wrapped:
        bbox = draw.textbbox((0, 0), line, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        draw.text(((width - tw) // 2, y), line, fill=(248, 244, 245), font=font)
        y += th + 14
    img.save(card_png, "PNG")
    try:
        completed, _, _ = run_with_encoder_fallback(
            ffmpeg,
            lambda v_args: [ffmpeg, "-nostdin", "-y", "-v", "error", "-loop", "1",
                            "-i", str(card_png), "-t", f"{seconds:.2f}",
                            "-vf", f"fps={fps},setsar=1,format=yuv420p",
                            *v_args, str(output_mp4)],
            quality_mode=quality_mode, fast_preset=True, crf=18, hardware=hardware, timeout=120,
        )
        return output_mp4 if completed.returncode == 0 and output_mp4.is_file() else None
    finally:
        card_png.unlink(missing_ok=True)


def _mix_audio(tracks: list[dict], target: Path, *, master_volume: float = 1.0,
               fade_in: float = 0.0, fade_out: float = 0.0,
               fade_out_start: float | None = None, total_seconds: float | None = None,
               duck_music: bool = False, timeout: int = 600) -> Path | None:
    """Mix audio tracks with per-track volume, start_seconds delay, fades & optional voice ducking."""
    provided = [track for track in tracks if track.get("path")]
    missing = [track["path"] for track in provided if not Path(track["path"]).is_file()]
    if missing:
        raise ValueError(f"Audio track file not found: {missing[0]}")
    valid = [track for track in provided if Path(track["path"]).is_file()]
    if not valid:
        return None
    ffmpeg = _ffmpeg()

    def _run_mix(*, use_duck: bool) -> subprocess.CompletedProcess:
        command = [ffmpeg, "-nostdin", "-y", "-v", "error"]
        for track in valid:
            command += ["-i", str(track["path"])]
        filters, labels = [], []
        voice_labels, music_labels, other_labels = [], [], []
        for index, track in enumerate(valid):
            volume = max(0.0, min(2.0, float(track.get("volume", 1.0))))
            delay_ms = max(0, int(round(float(track.get("start_seconds", 0.0) or 0.0) * 1000)))
            chain_parts = [f"volume={volume:.3f}"]
            if delay_ms > 0:
                chain_parts.append(f"adelay={delay_ms}|{delay_ms}")
            lbl = f"[a{index}]"
            filters.append(f"[{index}:a]{','.join(chain_parts)}{lbl}")
            labels.append(lbl)
            kind = str(track.get("kind") or "").strip().lower()
            if kind in ("voice", "dialogue"):
                voice_labels.append(lbl)
            elif kind == "music":
                music_labels.append(lbl)
            else:
                other_labels.append(lbl)
        if use_duck and voice_labels and music_labels:
            if len(voice_labels) == 1:
                filters.append(f"{voice_labels[0]}asplit=2[vkey][vmix]")
            else:
                filters.append(f"{''.join(voice_labels)}amix=inputs={len(voice_labels)}:duration=longest:normalize=0,asplit=2[vkey][vmix]")
            if len(music_labels) == 1:
                mus_in = music_labels[0]
            else:
                filters.append(f"{''.join(music_labels)}amix=inputs={len(music_labels)}:duration=longest:normalize=0[mbus]")
                mus_in = "[mbus]"
            filters.append(f"{mus_in}[vkey]sidechaincompress=threshold=0.03:ratio=6:attack=30:release=350[mduck]")
            final_inputs = ["[mduck]", "[vmix]", *other_labels]
            filters.append(f"{''.join(final_inputs)}amix=inputs={len(final_inputs)}:duration=longest:normalize=0[mix]")
        elif len(labels) == 1:
            filters.append(f"{labels[0]}acopy[mix]")
        else:
            filters.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:normalize=0[mix]")
        chain = f"[mix]volume={master_volume:.3f}"
        if fade_in > 0:
            chain += f",afade=t=in:d={fade_in:.2f}"
        if fade_out > 0:
            start = fade_out_start if fade_out_start is not None else 0.0
            chain += f",afade=t=out:st={max(0.0, start):.2f}:d={fade_out:.2f}"
        if total_seconds and total_seconds > 0:
            chain += f",atrim=0:{total_seconds:.3f}"
        filters.append(chain + "[out]")
        command += ["-filter_complex", ";".join(filters), "-map", "[out]",
                    "-c:a", "aac", "-b:a", "320k", str(target)]
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout)

    completed = _run_mix(use_duck=bool(duck_music))
    if completed.returncode != 0 and duck_music:
        completed = _run_mix(use_duck=False)
    if completed.returncode != 0:
        raise ValueError(f"Audio mix failed: {completed.stderr.strip()[:300]}")
    return target


def write_srt(path: Path, lines: list[dict]) -> Path:
    """Write an SRT subtitle file from [{start, end, text}]."""
    def stamp(seconds: float) -> str:
        milliseconds = int(round(max(0.0, seconds) * 1000))
        hours, rest = divmod(milliseconds, 3_600_000)
        minutes, rest = divmod(rest, 60_000)
        secs, millis = divmod(rest, 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

    path.parent.mkdir(parents=True, exist_ok=True)
    blocks = []
    for index, line in enumerate(lines, start=1):
        blocks.append(f"{index}\n{stamp(line['start'])} --> {stamp(line['end'])}\n{line['text']}\n")
    path.write_text("\n".join(blocks), encoding="utf-8")
    return path


def _norm_filter(idx: int, width: int, height: int, fps: int, fit: str = "pad") -> str:
    if fit == "crop":
        core = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
    elif fit == "fill":
        core = f"scale={width}:{height}"
    else:
        core = f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black"
    return f"[{idx}:v]{core},setsar=1,fps={fps},format=yuv420p[n{idx}]"


MAX_FILTER_INPUTS = 48
MAX_CONCAT_BATCH = 64


def _parse_ratio(val: str) -> float:
    if not val:
        return 0.0
    if "/" in val:
        num, den = val.split("/", 1)
        try:
            d = float(den)
            return float(num) / d if d else 0.0
        except ValueError:
            return 0.0
    try:
        return float(val)
    except ValueError:
        return 0.0


def _probe_stream_ffprobe(ffprobe: str, p: Path, timeout: int = 30) -> dict | None:
    try:
        proc = subprocess.run(
            [ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(p)],
            capture_output=True, text=True, timeout=timeout,
        )
        if proc.returncode != 0:
            return None
        data = json.loads(proc.stdout or "{}")
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    fmt = data.get("format") or {}
    streams = data.get("streams") or []
    vid = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not vid:
        return {"ok": False, "path": str(p), "reason": "missing_video_stream"}
    try:
        duration = float(fmt.get("duration") or vid.get("duration") or 0.0)
    except (TypeError, ValueError):
        duration = 0.0
    if duration <= 0.0:
        return {"ok": False, "path": str(p), "reason": "non_positive_duration"}
    try:
        start_time = float(fmt.get("start_time") or vid.get("start_time") or 0.0)
    except (TypeError, ValueError):
        start_time = 0.0
    width = int(vid.get("width") or 0)
    height = int(vid.get("height") or 0)
    pix_fmt = str(vid.get("pix_fmt") or "").lower()
    fps = _parse_ratio(str(vid.get("avg_frame_rate") or vid.get("r_frame_rate") or ""))
    if width <= 0 or height <= 0 or fps <= 0.0 or not pix_fmt:
        return {"ok": False, "path": str(p), "reason": "incomplete_video_metadata"}
    sar = str(vid.get("sample_aspect_ratio") or "1:1")
    if sar in ("0:1", "N/A", ""):
        sar = "1:1"
    tb = str(vid.get("time_base") or "")
    tbn = tb.split("/", 1)[1].lower() if "/" in tb else tb.lower()
    aud = next((s for s in streams if s.get("codec_type") == "audio"), None)
    has_audio = aud is not None
    a_codec = str(aud.get("codec_name") or "").lower() if aud else ""
    sample_rate = int(aud.get("sample_rate") or 0) if aud else 0
    channels = str(aud.get("channel_layout") or (f"{aud.get('channels')}ch" if aud.get("channels") else "")).lower() if aud else ""
    return {
        "ok": True,
        "path": str(p),
        "duration": round(duration, 4),
        "start_time": round(start_time, 4),
        "v_codec": str(vid.get("codec_name") or "").lower(),
        "pix_fmt": pix_fmt,
        "width": width,
        "height": height,
        "fps": round(fps, 3),
        "sar": sar,
        "tbn": tbn,
        "has_audio": has_audio,
        "a_codec": a_codec,
        "sample_rate": sample_rate,
        "channels": channels,
    }


def probe_stream_signature(ffmpeg: str, path: str | Path, timeout: int = 30, *,
                           prefer_ffprobe: bool = True) -> dict:
    """Inspect video, audio, and timestamp metadata (uses ``ffprobe`` if present, else ``ffmpeg -i``).

    Returns a normalized dict with ``ok=True`` only when essential video and
    timestamp fields were parsed unambiguously.
    """
    p = Path(path)
    if not p.is_file() or p.stat().st_size == 0:
        return {"ok": False, "path": str(p), "reason": "missing_or_empty"}
    if prefer_ffprobe:
        fp = _resolve_ffprobe(ffmpeg)
        if fp:
            parsed = _probe_stream_ffprobe(fp, p, timeout=timeout)
            if parsed is not None:
                return parsed
    try:
        proc = subprocess.run([ffmpeg, "-hide_banner", "-i", str(p)], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "path": str(p), "reason": f"probe_error:{exc}"}
    err = proc.stderr or ""
    dur_m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
    if not dur_m:
        return {"ok": False, "path": str(p), "reason": "missing_duration"}
    duration = int(dur_m.group(1)) * 3600 + int(dur_m.group(2)) * 60 + float(dur_m.group(3))
    if duration <= 0.0:
        return {"ok": False, "path": str(p), "reason": "non_positive_duration"}

    start_m = re.search(r"start:\s*(-?\d+(?:\.\d+)?)", err)
    start_time = float(start_m.group(1)) if start_m else 0.0

    vid_m = re.search(r"Stream #\d+:\d+(?:\[0x[0-9a-fA-F]+\])?(?:\([^)]*\))?:\s*Video:\s*([^\r\n]+)", err)
    if not vid_m:
        return {"ok": False, "path": str(p), "reason": "missing_video_stream"}
    vline = vid_m.group(1)
    v_codec = vline.split(",")[0].strip().split()[0].lower()
    # Second comma-separated field holds pixel format (possibly followed by color metadata in parens)
    v_parts = [seg.strip() for seg in re.sub(r"\([^)]*\)", "", vline).split(",")]
    pix_fmt = v_parts[1].split()[0].lower() if len(v_parts) > 1 and v_parts[1] else ""
    res_m = re.search(r"(\d{2,5})x(\d{2,5})", vline)
    fps_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:fps|tbr)", vline)
    tbn_m = re.search(r"(\d+(?:\.\d+)?[kKmM]?)\s*tbn", vline)
    sar_m = re.search(r"SAR\s+(\d+:\d+)", vline)
    if not res_m or not fps_m or not pix_fmt:
        return {"ok": False, "path": str(p), "reason": "incomplete_video_metadata"}
    width, height = int(res_m.group(1)), int(res_m.group(2))
    fps = float(fps_m.group(1))
    sar = sar_m.group(1) if sar_m else "1:1"
    tbn = tbn_m.group(1).lower() if tbn_m else ""

    aud_m = re.search(r"Stream #\d+:\d+(?:\[0x[0-9a-fA-F]+\])?(?:\([^)]*\))?:\s*Audio:\s*([^\r\n]+)", err)
    has_audio = bool(aud_m)
    a_codec = ""
    sample_rate = 0
    channels = ""
    if aud_m:
        aline = aud_m.group(1)
        a_codec = aline.split(",")[0].strip().split()[0].lower()
        sr_m = re.search(r"(\d+)\s*Hz", aline)
        sample_rate = int(sr_m.group(1)) if sr_m else 0
        aparts = [seg.strip() for seg in re.sub(r"\([^)]*\)", "", aline).split(",")]
        channels = aparts[2].lower() if len(aparts) > 2 else ""

    return {
        "ok": True,
        "path": str(p),
        "duration": round(duration, 4),
        "start_time": round(start_time, 4),
        "v_codec": v_codec,
        "pix_fmt": pix_fmt,
        "width": width,
        "height": height,
        "fps": round(fps, 3),
        "sar": sar,
        "tbn": tbn,
        "has_audio": has_audio,
        "a_codec": a_codec,
        "sample_rate": sample_rate,
        "channels": channels,
    }


def probe_streams_parallel(
    ffmpeg: str,
    clips: list[str | Path],
    *,
    max_workers: int = 0,
    timeout: int = 30,
) -> list[dict]:
    """Probe multiple clips concurrently, deduplicating identical file paths."""
    if not clips:
        return []
    keys: list[str] = []
    unique_paths: list[str | Path] = []
    seen: set[str] = set()
    for c in clips:
        try:
            k = str(Path(c).resolve())
        except OSError:
            k = str(c)
        keys.append(k)
        if k not in seen:
            seen.add(k)
            unique_paths.append(c)
    if len(unique_paths) == 1:
        sig = probe_stream_signature(ffmpeg, unique_paths[0], timeout=timeout)
        return [dict(sig, path=str(c)) for c in clips]
    workers = int(max_workers or 0)
    if workers <= 0:
        workers = min(8, max(2, os.cpu_count() or 2))
    workers = min(workers, len(unique_paths))
    by_key: dict[str, dict] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda p: probe_stream_signature(ffmpeg, p, timeout=timeout), unique_paths))
    for p, sig in zip(unique_paths, results):
        try:
            k = str(Path(p).resolve())
        except OSError:
            k = str(p)
        by_key[k] = sig
    return [dict(by_key[k], path=str(c)) for k, c in zip(keys, clips)]


def check_stream_copy_compatible(
    ffmpeg: str,
    clips: list[str | Path],
    *,
    target_width: int = 0,
    target_height: int = 0,
    target_fps: int = 0,
    max_start_offset: float = 0.15,
    signatures: list[dict] | None = None,
    parallel: bool = True,
) -> dict:
    """Strictly verify video, audio, and timestamp compatibility before ``-c copy``.

    Returns ``{"compatible": bool, "reasons": [...], "signatures": [...]}``.
    Safe-by-default: any unparseable stream, timestamp skew, or audio mismatch
    forces ``compatible=False`` so the caller falls back to clean re-encoding.
    """
    if signatures is not None and len(signatures) == len(clips):
        sigs = list(signatures)
    elif parallel and len(clips) >= 2:
        sigs = probe_streams_parallel(ffmpeg, clips)
    else:
        sigs = [probe_stream_signature(ffmpeg, c) for c in clips]
    reasons: list[str] = []
    if len(sigs) < 2:
        reasons.append("fewer_than_two_clips")
    for idx, sig in enumerate(sigs):
        if not sig.get("ok"):
            reasons.append(f"clip[{idx}]:{sig.get('reason', 'invalid')}")
            continue
        st = float(sig.get("start_time", 0.0))
        if st < -0.05 or st > max_start_offset:
            reasons.append(f"clip[{idx}]:timestamp_start_offset={st}")
    if reasons:
        return {"compatible": False, "reasons": reasons, "signatures": sigs}

    ref = sigs[0]
    if target_width > 0 and target_height > 0 and (ref["width"], ref["height"]) != (target_width, target_height):
        reasons.append(f"target_resolution_mismatch:{ref['width']}x{ref['height']}!={target_width}x{target_height}")
    if target_fps > 0 and abs(ref["fps"] - float(target_fps)) > 0.05:
        reasons.append(f"target_fps_mismatch:{ref['fps']}!={target_fps}")

    for idx, sig in enumerate(sigs[1:], start=1):
        for field in ("v_codec", "pix_fmt", "width", "height", "sar", "tbn", "has_audio"):
            if sig[field] != ref[field]:
                reasons.append(f"clip[{idx}]:video_{field}_mismatch:{sig[field]}!={ref[field]}")
        if abs(sig["fps"] - ref["fps"]) > 0.05:
            reasons.append(f"clip[{idx}]:fps_mismatch:{sig['fps']}!={ref['fps']}")
        if ref["has_audio"] and sig["has_audio"]:
            for field in ("a_codec", "sample_rate", "channels"):
                if sig[field] != ref[field]:
                    reasons.append(f"clip[{idx}]:audio_{field}_mismatch:{sig[field]}!={ref[field]}")

    return {"compatible": len(reasons) == 0, "reasons": reasons, "signatures": sigs}


def concat_stream_copy(
    ffmpeg: str,
    clips: list[str | Path],
    output: str | Path,
    *,
    batch_size: int = MAX_CONCAT_BATCH,
    timeout: int = 1800,
) -> Path:
    """Lossless concat via FFmpeg concat demuxer, batching hierarchically if needed."""
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    items = [str(Path(c).resolve()) for c in clips]
    bs = max(2, int(batch_size or MAX_CONCAT_BATCH))
    temps: list[Path] = []
    try:
        level = 0
        while len(items) > bs:
            next_items: list[str] = []
            for start in range(0, len(items), bs):
                chunk = items[start : start + bs]
                if len(chunk) == 1:
                    next_items.append(chunk[0])
                    continue
                inter = out.parent / f".{out.stem}-cc-l{level}-{start}.mp4"
                temps.append(inter)
                _run_concat_list(ffmpeg, chunk, inter, temps, timeout=timeout)
                next_items.append(str(inter))
            items = next_items
            level += 1
        _run_concat_list(ffmpeg, items, out, temps, timeout=timeout)
        return out
    finally:
        for tmp in temps:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


def _run_concat_list(ffmpeg: str, clips: list[str], out: Path, temps: list[Path], *, timeout: int = 1800) -> None:
    lst = out.parent / f".{out.stem}-list.txt"
    temps.append(lst)
    lst.write_text("".join(f"file '{escape_concat_path(c)}'\n" for c in clips), encoding="utf-8")
    cmd = [ffmpeg, "-nostdin", "-y", "-v", "error", "-f", "concat", "-safe", "0",
           "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(out)]
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if done.returncode != 0:
        raise ValueError(f"Stream-copy concat failed: {(done.stderr or '').strip()[:400]}")


def _mux_video_and_audio(ffmpeg: str, video_path: Path, audio_path: Path, output: Path, *,
                         timeout: int = 1800) -> None:
    """Mux a lossless video stream with a pre-mixed AAC audio file (fallback to AAC re-encode)."""
    cmd_copy = [
        ffmpeg, "-nostdin", "-y", "-v", "error",
        "-i", str(video_path), "-i", str(audio_path),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "copy", "-shortest",
        "-movflags", "+faststart", str(output),
    ]
    done = subprocess.run(cmd_copy, capture_output=True, text=True, timeout=timeout)
    if done.returncode == 0 and output.is_file() and output.stat().st_size > 0:
        return
    cmd_aac = [
        ffmpeg, "-nostdin", "-y", "-v", "error",
        "-i", str(video_path), "-i", str(audio_path),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-shortest",
        "-movflags", "+faststart", str(output),
    ]
    done = subprocess.run(cmd_aac, capture_output=True, text=True, timeout=timeout)
    if done.returncode != 0:
        raise ValueError(f"Audio/video mux failed: {(done.stderr or '').strip()[:300]}")


def assemble(clips: list[str], output: str | Path, *, audio_tracks: list[dict] | None = None,
             subtitles: str | Path | None = None, credits_text: str = "",
             transition_seconds: float = 0.0, master_volume: float = 1.0,
             fade_in: float = 0.0, fade_out: float = 1.0,
             width: int = 0, height: int = 0, fps: int = 24, fit: str = "pad",
             allow_stream_copy: bool = True, batch_size: int = MAX_FILTER_INPUTS,
             duck_music: bool = False, hardware: bool = True, quality_mode: str = "balanced",
             parallel_probe: bool = True,
             timeout: int = 1800) -> dict:
    """Assemble clips (+ audio mix, transitions, subtitles, credits card) into one MP4."""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    real_clips = [str(clip) for clip in clips if clip and Path(clip).is_file()]
    if not real_clips:
        raise ValueError("No rendered scene clips to assemble yet")
    ffmpeg = _ffmpeg()

    # Probe all clips ONCE (in parallel) to resolve dimensions, durations & copy eligibility.
    if parallel_probe and len(real_clips) >= 2:
        sigs = probe_streams_parallel(ffmpeg, real_clips)
    else:
        sigs = [probe_stream_signature(ffmpeg, c) for c in real_clips]

    # Resolve target canvas size (explicit or from first clip, falling back to 1280x720)
    if width <= 0 or height <= 0:
        if sigs and sigs[0].get("ok"):
            width, height = int(sigs[0]["width"]), int(sigs[0]["height"])
        else:
            probed = _probe_resolution(Path(real_clips[0]), ffmpeg)
            width, height = probed if probed else (1280, 720)
    # Ensure even dimensions for yuv420p
    width = max(16, int(width) - (int(width) % 2))
    height = max(16, int(height) - (int(height) % 2))
    fps = max(1, min(120, int(fps or 24)))

    temp_files: list[Path] = []
    credits_rendered = False
    try:
        if credits_text and credits_text.strip():
            credits_mp4 = output.parent / f".{output.stem}-credits.mp4"
            rendered = _render_credits_clip(ffmpeg, credits_text.strip(), credits_mp4, width, height, fps=fps,
                                            hardware=hardware, quality_mode=quality_mode)
            if rendered is not None:
                temp_files.append(rendered)
                real_clips.append(str(rendered))
                sigs.append(probe_stream_signature(ffmpeg, rendered))
                credits_rendered = True

        durations = [float(s["duration"]) if s.get("ok") else _probe_duration(ffmpeg, c)
                     for s, c in zip(sigs, real_clips)]
        use_xfade = transition_seconds > 0 and len(real_clips) > 1
        eff_trans = min(float(transition_seconds), min(durations) * 0.4) if use_xfade else 0.0
        total_seconds = sum(durations) - (eff_trans * (len(real_clips) - 1) if use_xfade else 0.0)
        total_seconds = max(0.5, total_seconds)

        # Check subtitles filter availability once; preserve SRT sidecar if libass missing.
        sub_path = Path(subtitles) if subtitles and Path(subtitles).is_file() else None
        burn_subs = bool(sub_path and _has_subtitles_filter(ffmpeg))
        sub_sidecar = ""
        if sub_path and not burn_subs:
            sidecar_target = output.with_suffix(".srt")
            shutil.copyfile(sub_path, sidecar_target)
            sub_sidecar = str(sidecar_target)

        # Fast lossless video stream-copy path (works WITH or WITHOUT extra audio tracks!)
        stream_copied = False
        stream_copy_reasons: list[str] = []
        valid_audio = [t for t in (audio_tracks or []) if t.get("path")]
        has_extra_audio = bool(valid_audio)
        if allow_stream_copy and not use_xfade and not burn_subs:
            single_ok = (
                len(real_clips) == 1
                and has_extra_audio
                and sigs[0].get("ok")
                and (sigs[0]["width"], sigs[0]["height"]) == (width, height)
                and abs(float(sigs[0]["fps"]) - float(fps)) <= 0.05
                and -0.05 <= float(sigs[0].get("start_time", 0.0)) <= 0.15
            )
            compat = (
                {"compatible": True, "reasons": [], "signatures": sigs}
                if single_ok
                else check_stream_copy_compatible(
                    ffmpeg, real_clips, target_width=width, target_height=height, target_fps=fps,
                    signatures=sigs,
                )
            )
            if compat["compatible"]:
                try:
                    if has_extra_audio:
                        fade_out_start = max(0.0, total_seconds - fade_out) if fade_out > 0 else None
                        mix_path = output.parent / f".{output.stem}-mix.m4a"
                        if len(real_clips) == 1:
                            vid_src = Path(real_clips[0])
                            mixed = _mix_audio(
                                audio_tracks or [], mix_path, master_volume=master_volume,
                                fade_in=fade_in, fade_out=fade_out, fade_out_start=fade_out_start,
                                total_seconds=total_seconds, duck_music=duck_music,
                            )
                        else:
                            vid_src = output.parent / f".{output.stem}-vcopy.mp4"
                            temp_files.append(vid_src)
                            # Overlap lossless video concat with audio mix on 2 threads.
                            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                                f_vid = pool.submit(
                                    concat_stream_copy, ffmpeg, real_clips, vid_src,
                                    batch_size=max(2, batch_size), timeout=timeout,
                                )
                                f_aud = pool.submit(
                                    _mix_audio, audio_tracks or [], mix_path,
                                    master_volume=master_volume, fade_in=fade_in, fade_out=fade_out,
                                    fade_out_start=fade_out_start, total_seconds=total_seconds,
                                    duck_music=duck_music,
                                )
                                f_vid.result()
                                mixed = f_aud.result()
                        if mixed:
                            temp_files.append(mixed)
                            _mux_video_and_audio(ffmpeg, vid_src, mixed, output, timeout=timeout)
                        else:
                            shutil.copyfile(vid_src, output)
                    else:
                        concat_stream_copy(ffmpeg, real_clips, output, batch_size=max(2, batch_size), timeout=timeout)
                    stream_copied = True
                    result = {
                        "output": str(output),
                        "clips": len(real_clips),
                        "audio_tracks": len(valid_audio),
                        "bytes": output.stat().st_size,
                        "total_seconds": round(total_seconds, 2),
                        "resolution": f"{width}x{height}",
                        "fps": fps,
                        "subtitles_burned": False,
                        "stream_copied": True,
                        "video_stream_copied": True,
                        "encoder": "copy",
                        "hardware_accelerated": False,
                        "duck_music": bool(duck_music and has_extra_audio),
                        "stream_copy_reasons": [],
                    }
                    if sub_sidecar:
                        result["subtitles_sidecar"] = Path(sub_sidecar).name
                    if credits_text:
                        result["credits"] = credits_text
                        result["credits_rendered"] = credits_rendered
                    return result
                except ValueError as exc:
                    stream_copy_reasons = [f"concat_runtime_fallback:{exc}"]
            else:
                stream_copy_reasons = list(compat["reasons"][:12])
        elif not allow_stream_copy:
            stream_copy_reasons = ["disabled_by_caller"]

        # Hierarchical chunked re-encoding for long productions (> batch_size clips)
        # Prevents exhausting OS file-descriptor limits (e.g. macOS default ulimit -n 256).
        bs = max(2, int(batch_size or MAX_FILTER_INPUTS))
        if len(real_clips) > bs and not use_xfade and not burn_subs:
            chunk_files: list[str] = []
            for start in range(0, len(real_clips), bs):
                chunk = real_clips[start : start + bs]
                chunk_out = output.parent / f".{output.stem}-chunk-{start}.mp4"
                temp_files.append(chunk_out)
                assemble(
                    chunk, chunk_out, width=width, height=height, fps=fps, fit=fit,
                    allow_stream_copy=False, batch_size=bs,
                    hardware=hardware, quality_mode=quality_mode, timeout=timeout,
                )
                chunk_files.append(str(chunk_out))
            merged_video = output.parent / f".{output.stem}-merged.mp4" if has_extra_audio else output
            if has_extra_audio:
                temp_files.append(merged_video)
            concat_stream_copy(ffmpeg, chunk_files, merged_video, batch_size=MAX_CONCAT_BATCH, timeout=timeout)
            if has_extra_audio:
                fade_out_start = max(0.0, total_seconds - fade_out) if fade_out > 0 else None
                mix_path = output.parent / f".{output.stem}-mix.m4a"
                mixed = _mix_audio(audio_tracks or [], mix_path, master_volume=master_volume,
                                   fade_in=fade_in, fade_out=fade_out, fade_out_start=fade_out_start,
                                   total_seconds=total_seconds, duck_music=duck_music)
                if mixed:
                    temp_files.append(mixed)
                    _mux_video_and_audio(ffmpeg, merged_video, mixed, output, timeout=timeout)
                else:
                    shutil.copyfile(merged_video, output)
            result = {
                "output": str(output),
                "clips": len(real_clips),
                "audio_tracks": len(valid_audio),
                "bytes": output.stat().st_size,
                "total_seconds": round(total_seconds, 2),
                "resolution": f"{width}x{height}",
                "fps": fps,
                "subtitles_burned": False,
                "stream_copied": False,
                "video_stream_copied": False,
                "hierarchical_chunks": len(chunk_files),
                "stream_copy_reasons": stream_copy_reasons,
            }
            if sub_sidecar:
                result["subtitles_sidecar"] = Path(sub_sidecar).name
            if credits_text:
                result["credits"] = credits_text
                result["credits_rendered"] = credits_rendered
            return result

        # Build filter_complex normalizing every input clip so heterogeneous sizes/fps never fail.
        inputs: list[str] = []
        filters: list[str] = []
        for idx, clip in enumerate(real_clips):
            inputs += ["-i", clip]
            filters.append(_norm_filter(idx, width, height, fps, fit=fit))

        if len(real_clips) == 1:
            current = "[n0]"
        elif use_xfade and eff_trans > 0:
            offset = max(0.1, durations[0] - eff_trans)
            current = "[n0]"
            for idx in range(1, len(real_clips)):
                nxt = f"[x{idx}]"
                filters.append(f"{current}[n{idx}]xfade=transition=fade:duration={eff_trans:.3f}:offset={offset:.3f}{nxt}")
                current = nxt
                offset = max(0.1, offset + durations[idx] - eff_trans)
        else:
            joined = "".join(f"[n{idx}]" for idx in range(len(real_clips)))
            filters.append(f"{joined}concat=n={len(real_clips)}:v=1:a=0[vcat]")
            current = "[vcat]"

        if burn_subs and sub_path is not None:
            escaped = escape_filter_path(sub_path)
            filters.append(f"{current}subtitles='{escaped}'[vout]")
        else:
            filters.append(f"{current}format=yuv420p[vout]")

        mixed = None
        audio_index = -1
        if audio_tracks:
            fade_out_start = max(0.0, total_seconds - fade_out) if fade_out > 0 else None
            mix_path = output.parent / f".{output.stem}-mix.m4a"
            mixed = _mix_audio(audio_tracks, mix_path,
                               master_volume=master_volume, fade_in=fade_in, fade_out=fade_out,
                               fade_out_start=fade_out_start, total_seconds=total_seconds,
                               duck_music=duck_music)
            if mixed:
                temp_files.append(mixed)
                inputs += ["-i", str(mixed)]
                audio_index = len(real_clips)

        def _build_reencode(v_args: list[str], fc_str: str) -> list[str]:
            cmd = [ffmpeg, "-nostdin", "-y", "-v", "error", *inputs,
                   "-filter_complex", fc_str, "-map", "[vout]"]
            if mixed is not None:
                cmd += ["-map", f"{audio_index}:a"]
            cmd += [*v_args, "-movflags", "+faststart"]
            if mixed is not None:
                cmd += ["-c:a", "copy", "-shortest"]
            cmd.append(str(output))
            return cmd

        fc_now = ";".join(filters)
        completed, enc_name, is_hw = run_with_encoder_fallback(
            ffmpeg, lambda va: _build_reencode(va, fc_now),
            quality_mode=quality_mode, fast_preset=True, crf=18, hardware=hardware, timeout=timeout,
        )
        # If libass burned subtitles failed (e.g. font/path edge case), retry without burn + keep sidecar.
        if completed.returncode != 0 and burn_subs and sub_path is not None:
            sidecar_target = output.with_suffix(".srt")
            shutil.copyfile(sub_path, sidecar_target)
            sub_sidecar = str(sidecar_target)
            burn_subs = False
            filters[-1] = f"{current}format=yuv420p[vout]"
            fc_now = ";".join(filters)
            completed, enc_name, is_hw = run_with_encoder_fallback(
                ffmpeg, lambda va: _build_reencode(va, fc_now),
                quality_mode=quality_mode, fast_preset=True, crf=18, hardware=hardware, timeout=timeout,
            )
        if completed.returncode != 0:
            raise ValueError(f"Montage failed: {completed.stderr.strip()[:400]}")

        result = {
            "output": str(output),
            "clips": len(real_clips),
            "audio_tracks": len(valid_audio),
            "bytes": output.stat().st_size,
            "total_seconds": round(total_seconds, 2),
            "resolution": f"{width}x{height}",
            "fps": fps,
            "subtitles_burned": burn_subs,
            "stream_copied": stream_copied,
            "video_stream_copied": stream_copied,
            "encoder": enc_name,
            "hardware_accelerated": is_hw,
            "duck_music": bool(duck_music and has_extra_audio),
            "stream_copy_reasons": stream_copy_reasons,
        }
        if sub_sidecar:
            result["subtitles_sidecar"] = Path(sub_sidecar).name
        if credits_text:
            result["credits"] = credits_text
            result["credits_rendered"] = credits_rendered
        return result
    finally:
        for tmp in temp_files:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
