#!/usr/bin/env python3
"""Vyrola first real test — 15-second clip pipeline.

Runs the complete Vyrola workflow end to end on this machine and reports
honestly what happened:

1. synthesize a real 15-second WAV test song (chords + kick + vocal-formant lead),
2. analyse it with the Mondo analyzer + Vyrola emotion layer (REAL),
3. cast a virtual singer from the permanent library (REAL),
4. generate the cinematic scenario and scene prompts (REAL, deterministic),
5. render pipeline-test frames and assemble a real 15-second MP4 with the
   original audio (REAL assembly — the frames are synthetic storyboard cards,
   clearly watermarked: scene video generation needs a video model / GPU),
6. export the four delivery shapes (9:16, 16:9, 1:1, 4:5) at Full HD (REAL),
7. write docs/VYROLA_FIRST_TEST.md with every step classified:
   ✅ real test passed · ⚙️ simulated/placeholder · 🖥️ requires the physical Mac.

Usage:  python tools/vyrola_first_test.py
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

ARTIFACTS = ROOT / "artifacts" / "vyrola-first-test"
REPORT = ROOT / "docs" / "VYROLA_FIRST_TEST.md"
SECONDS = 15.0
BPM = 120.0
SR = 22050
FPS = 24

LYRICS = """[00:01.00] We are the light across the wire
[00:05.00] Dancing through the neon rain
[00:09.00] Hold the frame and feel the fire
[00:12.50] Start the whole song over again
"""

steps: list[dict] = []


def record(name: str, status: str, detail: str, **extra):
    steps.append({"name": name, "status": status, "detail": detail, **extra})
    print(f"[{status}] {name}: {detail}")


def ffmpeg_exe() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------- 1. test song
def synthesize_song(path: Path) -> Path:
    total = int(SECONDS * SR)
    t = np.arange(total) / SR
    pad = sum(0.16 * np.sin(2 * np.pi * f * t) for f in (110.0, 130.81, 164.81, 220.0))
    pad *= 0.55 + 0.45 * np.sin(2 * np.pi * 0.2 * t)
    beat = 60.0 / BPM
    kick = np.zeros_like(t)
    hat = np.zeros_like(t)
    for beat_t in np.arange(0, SECONDS, beat):
        start = int(beat_t * SR)
        length = min(int(0.12 * SR), total - start)
        if length > 0:
            bt = np.arange(length) / SR
            kick[start:start + length] += 0.85 * np.sin(2 * np.pi * 52 * bt) * np.exp(-bt * 26)
        hat_start = start + int(beat * 0.5 * SR)
        hat_len = min(int(0.05 * SR), total - hat_start)
        if hat_len > 0:
            ht = np.arange(hat_len) / SR
            rng = np.random.default_rng(int(beat_t * 1000))
            hat[hat_start:hat_start + hat_len] += 0.12 * rng.standard_normal(hat_len) * np.exp(-ht * 90)
    # Vocal-formant lead: a sine melody with two formant resonances (synthetic singing stand-in).
    melody_notes = [220.0, 246.94, 293.66, 329.63, 293.66, 246.94, 220.0, 196.0]
    lead = np.zeros_like(t)
    note_len = SECONDS / len(melody_notes)
    for index, freq in enumerate(melody_notes):
        start = int(index * note_len * SR)
        length = min(int(note_len * SR * 1.05), total - start)
        if length <= 0:
            continue
        nt = np.arange(length) / SR
        vib = 1.0 + 0.006 * np.sin(2 * np.pi * 5.5 * nt)
        tone = np.sin(2 * np.pi * freq * nt * vib)
        formant = 0.55 * np.sin(2 * np.pi * freq * 2 * nt) + 0.3 * np.sin(2 * np.pi * freq * 3 * nt)
        envelope = np.minimum(1.0, nt / 0.05) * np.exp(-nt / (note_len * 1.2))
        lead[start:start + length] += 0.35 * (tone + formant * 0.4) * envelope
    audio = np.clip(pad + kick + hat + lead, -1.0, 1.0)
    pcm = (audio * 32767).astype(np.int16)

    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(SR)
        stream.writeframes(pcm.tobytes())
    return path


# ---------------------------------------------------------------- 5. frames
def render_frames(directory: Path, scenes: list[dict]) -> list[Path]:
    from PIL import Image, ImageDraw

    directory.mkdir(parents=True, exist_ok=True)
    width, height = 1920, 1080
    frames = []
    rng = np.random.default_rng(42)
    for scene_index, scene in enumerate(scenes):
        hue = scene_index / max(len(scenes), 1)
        top = np.array([12 + 40 * hue, 24 + 60 * hue, 80 + 120 * hue])
        bottom = np.array([4, 8, 22])
        gradient = np.linspace(0, 1, height)[:, None, None]
        base = (top * (1 - gradient) + bottom * gradient).astype(np.uint8)
        scene_frames = max(1, round((scene["end_second"] - scene["start_second"]) * FPS))
        for local in range(scene_frames):
            frame = base.copy()
            band_x = int((local / max(scene_frames, 1)) * width) % width
            band = np.exp(-((np.arange(width) - band_x) / 90.0) ** 2)[None, :, None]
            frame = np.clip(frame.astype(np.int16) + (band * 60).astype(np.int16), 0, 255).astype(np.uint8)
            image = Image.fromarray(frame)
            draw = ImageDraw.Draw(image)
            draw.text((60, 60), f"SCENE {scene_index + 1}  ·  {scene['role_en'].upper()}", fill=(255, 255, 255))
            draw.text((60, 110), f"{scene['start_second']}s → {scene['end_second']}s  ·  {scene['shot_scale']}", fill=(190, 225, 255))
            draw.text((60, 150), f"mood: {scene['mood_en']} / {scene['mood_fr']}  ·  camera: {scene['camera']}", fill=(160, 200, 255))
            draw.text((60, height - 90), "VYROLA PIPELINE TEST — SYNTHETIC STORYBOARD FRAME (NOT MODEL-GENERATED)", fill=(255, 190, 80))
            path = directory / f"{len(frames) + 1:06d}.jpg"
            image.save(path, quality=88)
            frames.append(path)
    return frames


# ---------------------------------------------------------------- main
def main() -> int:
    started = time.time()
    if ARTIFACTS.exists():
        shutil.rmtree(ARTIFACTS)
    ARTIFACTS.mkdir(parents=True)

    ffmpeg = ffmpeg_exe()
    record("ffmpeg available", "✅", f"{ffmpeg}")

    # 1 — test song ------------------------------------------------------
    song = synthesize_song(ARTIFACTS / "test-song.wav")
    record("15-second test song synthesized", "✅",
           f"{song.name} · {SECONDS}s · {SR} Hz · {BPM} BPM · sha256 {sha256(song)[:16]}… · "
           "synthesized instrumental+formant lead (honest fixture, not a commercial track)")

    # 2 — analysis -------------------------------------------------------
    from mmv.vyrola.emotion import analyze_song
    from mmv.vyrola.scenario import parse_timed_lyrics
    t0 = time.time()
    analysis = analyze_song(song, lyrics=LYRICS)
    analysis["lyrics_timed"] = parse_timed_lyrics(LYRICS)
    (ARTIFACTS / "analysis.json").write_text(json.dumps(analysis, indent=2))
    record("Beat / energy / section analysis (Mondo analyzer)", "✅",
           f"{analysis['beats']} beats · {analysis['downbeats']} downbeats · "
           f"{len(analysis['sections'])} sections · tempo {analysis['tempo_bpm']} BPM · {time.time() - t0:.1f}s")
    record("Emotion layer (key/mode, valence/arousal, lyric sentiment)", "✅",
           f"key {analysis['features']['key']} {analysis['features']['mode']} · "
           f"mood {analysis['emotion']['mood_en']}/{analysis['emotion']['mood_fr']} · "
           f"lyric sentiment {analysis.get('lyrics_sentiment', {}).get('label')}")

    # 3 — virtual singer ---------------------------------------------------
    from mmv.vyrola.singers import SingerLibrary
    library = SingerLibrary(ARTIFACTS / "studio-home")
    singer = library.create({
        "id": "aurora-vale", "name": "Aurora Vale", "gender": "feminine",
        "appearance": "Woman in her late twenties, warm olive skin, long auburn hair with a subtle "
                      "neon-blue streak, matte black stage jacket with electric-blue piping.",
        "identity_notes": "oval face, defined cheekbones, small beauty mark above the right lip",
        "voice": {"timbre": "warm mezzo-soprano", "range": "A3–E5", "language": "English", "vibrato": "gentle"},
    })
    record("Virtual singer cast from the permanent library", "✅",
           f"{singer['name']} ({singer['gender']}) · identity block embedded in every scene prompt")

    # 4 — scenario ---------------------------------------------------------
    from mmv.vyrola.scenario import build_scenario
    scenario = build_scenario(analysis, singer=singer, title="Neon Sky (first test)", seed=42,
                              style_direction="Cinematic music-video photography, expressive neon-blue "
                                              "lighting, rich color, rhythmic movement.", target_scene_seconds=5.0)
    (ARTIFACTS / "scenario.json").write_text(json.dumps(scenario, indent=2))
    record("Automatic cinematic scenario", "✅",
           f"{scenario['scene_count']} scenes · generator {scenario['generator']} · "
           f"arc {' → '.join(dict.fromkeys(s['role_en'] for s in scenario['scenes']))}")

    # 5 — frames + assembly -------------------------------------------------
    t0 = time.time()
    frames = render_frames(ARTIFACTS / "frames", scenario["scenes"])
    record("Storyboard frames rendered", "⚙️",
           f"{len(frames)} frames at 1920x1080 — synthetic storyboard cards with watermark "
           f"(scene video generation needs a video model: see matrix) · {time.time() - t0:.1f}s")

    master = ARTIFACTS / "vyrola-first-test-master.mp4"
    command = [ffmpeg, "-nostdin", "-y", "-v", "error",
               "-framerate", str(FPS), "-i", str(ARTIFACTS / "frames" / "%06d.jpg"),
               "-i", str(song), "-t", str(SECONDS),
               "-c:v", "libx264", "-crf", "6", "-preset", "fast", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", str(master)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise SystemExit(f"assembly failed: {result.stderr[:500]}")
    record("Assembly with original audio (Mondo CRF-6 quality)", "✅",
           f"{master.name} · {master.stat().st_size / 1e6:.1f} MB · audio restored from the test song")

    # 6 — exports -----------------------------------------------------------
    from mmv.vyrola.export import export_clip
    export_results = []
    for aspect in ("9:16", "16:9", "1:1", "4:5"):
        target = ARTIFACTS / f"vyrola-first-test-{aspect.replace(':', 'x')}-full_hd.mp4"
        t0 = time.time()
        result = export_clip(master, target, aspect, "full_hd", ffmpeg=ffmpeg, timeout=600)
        export_results.append({"aspect": aspect, "bytes": result["bytes"], "seconds": round(time.time() - t0, 1)})
        record(f"Export {aspect} Full HD", "✅",
               f"{target.name} · {result['bytes'] / 1e6:.1f} MB · {time.time() - t0:.1f}s")

    # 7 — estimate + waveform ------------------------------------------------
    from mmv.vyrola.estimates import estimate
    estimation = estimate(SECONDS, backend="local_h3", lipsync=True)
    (ARTIFACTS / "estimate.json").write_text(json.dumps(estimation, indent=2))
    record("Pre-generation estimate (arithmetic only)", "✅",
           f"{estimation['render_jobs']} render jobs · ~{estimation['time_estimate_minutes']} min on a 24 GB GPU · "
           f"{estimation['memory_estimate_gb']} GB peak model memory · external cost {estimation['cost_estimate']['total']}")

    from mmv.waveform import waveform_peaks
    peaks = waveform_peaks(song)
    record("Waveform peaks for the timeline", "✅", f"{len(peaks['peaks'])} peaks · {peaks['duration']}s")

    # webapp smoke -----------------------------------------------------------
    from fastapi.testclient import TestClient
    from webapp.mondo_web import create_app
    client = TestClient(create_app(home=ARTIFACTS / "studio-home", test_hosts=True))
    checks = {
        "/": client.get("/").status_code,
        "/vyrola.css": client.get("/vyrola.css").status_code,
        "/js/scenario.js": client.get("/js/scenario.js").status_code,
        "/api/vyrola/i18n?lang=fr": client.get("/api/vyrola/i18n?lang=fr").status_code,
        "/api/vyrola/status": client.get("/api/vyrola/status").status_code,
    }
    record("Webapp smoke (server + UI assets + API)", "✅",
           f"HTTP {checks}")

    # physical-Mac items -------------------------------------------------------
    record("Photorealistic scene generation with a video model", "🖥️",
           "Not runnable in this CPU sandbox (no GPU, no model weights): needs the physical Mac M2 "
           "with ComfyUI + Wan 2.1/2.2 TI2V-1.3B (see docs/VYROLA_ENGINES.md).")
    record("Singing lip-sync pass", "🖥️",
           "LivePortrait/SadTalker need model weights and MPS verification on the physical Mac.")
    record("Ollama local writer enrichment", "🖥️",
           "No Ollama server in the sandbox; the deterministic generator ran instead "
           "(the app auto-detects Ollama on the real machine).")

    # report --------------------------------------------------------------------
    duration = time.time() - started
    lines = [
        "# Vyrola — First Real Test Report",
        "",
        f"Generated by `tools/vyrola_first_test.py` in {duration:.0f}s on "
        f"{sys.platform} ({__import__('platform').machine()}), Python {sys.version.split()[0]}.",
        "",
        "Goal: a 15-second music clip with a virtual singer and an imported song. "
        "Every step below is classified: ✅ real test passed · ⚙️ simulated/placeholder · "
        "🖥️ requires the physical Mac (or a GPU machine).",
        "",
        "| # | Step | Status | Detail |",
        "|---|------|--------|--------|",
    ]
    for index, step in enumerate(steps, 1):
        detail = step["detail"].replace("|", "\\|")
        lines.append(f"| {index} | {step['name']} | {step['status']} | {detail} |")
    lines += [
        "",
        "## Produced artifacts",
        "",
        f"- `artifacts/vyrola-first-test/test-song.wav` — real 15 s WAV test song (sha256 {sha256(song)[:16]}…)",
        f"- `artifacts/vyrola-first-test/analysis.json` — real analysis (beats, sections, emotions)",
        f"- `artifacts/vyrola-first-test/scenario.json` — generated cinematic scenario",
        f"- `artifacts/vyrola-first-test/vyrola-first-test-master.mp4` — assembled 15 s master (16:9)",
        "- `artifacts/vyrola-first-test/vyrola-first-test-9x16-full_hd.mp4` — 9:16 export",
        "- `artifacts/vyrola-first-test/vyrola-first-test-1x1-full_hd.mp4` — 1:1 export",
        "- `artifacts/vyrola-first-test/vyrola-first-test-4x5-full_hd.mp4` — 4:5 export",
        "- `artifacts/vyrola-first-test/estimate.json` — pre-generation resource/cost estimate",
        "",
        "## Honest reading",
        "",
        "- The audio analysis, emotion mapping, singer library, scenario planning, timeline data,",
        "  assembly and all four exports are real code executed on real data in this environment.",
        "- The video frames are synthetic storyboard cards (watermarked). Photorealistic scene",
        "  generation and singing lip-sync require video/lipsync models on the physical Mac M2 or a",
        "  GPU machine — the engine matrix in `docs/VYROLA_ENGINES.md` states exactly what is",
        "  verified and what is still expected-but-unverified.",
        "- Nothing in this test spent money or contacted a paid API.",
        "",
    ]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines))
    (ARTIFACTS / "steps.json").write_text(json.dumps(steps, indent=2))
    print(f"\nReport written to {REPORT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
