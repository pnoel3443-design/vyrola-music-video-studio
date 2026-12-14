"""NEXORA engine registry — unified, honest statuses across all adapters.

Each entry wraps an EXISTING adapter (never a copy of its logic):
``kind`` is one of text | image | video | audio | montage | safety.
``heavy`` marks engines that load multi-GB models (only one at a time).
"""
from __future__ import annotations

import platform
from dataclasses import dataclass, field
from typing import Callable

from mmv.vyrola.video_engines import detect_all as detect_video_engines
from mmv.vyrola.video_engines import machine_profile, select_video_engine


@dataclass
class NexoraEngine:
    id: str
    label_en: str
    label_fr: str
    kind: str
    heavy: bool = False
    detect: Callable[[], dict] = lambda: {}
    license_note_en: str = ""
    license_note_fr: str = ""


def _ollama_status() -> dict:
    try:
        from mmv.vyrola.ollama import detect
        info = detect()
        return {"status": "installed_untested" if info.get("installed") else "not_installed",
                "detail_en": str(info.get("detail_en", "")), "detail_fr": str(info.get("detail_fr", "")),
                "models": info.get("models", [])}
    except Exception as exc:                                  # noqa: BLE001
        return {"status": "not_installed", "detail_en": str(exc), "detail_fr": str(exc)}


def _ffmpeg_status() -> dict:
    for item in detect_video_engines():
        if item.get("name") == "ffmpeg_motion":
            return {"status": item.get("status", "not_installed"),
                    "detail_en": item.get("detail_en", ""), "detail_fr": item.get("detail_fr", "")}
    return {"status": "not_installed", "detail_en": "", "detail_fr": ""}


def _video_status(name: str) -> Callable[[], dict]:
    def detect() -> dict:
        for item in detect_video_engines():
            if item.get("name") == name:
                return {"status": item.get("status", "not_installed"),
                        "detail_en": item.get("detail_en", ""), "detail_fr": item.get("detail_fr", ""),
                        "models": item.get("models", []), "version": item.get("version", "")}
        return {"status": "not_installed", "detail_en": "", "detail_fr": ""}
    return detect


def _voice_status() -> dict:
    try:
        from mmv.vyrola import voice
        info = voice.detect()
        return {"status": info.get("status", "not_installed"),
                "detail_en": info.get("detail_en", ""), "detail_fr": info.get("detail_fr", "")}
    except Exception as exc:                                  # noqa: BLE001
        return {"status": "not_installed", "detail_en": str(exc), "detail_fr": str(exc)}


def _safety_status() -> dict:
    from mmv.vyrola.safety import moderation_guards
    guards = moderation_guards()
    return {"status": "installed_tested",
            "detail_en": f"text checks essential={guards['text']['essential']} (never disableable)",
            "detail_fr": f"contrôles texte essentiels={guards['text']['essential']} (jamais désactivables)"}


def engine_registry() -> list[NexoraEngine]:
    return [
        NexoraEngine("ollama", "Ollama — scenarios & prompts", "Ollama — scénarios et textes",
                     "text", heavy=False, detect=_ollama_status,
                     license_note_en="MIT", license_note_fr="MIT"),
        NexoraEngine("comfyui", "ComfyUI — image generation", "ComfyUI — images IA",
                     "image", heavy=True, detect=lambda: {"status": "theoretical",
                     "detail_en": "optional — configured in Studio Pro",
                     "detail_fr": "optionnel — configurable dans Studio Pro"},
                     license_note_en="GPL-3.0 (external install, API only)", license_note_fr="GPL-3.0 (install externe, API uniquement)"),
        NexoraEngine("phosphene", "Phosphene / LTX — video (Mac)", "Phosphene / LTX — vidéos IA (Mac)",
                     "video", heavy=True, detect=_video_status("phosphene"),
                     license_note_en="MIT app; LTX-2.x weights licence", license_note_fr="app MIT ; licence des poids LTX-2.x"),
        NexoraEngine("wangp", "WanGP — video (Windows)", "WanGP — vidéos IA (Windows)",
                     "video", heavy=True, detect=_video_status("wangp"),
                     license_note_en="WanGP Community License 2.0", license_note_fr="WanGP Community License 2.0"),
        NexoraEngine("ffmpeg", "FFmpeg — montage & export", "FFmpeg — montage et export",
                     "montage", heavy=False, detect=_ffmpeg_status,
                     license_note_en="LGPL/GPL builds", license_note_fr="builds LGPL/GPL"),
        NexoraEngine("voice", "Local voices — narration", "Voix locales — narration",
                     "audio", heavy=False, detect=_voice_status,
                     license_note_en="macOS say / Piper (MIT)", license_note_fr="macOS say / Piper (MIT)"),
        NexoraEngine("safety", "MAGIC SAFETY", "MAGIC SAFETY",
                     "safety", heavy=False, detect=_safety_status,
                     license_note_en="project code — Apache 2.0", license_note_fr="code du projet — Apache 2.0"),
    ]


def aggregate_status() -> dict:
    """One honest snapshot of every NEXORA engine (no fake greens)."""
    machine = machine_profile()
    engines = []
    for engine in engine_registry():
        info = engine.detect()
        engines.append({
            "id": engine.id, "label_en": engine.label_en, "label_fr": engine.label_fr,
            "kind": engine.kind, "heavy": engine.heavy,
            "status": info.get("status", "not_installed"),
            "detail_en": info.get("detail_en", ""), "detail_fr": info.get("detail_fr", ""),
            "license_note_en": engine.license_note_en, "license_note_fr": engine.license_note_fr,
            "models": info.get("models", []), "version": info.get("version", ""),
        })
    video_choice = select_video_engine(machine)
    return {"machine": machine, "engines": engines,
            "chosen_video_engine": video_choice.get("chosen", ""),
            "production_modes": video_choice.get("production_modes", {})}


def resource_report() -> dict:
    """Real machine facts used for MAGIC ENGINE AUTO decisions."""
    machine = machine_profile()
    heavy_ready = [e["id"] for e in aggregate_status()["engines"]
                   if e["heavy"] and e["status"] in ("installed_tested", "installed_untested")]
    return {"platform": platform.platform(), "machine": machine,
            "heavy_engines_ready": heavy_ready}
