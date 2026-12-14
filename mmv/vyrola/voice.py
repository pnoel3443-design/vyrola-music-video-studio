"""Magic Voice — local text-to-speech, honest detection (Phase 5).

Order of preference (all free, local, commercial-safe when noted):

1. **macOS ``say``** — built into macOS, no install, voices listed with
   ``say -v '?'``. Apple voices are licensed for use on macOS (fine inside a
   Mac app; no redistribution of the voices themselves).
2. **Piper** (MIT licence) when installed — high-quality neural TTS,
   commercial use allowed. Never downloaded automatically.
3. Otherwise: honest "not available" — narration is optional everywhere.

Voice cloning is deliberately NOT offered here (consent/rights of persons).
"""
from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path


def _macos_say() -> str | None:
    return shutil.which("say") if shutil.which("sw_vers") else None


def _piper() -> str | None:
    return shutil.which("piper")


def detect() -> dict:
    say = _macos_say()
    piper = _piper()
    if say:
        voices = []
        try:
            listing = subprocess.run([say, "-v", "?"], capture_output=True, text=True, timeout=20)
            for line in listing.stdout.splitlines()[:200]:
                parts = line.split()
                if len(parts) >= 2 and parts[0].isalpha():
                    voices.append({"id": parts[0], "lang": parts[1]})
        except (OSError, subprocess.SubprocessError):
            pass
        return {"available": True, "engine": "macos_say", "status": "installed_untested",
                "voices": voices[:40],
                "detail_en": "macOS built-in voices (no install needed).",
                "detail_fr": "Voix intégrées à macOS (aucune installation).",
                "license_en": "Apple voices: licensed for use on macOS (not redistributed).",
                "license_fr": "Voix Apple : licenciées pour l'usage sur macOS (non redistribuées)."}
    if piper:
        return {"available": True, "engine": "piper", "status": "installed_untested",
                "voices": [],
                "detail_en": "Piper TTS (MIT) — local neural voices.",
                "detail_fr": "Piper TTS (MIT) — voix neuronales locales.",
                "license_en": "Piper: MIT — commercial use allowed.",
                "license_fr": "Piper : MIT — utilisation commerciale autorisée."}
    return {"available": False, "engine": "", "status": "not_installed", "voices": [],
            "detail_en": "No local voice engine (macOS say or Piper). Narration stays optional.",
            "detail_fr": "Aucun moteur vocal local (macOS say ou Piper). La narration reste facultative.",
            "license_en": "", "license_fr": ""}


def synthesize(text: str, output: str | Path, *, lang: str = "fr", voice: str = "") -> dict:
    """Render narration to WAV with the first available local engine."""
    output = Path(output)
    started = time.time()
    say = _macos_say()
    if say:
        if not voice:
            voice = {"fr": "Thomas", "en": "Samantha"}.get((lang or "fr")[:2], "Thomas")
        completed = subprocess.run([say, "-v", voice, "-o", str(output),
                                    "--data-format=LEI16@22050", text],
                                   capture_output=True, text=True, timeout=300)
        if completed.returncode != 0:
            completed = subprocess.run([say, "-v", voice, "-o", str(output), text],
                                       capture_output=True, text=True, timeout=300)
        if completed.returncode != 0:
            raise ValueError(f"Voice synthesis failed: {completed.stderr.strip()[:200]}")
        return {"output": str(output), "engine": "macos_say", "voice": voice,
                "seconds": round(time.time() - started, 2), "bytes": output.stat().st_size,
                "message_en": "Narration rendered with macOS voice.",
                "message_fr": "Narration générée avec la voix macOS."}
    piper = _piper()
    if piper:
        completed = subprocess.run([piper, "--output_file", str(output)], input=text,
                                   capture_output=True, text=True, timeout=300)
        if completed.returncode != 0:
            raise ValueError(f"Piper failed: {completed.stderr.strip()[:200]}")
        return {"output": str(output), "engine": "piper", "voice": voice or "default",
                "seconds": round(time.time() - started, 2), "bytes": output.stat().st_size,
                "message_en": "Narration rendered with Piper.",
                "message_fr": "Narration générée avec Piper."}
    raise ValueError("No local voice engine available (macOS say or Piper required)")
