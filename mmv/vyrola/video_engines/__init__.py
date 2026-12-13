"""Magic Engine Universal — adapter registry and smart selection."""
from __future__ import annotations

import platform

from .base import STATUS_LABELS, EngineStatus, GenerationRequest, GenerationResult, VideoEngine
from .ffmpeg_motion import FFmpegMotionEngine, MOTIONS, motion_from_description
from .phosphene import PhospheneEngine
from .wangp import WanGPEngine


def all_engines() -> list[VideoEngine]:
    return [FFmpegMotionEngine(), PhospheneEngine(), WanGPEngine()]


def detect_all() -> list[dict]:
    return [engine.detect().as_dict() for engine in all_engines()]


def machine_profile(report: dict | None = None) -> dict:
    """Describe the real machine configuration family (honest, measured)."""
    system = platform.system()
    machine = platform.machine()
    report = report or {}
    gpu = report.get("gpu", {}) if isinstance(report, dict) else {}
    if system == "Darwin" and machine == "arm64":
        family = "mac_apple_silicon"
    elif system == "Windows":
        if gpu.get("nvidia_gpus"):
            family = "windows_nvidia"
        elif gpu.get("amd_gpus"):
            family = "windows_amd"
        elif gpu.get("intel_gpus"):
            family = "windows_intel"
        else:
            family = "windows_cpu"
    elif system == "Linux":
        family = "workstation" if gpu.get("nvidia_gpus") else "linux_cpu"
    else:
        family = "unknown"
    return {"family": family, "system": system, "machine": machine,
            "ram_gb": report.get("ram_gb", 0) if isinstance(report, dict) else 0,
            "gpu": gpu}

# Which engines target which machine families (documented compatibility).
ENGINE_TARGETS = {
    "phosphene": ["mac_apple_silicon"],
    "wangp": ["windows_nvidia", "windows_amd", "windows_cpu", "workstation"],
    "ffmpeg_motion": ["mac_apple_silicon", "windows_nvidia", "windows_amd",
                      "windows_intel", "windows_cpu", "linux_cpu", "workstation"],
}

PRODUCTION_MODES = {
    "fast": {
        "label_en": "Magic Fast", "label_fr": "Magic Fast",
        "resolution": "480p", "seconds_per_scene": 5, "quality": "fast",
        "note_en": "Light models, short segments, quick preview, low memory.",
        "note_fr": "Modèles légers, séquences courtes, aperçu rapide, mémoire réduite.",
    },
    "balanced": {
        "label_en": "Magic Balanced", "label_fr": "Magic Balanced",
        "resolution": "768p", "seconds_per_scene": 8, "quality": "balanced",
        "note_en": "Balance of quality, resolution and speed.",
        "note_fr": "Équilibre entre qualité, résolution et rapidité.",
    },
    "ultra": {
        "label_en": "Magic Ultra Premium", "label_fr": "Magic Ultra Premium",
        "resolution": "1080p", "seconds_per_scene": 10, "quality": "ultra",
        "note_en": "Best quality the detected hardware can really run (verified values only).",
        "note_fr": "Meilleure qualité réellement accessible sur le matériel détecté (valeurs vérifiées uniquement).",
    },
}


def select_video_engine(profile: dict | None = None) -> dict:
    """Pick the real engine for this machine: installed+running first."""
    profile = profile or machine_profile()
    family = profile["family"]
    statuses = {item["name"]: item for item in detect_all()}
    order = [name for name in ENGINE_TARGETS if family in ENGINE_TARGETS[name]]
    chosen = ""
    for name in order:
        status = statuses.get(name) or {}
        if status.get("running"):
            chosen = name
            break
    if not chosen:
        for name in order:
            status = statuses.get(name) or {}
            if status.get("installed"):
                chosen = name
                break
    if not chosen and "ffmpeg_motion" in statuses:
        chosen = "ffmpeg_motion"
    return {"machine": profile, "chosen": chosen, "engines": list(statuses.values()),
            "production_modes": PRODUCTION_MODES, "status_labels": STATUS_LABELS}
