"""Export preset tests — command builder always, real FFmpeg export when available."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from mmv.vyrola.export import ASPECTS, ENCODE_ARGS, export_clip, export_command
from vyrola_fixtures import write_test_video


def ffmpeg_available() -> str | None:
    return shutil.which("ffmpeg")


def test_command_builder_covers_all_presets(tmp_path):
    source = tmp_path / "in.mp4"
    source.write_bytes(b"x")
    for aspect, sizes in ASPECTS.items():
        for quality, (width, height) in sizes.items():
            command = export_command(source, tmp_path / f"out-{aspect}-{quality}.mp4", aspect, quality)
            assert command[0] == "ffmpeg"
            assert f"scale={width}:{height}" in " ".join(command)
            assert "libx264" in command and "6" in command      # studio CRF-6 quality
            assert command[-1].endswith(".mp4")


def test_command_validation():
    with pytest.raises(ValueError):
        export_command("a.mp4", "b.mp4", "21:9")
    with pytest.raises(ValueError):
        export_command("a.mp4", "b.mp4", "16:9", "8k")
    with pytest.raises(ValueError):
        export_clip(Path("missing.mp4"), Path("out.mp4"), "16:9")


def test_dry_run_reports_without_touching_ffmpeg(tmp_path):
    source = tmp_path / "in.mp4"
    source.write_bytes(b"x")
    result = export_clip(source, tmp_path / "out.mp4", "9:16", dry_run=True)
    assert result["ran"] is False and result["dry_run"] is True
    assert not (tmp_path / "out.mp4").exists()


@pytest.mark.skipif(not ffmpeg_available(), reason="FFmpeg not installed")
def test_real_export_all_four_aspects(tmp_path):
    ffmpeg = ffmpeg_available()
    source = write_test_video(tmp_path / "clip.mp4", seconds=2.0, size="320x240", ffmpeg=ffmpeg)
    for aspect in ("9:16", "16:9", "1:1", "4:5"):
        target = tmp_path / f"out-{aspect.replace(':', 'x')}.mp4"
        result = export_clip(source, target, aspect, "full_hd", ffmpeg=ffmpeg, timeout=300)
        assert result["ran"] is True
        assert target.is_file() and target.stat().st_size > 1000
        # Verify the real output dimensions with ffprobe if present, else ffmpeg decode.
        probe = subprocess.run([ffmpeg, "-i", str(target)], capture_output=True, text=True)
        assert "Video:" in probe.stderr
        width, height = ASPECTS[aspect]["full_hd"]
        assert f"{width}x{height}" in probe.stderr.replace(" ", "")


@pytest.mark.skipif(not ffmpeg_available(), reason="FFmpeg not installed")
def test_real_export_4k_class_dimensions(tmp_path):
    ffmpeg = ffmpeg_available()
    source = write_test_video(tmp_path / "clip.mp4", seconds=1.0, size="320x240", ffmpeg=ffmpeg)
    target = tmp_path / "out-4k.mp4"
    result = export_clip(source, target, "1:1", "4k", ffmpeg=ffmpeg, timeout=600)
    assert result["ran"] is True
    probe = subprocess.run([ffmpeg, "-i", str(target)], capture_output=True, text=True)
    assert "2160x2160" in probe.stderr.replace(" ", "")
    assert "-crf" in result["command"] and "6" in ENCODE_ARGS
