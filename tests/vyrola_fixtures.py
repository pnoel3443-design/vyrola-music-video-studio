"""Shared helpers for the Vyrola test suite — real audio fixtures, no network."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np


def write_test_song(path: Path, seconds: float = 6.0, bpm: float = 120.0, sr: int = 22050) -> Path:
    """Synthesize a real WAV: chord pad + a kick pattern on every beat."""
    total = int(seconds * sr)
    t = np.arange(total) / sr
    # A minor chord pad (A2, C3, E3) with slow amplitude swell.
    pad = sum(0.18 * np.sin(2 * np.pi * f * t) for f in (110.0, 130.81, 164.81))
    pad *= 0.6 + 0.4 * np.sin(2 * np.pi * 0.25 * t)
    # Kick on every beat: decaying low sine burst.
    beat_period = 60.0 / bpm
    kick = np.zeros_like(t)
    for beat_t in np.arange(0, seconds, beat_period):
        start = int(beat_t * sr)
        length = min(int(0.12 * sr), total - start)
        if length <= 0:
            continue
        burst_t = np.arange(length) / sr
        kick[start:start + length] += 0.8 * np.sin(2 * np.pi * 55 * burst_t) * np.exp(-burst_t * 28)
    audio = np.clip(pad + kick, -1.0, 1.0)
    pcm = (audio * 32767).astype(np.int16)

    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(sr)
        stream.writeframes(pcm.tobytes())
    return path


def write_test_video(path: Path, seconds: float = 2.0, size: str = "320x240", ffmpeg: str = "ffmpeg") -> Path:
    """Create a tiny real MP4 (color bars + tone) with ffmpeg."""
    import subprocess

    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [ffmpeg, "-nostdin", "-y", "-v", "error",
         "-f", "lavfi", "-i", f"testsrc=size={size}:rate=24:duration={seconds}",
         "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
         "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", str(path)],
        check=True, capture_output=True, timeout=120,
    )
    return path
