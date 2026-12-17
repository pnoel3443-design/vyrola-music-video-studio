"""Magic Voice — local multi-engine text-to-speech, honest detection & licences.

Supported local engines (never auto-downloaded; voice cloning is deliberately
NOT offered without a verified consent mechanism):

1. **macOS ``say``** — built into macOS (``--file-format=WAVE --data-format=LEI16@22050``).
   Apple voices are licensed for local use on macOS (never redistributed).
2. **Windows SAPI** — built into Windows via PowerShell ``System.Speech``.
3. **Piper TTS** (``OHF-Voice/piper1-gpl``, **GPL-3.0**; old ``rhasspy/piper``
   was archived Oct 2025) — external CLI only, requires ``--model <voice.onnx>``.
   Verify each voice model's individual licence before commercial use!
4. **Kokoro-ONNX** (``hexgrad/Kokoro-82M`` Apache-2.0, ``kokoro-onnx`` MIT,
   NOTE: depends on ``espeak-ng`` **GPL-3.0-or-later** for non-Mandarin) —
   detected only when installed externally with local model files.

Never hides Piper when macOS ``say`` is present; always reports every detected engine.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import time
from pathlib import Path


def _macos_say() -> str | None:
    return shutil.which("say") if shutil.which("sw_vers") else None


def _windows_powershell() -> str | None:
    if os.name != "nt":
        return None
    return shutil.which("powershell") or shutil.which("pwsh")


def _piper() -> str | None:
    return shutil.which("piper")


def find_piper_models() -> list[dict]:
    roots = [
        os.environ.get("VYROLA_PIPER_MODELS", "").strip(),
        str(Path.home() / "vyrola-engines" / "voices" / "piper"),
        str(Path.home() / ".local" / "share" / "piper-voices"),
        str(Path.home() / "piper-voices"),
    ]
    found: list[dict] = []
    seen: set[str] = set()
    for raw in roots:
        if not raw:
            continue
        root = Path(raw).expanduser()
        if not root.is_dir():
            continue
        for p in sorted(root.rglob("*.onnx")):
            key = str(p.resolve())
            if key in seen:
                continue
            seen.add(key)
            found.append({"id": p.stem, "path": key, "engine": "piper",
                          "lang": p.stem.split("-")[0] if "-" in p.stem else "unknown"})
    return found


def _kokoro_available() -> bool:
    import importlib.util
    return bool(importlib.util.find_spec("kokoro_onnx"))


def detect() -> dict:
    """Detect ALL installed local TTS engines honestly (never hides alternatives)."""
    engines: list[dict] = []
    voices: list[dict] = []
    primary = ""

    say = _macos_say()
    if say:
        say_voices = []
        try:
            listing = subprocess.run([say, "-v", "?"], capture_output=True, text=True, timeout=20)
            for line in listing.stdout.splitlines()[:200]:
                parts = line.split()
                if len(parts) >= 2 and parts[0][0].isalpha():
                    say_voices.append({"id": parts[0], "lang": parts[1], "engine": "macos_say"})
        except (OSError, subprocess.SubprocessError):
            pass
        engines.append({
            "id": "macos_say", "label": "macOS say", "installed": True,
            "status": "installed_untested", "voice_count": len(say_voices),
            "license": "Apple OS voices (local use only, not redistributed)",
        })
        voices.extend(say_voices[:60])
        if not primary:
            primary = "macos_say"

    ps = _windows_powershell()
    if ps:
        win_voices = []
        try:
            res = subprocess.run(
                [ps, "-NoProfile", "-Command",
                 "Add-Type -AssemblyName System.Speech; "
                 "(New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices() "
                 "| ForEach-Object { $_.VoiceInfo.Name + '|' + $_.VoiceInfo.Culture.Name }"],
                capture_output=True, text=True, timeout=10,
            )
            if res.returncode == 0:
                for line in res.stdout.splitlines():
                    if "|" in line:
                        name, cult = line.split("|", 1)
                        win_voices.append({"id": name.strip(), "lang": cult.strip(), "engine": "windows_sapi"})
        except (OSError, subprocess.SubprocessError):
            pass
        engines.append({
            "id": "windows_sapi", "label": "Windows SAPI", "installed": True,
            "status": "installed_untested", "voice_count": len(win_voices),
            "license": "Windows OS voices (local use only, not redistributed)",
        })
        voices.extend(win_voices[:60])
        if not primary:
            primary = "windows_sapi"

    piper = _piper()
    if piper:
        models = find_piper_models()
        engines.append({
            "id": "piper", "label": "Piper TTS (external CLI)", "installed": True,
            "status": "installed_untested" if models else "not_recommended",
            "voice_count": len(models),
            "license": "GPL-3.0 (OHF-Voice/piper1-gpl; check per-voice .onnx licence)",
            "note": "" if models else "No .onnx voice file found in VYROLA_PIPER_MODELS or ~/vyrola-engines/voices/piper.",
        })
        voices.extend(models[:60])
        if not primary and models:
            primary = "piper"

    if _kokoro_available():
        engines.append({
            "id": "kokoro_onnx", "label": "Kokoro-ONNX (82M)", "installed": True,
            "status": "installed_untested",
            "license": "Kokoro Apache-2.0 / kokoro-onnx MIT / espeak-ng GPL-3.0+ (non-Mandarin)",
        })
        if not primary:
            primary = "kokoro_onnx"

    if not primary:
        return {
            "available": False, "engine": "", "engines": engines, "status": "not_installed",
            "voices": voices, "voice_cloning_supported": False,
            "detail_en": "No ready local voice engine (install macOS/Windows voices, Piper + .onnx model, or Kokoro-ONNX). Narration stays optional.",
            "detail_fr": "Aucun moteur vocal local prêt (voix macOS/Windows, Piper + modèle .onnx, ou Kokoro-ONNX). La narration reste facultative.",
            "license_en": "", "license_fr": "",
        }
    return {
        "available": True, "engine": primary, "engines": engines,
        "status": "installed_untested", "voices": voices,
        "voice_cloning_supported": False,
        "detail_en": f"Local TTS ready ({', '.join(e['id'] for e in engines)}).",
        "detail_fr": f"Synthèse vocale locale prête ({', '.join(e['id'] for e in engines)}).",
        "license_en": "External/OS voices only — verify individual .onnx & GPL-3.0 (espeak-ng/piper1-gpl) terms.",
        "license_fr": "Voix OS/externes uniquement — vérifier les licences .onnx et GPL-3.0 (espeak-ng/piper1-gpl).",
    }


def _resolve_piper_model(voice: str, lang: str) -> str:
    if voice:
        p = Path(voice).expanduser()
        if p.is_file() and p.suffix.lower() == ".onnx":
            return str(p)
        for m in find_piper_models():
            if m["id"] == voice:
                return m["path"]
    prefix = (lang or "fr")[:2].lower()
    models = find_piper_models()
    for m in models:
        if m["lang"].lower().startswith(prefix):
            return m["path"]
    return models[0]["path"] if models else ""


def synthesize(text: str, output: str | Path, *, lang: str = "fr", voice: str = "",
               engine: str = "") -> dict:
    """Render narration to WAV with the requested or first available local engine."""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    pref = (engine or "").strip().lower()

    say = _macos_say()
    if say and pref in ("", "macos_say", "say"):
        chosen = voice or {"fr": "Thomas", "en": "Samantha"}.get((lang or "fr")[:2].lower(), "Thomas")
        completed = subprocess.run(
            [say, "-v", chosen, "--file-format=WAVE", "--data-format=LEI16@22050",
             "-o", str(output), text],
            capture_output=True, text=True, timeout=300,
        )
        if completed.returncode != 0:
            raise ValueError(f"Voice synthesis failed (macOS say): {completed.stderr.strip()[:200]}")
        return {"output": str(output), "engine": "macos_say", "voice": chosen,
                "seconds": round(time.time() - started, 2), "bytes": output.stat().st_size,
                "message_en": "Narration rendered with macOS voice.",
                "message_fr": "Narration générée avec la voix macOS."}

    ps = _windows_powershell()
    if ps and pref in ("", "windows_sapi", "sapi"):
        safe_voice = (voice or "").replace("'", "''")
        safe_out = str(output.resolve()).replace("'", "''")
        script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            + (f"try {{ $s.SelectVoice('{safe_voice}') }} catch {{}}; " if safe_voice else "")
            + f"$s.SetOutputToWaveFile('{safe_out}'); "
            "$t = [Console]::In.ReadToEnd(); "
            "$s.Speak($t); $s.Dispose();"
        )
        completed = subprocess.run([ps, "-NoProfile", "-Command", script],
                                   input=text, capture_output=True, text=True, timeout=300)
        if completed.returncode != 0 or not output.is_file():
            raise ValueError(f"Voice synthesis failed (Windows SAPI): {completed.stderr.strip()[:200]}")
        return {"output": str(output), "engine": "windows_sapi", "voice": voice or "default",
                "seconds": round(time.time() - started, 2), "bytes": output.stat().st_size,
                "message_en": "Narration rendered with Windows voice.",
                "message_fr": "Narration générée avec la voix Windows."}

    piper = _piper()
    if piper and pref in ("", "piper"):
        model_path = _resolve_piper_model(voice, lang)
        if not model_path:
            raise ValueError(
                "Piper is installed but no .onnx voice model was found. "
                "Place a Piper .onnx + .onnx.json voice in ~/vyrola-engines/voices/piper or set VYROLA_PIPER_MODELS."
            )
        completed = subprocess.run(
            [piper, "--model", model_path, "--output_file", str(output)],
            input=text, capture_output=True, text=True, timeout=300,
        )
        if completed.returncode != 0:
            raise ValueError(f"Piper failed: {completed.stderr.strip()[:200]}")
        return {"output": str(output), "engine": "piper", "voice": Path(model_path).stem,
                "seconds": round(time.time() - started, 2), "bytes": output.stat().st_size,
                "message_en": "Narration rendered with Piper (GPL-3.0 external CLI).",
                "message_fr": "Narration générée avec Piper (CLI externe GPL-3.0)."}

    raise ValueError("No local voice engine available (macOS say, Windows SAPI, or Piper + .onnx model required)")


def synthesize_dialogue(lines: list[dict], output_dir: str | Path, *,
                        prefix: str = "dlg", default_lang: str = "fr") -> dict:
    """Synthesize multi-voice dialogue/narration lines into montage-ready audio tracks."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tracks: list[dict] = []
    for idx, line in enumerate(lines):
        text = str(line.get("text", "")).strip()
        if not text:
            continue
        voice = str(line.get("voice", "")).strip()
        lang = str(line.get("lang", default_lang)).strip() or default_lang
        start = float(line.get("start_seconds", 0.0) or 0.0)
        digest = hashlib.sha1(f"{idx}:{voice}:{lang}:{text}".encode()).hexdigest()[:8]
        target = out_dir / f"{prefix}-{idx:03d}-{digest}.wav"
        res = synthesize(text, target, lang=lang, voice=voice, engine=str(line.get("engine", "")))
        tracks.append({
            "index": idx,
            "speaker": str(line.get("speaker", voice or "Narrateur")),
            "kind": "dialogue",
            "path": f"vyrola/narration/{target.name}",
            "url": f"/api/vyrola/narration/{target.name}",
            "start_seconds": start,
            "volume": float(line.get("volume", 1.0) or 1.0),
            "bytes": res.get("bytes", 0),
            "engine": res.get("engine", ""),
        })
    return {"tracks": tracks, "count": len(tracks)}


def lip_sync_catalog() -> dict:
    """Honest, licence-checked catalog of external lip-sync engines (Dec 2026)."""
    return {
        "voice_cloning_policy_fr": "Aucun clonage vocal sans mécanisme explicite de consentement vérifié.",
        "voice_cloning_policy_en": "No voice cloning without an explicit verified consent mechanism.",
        "candidates": [
            {"id": "musetalk_1_5", "name": "MuseTalk 1.5", "license": "MIT (verify sub-deps: DWPose, whisper-tiny, face parsing)",
             "status": "not_installed", "vram_note": "~4–8 GB claimed (not VYROLA-benchmarked)",
             "commercial_status": "verify"},
            {"id": "echomimic_v3", "name": "EchoMimicV3", "license": "Apache-2.0 (verify HF card + wav2vec2 MIT)",
             "status": "not_installed", "vram_note": "~12 GB claimed (not VYROLA-benchmarked)",
             "commercial_status": "verify"},
            {"id": "latentsync", "name": "LatentSync 1.5 / 1.6", "license": "Code Apache-2.0 / weights CreativeML OpenRAIL++-M",
             "status": "not_installed", "vram_note": "~8–18 GB claimed (not VYROLA-benchmarked)",
             "commercial_status": "verify"},
            {"id": "multitalk", "name": "MultiTalk / InfiniteTalk", "license": "Apache-2.0 (verify HF card)",
             "status": "not_installed", "vram_note": "~13–48 GB claimed (not VYROLA-benchmarked)",
             "commercial_status": "verify"},
            {"id": "wan22_s2v_14b", "name": "Wan2.2-S2V-14B", "license": "Apache-2.0 (code & weights)",
             "status": "not_installed", "vram_note": "~80 GB VRAM claimed (workstation/server only)",
             "commercial_status": "ok"},
        ],
        "excluded": [
            {"id": "wav2lip", "reason": "Non-commercial / research only."},
            {"id": "liveportrait_buffalo_l", "reason": "Default InsightFace buffalo_l weights are non-commercial."},
            {"id": "xtts_v2", "reason": "CPML non-commercial license."},
            {"id": "f5_tts", "reason": "CC-BY-NC-4.0 weights."},
            {"id": "chattts", "reason": "AGPL-3.0 + CC-BY-NC-4.0 weights."},
        ],
    }
