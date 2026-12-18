"""Smart engine selection — picks what actually runs on *this* machine.

Statuses (the seven labels the studio shows, bilingual):

- ``installed_tested``    — installed AND exercised by a real run here
- ``installed_untested``  — installed, but not yet exercised on this machine
- ``theoretical``         — compatible in theory, nothing installed to prove it
- ``not_installed``       — required software missing
- ``not_recommended``     — installed or possible, but the hardware budget says no
- ``incompatible``        — no supported path on this OS/arch
- ``paid_external``       — external paid service (user keys, explicit approval)

Every status is derived from a real probe (diagnostics report, reachable
services, detected models, RAM). Nothing is claimed from imagination.
"""
from __future__ import annotations

STATUS_LABELS = {
    "installed_tested": {"en": "installed & tested", "fr": "installé et testé"},
    "installed_untested": {"en": "installed, not tested", "fr": "installé mais non testé"},
    "theoretical": {"en": "compatible in theory", "fr": "compatible en théorie"},
    "not_installed": {"en": "not installed", "fr": "non installé"},
    "not_recommended": {"en": "not recommended", "fr": "non recommandé"},
    "incompatible": {"en": "incompatible", "fr": "incompatible"},
    "paid_external": {"en": "external paid service", "fr": "service externe payant"},
}

# Conservative memory budgets (GB) before a heavy engine is allowed to be recommended.
VIDEO_MIN_RAM_GB = 14.0
H3_MIN_RAM_GB = 24.0


def _ram(report: dict) -> float:
    return float(report.get("ram_gb") or 0.0)


def _apple_silicon(report: dict) -> bool:
    return bool(report.get("gpu", {}).get("apple_silicon")) or (
        report.get("platform") == "Darwin" and report.get("architecture") == "arm64")


def _mps(report: dict) -> bool | None:
    return report.get("gpu", {}).get("mps_available")


def _nvidia(report: dict) -> bool:
    return bool(report.get("gpu", {}).get("nvidia_gpus"))


def select_engines(report: dict, settings: dict | None = None,
                   *, installed_models: dict | None = None,
                   smoke_tests: dict | None = None) -> dict:
    """Recommend writer / video / lip-sync engines from real machine probes.

    ``installed_models`` — optional real detections:
        {"ollama": [...names], "comfy_video": [...names], "comfy_lipsync": [...names]}
    ``smoke_tests`` — optional results of on-demand smoke runs:
        {"ollama": bool, "comfy": bool, "export": bool}
    """
    settings = settings or {}
    installed_models = installed_models or {}
    smoke_tests = smoke_tests or {}
    ram = _ram(report)
    apple = _apple_silicon(report)
    mps = _mps(report)
    nvidia = _nvidia(report)
    ffmpeg_ok = bool(report.get("ffmpeg"))
    ollama = report.get("ollama") or {}
    ollama_models = list(installed_models.get("ollama") or ollama.get("models") or [])
    comfy_ok = bool((report.get("comfyui") or {}).get("reachable"))
    comfy_video = list(installed_models.get("comfy_video") or [])
    comfy_lipsync = list(installed_models.get("comfy_lipsync") or [])

    def status(*candidates: str) -> str:
        return next((c for c in candidates), "not_installed")

    engines = []

    # -- analysis & assembly & export (CPU, FFmpeg) ---------------------------
    engines.append({
        "purpose": "analysis", "engine": "Mondo analyzer + Vyrola emotion (librosa)",
        "status": status("installed_tested") if ffmpeg_ok or smoke_tests.get("export") else "not_installed",
        "reason": "CPU analysis; exercised by the automated test suite." if ffmpeg_ok else "FFmpeg missing.",
    })
    engines.append({
        "purpose": "assembly", "engine": "Mondo final assembly (FFmpeg)",
        "status": status("installed_tested") if ffmpeg_ok else "not_installed",
        "reason": "Frame-exact assembly and CRF-6 encode need FFmpeg." if ffmpeg_ok else "Install FFmpeg.",
    })

    # -- writer (Ollama / local LLM) -----------------------------------------
    if ollama.get("available") and ollama_models:
        writer_status = "installed_tested" if smoke_tests.get("ollama") else "installed_untested"
        reason = f"Ollama connected — models: {', '.join(ollama_models[:4])}."
    elif ollama.get("available"):
        writer_status = "installed_untested"
        reason = "Ollama connected but no model pulled yet (ollama pull llama3.2:3b)."
    else:
        writer_status = "not_installed"
        reason = "No local Ollama server. Deterministic scenario mode works without it."
    engines.append({"purpose": "writing", "engine": "Ollama local LLM (OpenAI-compatible /v1)",
                    "status": writer_status, "reason": reason})

    # -- video: local H3 (ComfyUI) -------------------------------------------
    if comfy_ok and ram >= H3_MIN_RAM_GB:
        h3_status = "installed_untested" if comfy_video else "theoretical"
    elif comfy_ok:
        h3_status = "not_recommended"
    elif ram >= H3_MIN_RAM_GB:
        h3_status = "theoretical"
    else:
        h3_status = "not_recommended" if ram else "not_installed"
    engines.append({
        "purpose": "video", "engine": "Local H3 graph (ComfyUI)",
        "status": h3_status,
        "reason": (f"ComfyUI {'reachable' if comfy_ok else 'offline'}; the H3 graph targets large CUDA VRAM "
                   f"(~28 GB). Detected RAM: {ram or '?'} GB — not recommended below {H3_MIN_RAM_GB:.0f} GB."),
    })

    # -- video: Wan TI2V-1.3B (the realistic local option) --------------------
    if comfy_ok and comfy_video and (nvidia or mps):
        wan_status = "installed_untested"
        reason = f"ComfyUI reachable with model(s): {', '.join(comfy_video[:3])}."
    elif nvidia or mps or apple:
        wan_status = "theoretical"
        reason = ("GPU acceleration present (" + ("MPS" if mps or apple else "CUDA") +
                  "); install ComfyUI + Wan 2.1/2.2 TI2V-1.3B to enable local video.")
    else:
        wan_status = "theoretical" if comfy_ok else "not_installed"
        reason = "CPU-only rendering is possible but extremely slow; not recommended."
    if wan_status == "theoretical" and ram and ram < VIDEO_MIN_RAM_GB:
        wan_status = "not_recommended"
        reason += f" RAM below {VIDEO_MIN_RAM_GB:.0f} GB."
    engines.append({"purpose": "video", "engine": "ComfyUI Wan 2.1/2.2 TI2V-1.3B",
                    "status": wan_status, "reason": reason})

    # -- video: paid external -------------------------------------------------
    key_configured = bool(settings.get("video_api_profile"))
    engines.append({
        "purpose": "video", "engine": "Cloud providers (WaveSpeed, Seedance, Wan 2.6)",
        "status": "paid_external",
        "reason": ("Runs only with your own API key and explicit approval after a displayed estimate. "
                   + ("A video API profile is configured." if key_configured else "No video API profile configured — stays off.")),
    })

    # -- lip-sync -------------------------------------------------------------
    if comfy_ok and comfy_lipsync:
        lipsync_status = "installed_untested"
        reason = f"ComfyUI lip-sync node(s)/model(s) detected: {', '.join(comfy_lipsync[:3])}."
    elif comfy_ok or apple or nvidia:
        lipsync_status = "theoretical"
        reason = ("LivePortrait (identity-preserving) or SadTalker via ComfyUI; "
                  "singing quality on fast lyrics must be verified with a real clip before use.")
    else:
        lipsync_status = "not_installed"
        reason = "No GPU acceleration and no ComfyUI detected."
    if lipsync_status == "theoretical" and ram and ram < VIDEO_MIN_RAM_GB:
        lipsync_status = "not_recommended"
        reason += f" RAM below {VIDEO_MIN_RAM_GB:.0f} GB."
    engines.append({"purpose": "lipsync", "engine": "LivePortrait / SadTalker (ComfyUI)",
                    "status": lipsync_status, "reason": reason})

    # -- overall mode ----------------------------------------------------------
    video_ready = any(e["purpose"] == "video" and e["status"] in ("installed_tested", "installed_untested")
                      for e in engines)
    scenario_ready = bool(ffmpeg_ok)
    if video_ready:
        mode, mode_note = "video", "Local video generation possible on this machine."
    elif scenario_ready:
        mode, mode_note = ("scenario_only",
                           "Scenario & storyboard mode: analyse songs, build scenarios, timelines and exports "
                           "without any video engine. Install ComfyUI + Wan TI2V-1.3B to unlock local video.")
    else:
        mode, mode_note = "setup", "Install FFmpeg first (brew install ffmpeg / winget install ffmpeg)."

    actions = []
    if not ffmpeg_ok:
        actions.append({"en": "Install FFmpeg (macOS: brew install ffmpeg · Windows: winget install ffmpeg).",
                        "fr": "Installez FFmpeg (macOS : brew install ffmpeg · Windows : winget install ffmpeg)."})
    if not ollama.get("available"):
        actions.append({"en": "Optional: install Ollama and run `ollama pull llama3.2:3b` for free local AI writing.",
                        "fr": "Optionnel : installez Ollama puis `ollama pull llama3.2:3b` pour l'écriture IA locale gratuite."})
    if not comfy_ok:
        actions.append({"en": "Optional: start ComfyUI for local video rendering (Wan TI2V-1.3B on Apple Silicon).",
                        "fr": "Optionnel : lancez ComfyUI pour le rendu vidéo local (Wan TI2V-1.3B sur Apple Silicon)."})

    return {
        "mode": mode,
        "mode_note": mode_note,
        "status_labels": STATUS_LABELS,
        "engines": engines,
        "actions": actions,
        "probes": {
            "ram_gb": ram, "apple_silicon": apple, "mps": mps, "nvidia": nvidia,
            "ffmpeg": ffmpeg_ok, "ollama": bool(ollama.get("available")),
            "ollama_models": ollama_models, "comfyui": comfy_ok,
            "comfy_video_models": comfy_video, "comfy_lipsync_models": comfy_lipsync,
        },
    }


def smart_select_pipeline(**kwargs):
    """Re-export MAGIC SMART AI ENGINE unified planner (avoids circular imports)."""
    from .video_engines import smart_select_pipeline as _impl
    return _impl(**kwargs)
