"""Magic Montage — real FFmpeg assembly of scenes + multi-track audio.

Assembles rendered scene clips into one MP4 with normalized resolution/fps,
music / voice / dialogues / sound effects / ambience tracks (including per-track
start_seconds offsets via ``adelay``), per-track volumes and master fades,
optional crossfade transitions, subtitles (SRT burned when libass is available,
or preserved as SRT sidecar), and an optional Pillow-rendered credits end card.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import textwrap
from pathlib import Path

from .export import _probe_resolution

TRACK_KINDS = ("music", "voice", "dialogue", "sfx", "ambience")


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
    try:
        out = subprocess.run([ffmpeg, "-hide_banner", "-filters"],
                             capture_output=True, text=True, timeout=15)
        return " subtitles " in (out.stdout or "")
    except (OSError, subprocess.SubprocessError):
        return False


def _probe_duration(ffmpeg: str, path: str | Path, timeout: int = 120) -> float:
    probe = subprocess.run([ffmpeg, "-i", str(path)], capture_output=True, text=True,
                           timeout=timeout)
    match = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", probe.stderr or "")
    if not match:
        return 5.0
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def _render_credits_clip(ffmpeg: str, text: str, output_mp4: Path, width: int, height: int,
                         seconds: float = 2.5, fps: int = 24) -> Path | None:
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
        cmd = [ffmpeg, "-nostdin", "-y", "-v", "error", "-loop", "1",
               "-i", str(card_png), "-t", f"{seconds:.2f}",
               "-vf", f"fps={fps},setsar=1,format=yuv420p",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
               "-pix_fmt", "yuv420p", str(output_mp4)]
        completed = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        return output_mp4 if completed.returncode == 0 and output_mp4.is_file() else None
    finally:
        card_png.unlink(missing_ok=True)


def _mix_audio(tracks: list[dict], target: Path, *, master_volume: float = 1.0,
               fade_in: float = 0.0, fade_out: float = 0.0,
               fade_out_start: float | None = None, total_seconds: float | None = None,
               timeout: int = 600) -> Path | None:
    """Mix audio tracks with per-track volume, start_seconds delay (adelay) and fades."""
    provided = [track for track in tracks if track.get("path")]
    missing = [track["path"] for track in provided if not Path(track["path"]).is_file()]
    if missing:
        raise ValueError(f"Audio track file not found: {missing[0]}")
    valid = [track for track in provided if Path(track["path"]).is_file()]
    if not valid:
        return None
    ffmpeg = _ffmpeg()
    command = [ffmpeg, "-nostdin", "-y", "-v", "error"]
    for track in valid:
        command += ["-i", str(track["path"])]
    filters, labels = [], []
    for index, track in enumerate(valid):
        volume = max(0.0, min(2.0, float(track.get("volume", 1.0))))
        delay_ms = max(0, int(round(float(track.get("start_seconds", 0.0) or 0.0) * 1000)))
        chain_parts = [f"volume={volume:.3f}"]
        if delay_ms > 0:
            chain_parts.append(f"adelay={delay_ms}|{delay_ms}")
        filters.append(f"[{index}:a]{','.join(chain_parts)}[a{index}]")
        labels.append(f"[a{index}]")
    filters.append(f"{''.join(labels)}amix=inputs={len(valid)}:duration=longest:normalize=0[mix]")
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
    completed = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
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


def assemble(clips: list[str], output: str | Path, *, audio_tracks: list[dict] | None = None,
             subtitles: str | Path | None = None, credits_text: str = "",
             transition_seconds: float = 0.0, master_volume: float = 1.0,
             fade_in: float = 0.0, fade_out: float = 1.0,
             width: int = 0, height: int = 0, fps: int = 24, fit: str = "pad",
             timeout: int = 1800) -> dict:
    """Assemble clips (+ audio mix, transitions, subtitles, credits card) into one MP4."""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    real_clips = [str(clip) for clip in clips if clip and Path(clip).is_file()]
    if not real_clips:
        raise ValueError("No rendered scene clips to assemble yet")
    ffmpeg = _ffmpeg()

    # Resolve target canvas size (explicit or from first clip, falling back to 1280x720)
    if width <= 0 or height <= 0:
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
            rendered = _render_credits_clip(ffmpeg, credits_text.strip(), credits_mp4, width, height, fps=fps)
            if rendered is not None:
                temp_files.append(rendered)
                real_clips.append(str(rendered))
                credits_rendered = True

        durations = [_probe_duration(ffmpeg, clip) for clip in real_clips]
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
                               fade_out_start=fade_out_start, total_seconds=total_seconds)
            if mixed:
                temp_files.append(mixed)
                inputs += ["-i", str(mixed)]
                audio_index = len(real_clips)

        command = [ffmpeg, "-nostdin", "-y", "-v", "error", *inputs,
                   "-filter_complex", ";".join(filters), "-map", "[vout]"]
        if mixed is not None:
            command += ["-map", f"{audio_index}:a"]
        command += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
        if mixed is not None:
            command += ["-c:a", "aac", "-b:a", "320k", "-shortest"]
        command.append(str(output))

        completed = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        # If libass burned subtitles failed (e.g. font/path edge case), retry without burn + keep sidecar.
        if completed.returncode != 0 and burn_subs and sub_path is not None:
            sidecar_target = output.with_suffix(".srt")
            shutil.copyfile(sub_path, sidecar_target)
            sub_sidecar = str(sidecar_target)
            burn_subs = False
            filters[-1] = f"{current}format=yuv420p[vout]"
            fc_idx = command.index("-filter_complex") + 1
            command[fc_idx] = ";".join(filters)
            completed = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        if completed.returncode != 0:
            raise ValueError(f"Montage failed: {completed.stderr.strip()[:400]}")

        result = {
            "output": str(output),
            "clips": len(real_clips),
            "audio_tracks": len([t for t in (audio_tracks or []) if t.get("path")]),
            "bytes": output.stat().st_size,
            "total_seconds": round(total_seconds, 2),
            "resolution": f"{width}x{height}",
            "fps": fps,
            "subtitles_burned": burn_subs,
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
