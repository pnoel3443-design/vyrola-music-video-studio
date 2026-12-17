"""NEXORA central engine registry — ONE unified, cached, honest snapshot.

Replaces the competing detection loops across VYROLA: every video engine is
probed at most once per snapshot (via ``mmv.vyrola.video_engines.detect_all``
with a short TTL cache). ComfyUI, Ollama, Voice and Safety are probed honestly
(never hardcoded green). ``heavy`` marks multi-GB model engines serialized by
:mod:`mmv.nexora.resources`.
"""
from __future__ import annotations

import platform
from dataclasses import dataclass
from typing import Callable

from mmv.vyrola.video_engines import (
    CREATION_MODES,
    PRODUCTION_MODES,
    all_engines,
    detect_all as detect_video_engines,
    get_engine,
    machine_profile,
    select_video_engine,
)


@dataclass
class NexoraEngine:
    id: str
    label_en: str
    label_fr: str
    kind: str
    heavy: bool = False
    is_ai: bool = True
    detect: Callable[[], dict] = lambda: {}
    license_note_en: str = ""
    license_note_fr: str = ""
    commercial_status: str = "verify"   # ok | external_only | verify | excluded


def _ollama_status() -> dict:
    try:
        from mmv.vyrola.ollama import detect
        info = detect()
        return {"status": "installed_untested" if info.get("installed") else "not_installed",
                "detail_en": str(info.get("detail_en", "")),
                "detail_fr": str(info.get("detail_fr", "")),
                "models": info.get("models", []),
                "url": info.get("url", "")}
    except Exception as exc:                                  # noqa: BLE001
        return {"status": "not_installed", "detail_en": str(exc), "detail_fr": str(exc)}


def _comfy_status() -> dict:
    comfy_url = "http://127.0.0.1:8188"
    try:
        from mmv.vyrola.diagnostics import _http_ok
        reachable = _http_ok(comfy_url + "/system_stats", timeout=0.6)
    except Exception:                                         # noqa: BLE001
        reachable = False
    if reachable:
        return {"status": "installed_untested", "url": comfy_url,
                "detail_en": f"ComfyUI reachable at {comfy_url} (external GPL-3.0 install).",
                "detail_fr": f"ComfyUI joignable sur {comfy_url} (installation externe GPL-3.0)."}
    return {"status": "not_installed", "url": comfy_url,
            "detail_en": "Optional — not reachable on 127.0.0.1:8188 (install separately).",
            "detail_fr": "Optionnel — non joignable sur 127.0.0.1:8188 (installation séparée)."}


def _voice_status() -> dict:
    try:
        from mmv.vyrola import voice
        info = voice.detect()
        return {"status": info.get("status", "not_installed"),
                "detail_en": info.get("detail_en", ""),
                "detail_fr": info.get("detail_fr", "")}
    except Exception as exc:                                  # noqa: BLE001
        return {"status": "not_installed", "detail_en": str(exc), "detail_fr": str(exc)}


def _safety_status() -> dict:
    from mmv.vyrola.safety import moderation_guards
    guards = moderation_guards()
    return {"status": "installed_tested",
            "detail_en": f"text checks essential={guards['text']['essential']} (never disableable)",
            "detail_fr": f"contrôles texte essentiels={guards['text']['essential']} (jamais désactivables)"}


def _from_video_map(video_map: dict[str, dict], name: str) -> dict:
    item = video_map.get(name) or {}
    if not item:
        return {"status": "not_installed", "detail_en": "", "detail_fr": ""}
    return {
        "status": item.get("status", "not_installed"),
        "detail_en": item.get("detail_en", ""),
        "detail_fr": item.get("detail_fr", ""),
        "models": item.get("models", []),
        "version": item.get("version", ""),
        "url": item.get("url", ""),
    }


def engine_registry(video_snapshot: list[dict] | None = None) -> list[NexoraEngine]:
    """Build the unified registry from a single video-engine detection snapshot."""
    snap = video_snapshot if video_snapshot is not None else detect_video_engines()
    vmap = {item["name"]: item for item in snap}
    entries: list[NexoraEngine] = [
        NexoraEngine("ollama", "Ollama — scenarios & prompts", "Ollama — scénarios et textes",
                     "text", heavy=False, detect=_ollama_status,
                     license_note_en="MIT", license_note_fr="MIT", commercial_status="ok"),
        NexoraEngine("comfyui", "ComfyUI — image & workflow engine", "ComfyUI — images et workflows IA",
                     "image", heavy=True, detect=_comfy_status,
                     license_note_en="GPL-3.0 (external install, API only)",
                     license_note_fr="GPL-3.0 (installation externe, API uniquement)",
                     commercial_status="external_only"),
    ]
    for eng in all_engines():
        name = eng.name
        is_ff = (name == "ffmpeg_motion")
        kind = "montage" if is_ff else "video"
        heavy = not is_ff
        item = vmap.get(name, {})
        entries.append(NexoraEngine(
            id="ffmpeg" if is_ff else name,
            label_en="FFmpeg — montage & camera animation (not AI)" if is_ff else eng.label,
            label_fr="FFmpeg — montage et animation caméra (pas IA)" if is_ff else eng.label,
            kind=kind, heavy=heavy, is_ai=not is_ff,
            detect=(lambda n=name, vm=vmap: _from_video_map(vm, n)),
            license_note_en=item.get("license_note_en", ""),
            license_note_fr=item.get("license_note_fr", ""),
            commercial_status="ok" if name in ("fastwan", "fastmetal", "ffmpeg_motion") else "external_only",
        ))
    entries.extend([
        NexoraEngine("voice", "Local voices — narration", "Voix locales — narration",
                     "audio", heavy=False, detect=_voice_status,
                     license_note_en="Kokoro-ONNX (Apache-2.0, check espeak-ng) / macOS say / Piper (GPL-3.0 external)",
                     license_note_fr="Kokoro-ONNX (Apache-2.0, vérifier espeak-ng) / macOS say / Piper (GPL-3.0 externe)",
                     commercial_status="verify"),
        NexoraEngine("safety", "MAGIC SAFETY", "MAGIC SAFETY",
                     "safety", heavy=False, is_ai=False, detect=_safety_status,
                     license_note_en="Project code — Apache-2.0",
                     license_note_fr="Code du projet — Apache-2.0",
                     commercial_status="ok"),
    ])
    return entries


def _cached_hardware_summary() -> dict:
    """Lightweight hardware summary (RAM + GPU) so machine_profile never defaults to ram=0/gpu={}."""
    from . import resources
    gpu: dict = {}
    try:
        from mmv.vyrola.diagnostics import detect_gpu
        gpu = detect_gpu()
    except Exception:                                         # noqa: BLE001
        try:
            from mmv.vyrola.diagnostics import _detect_gpu
            gpu = _detect_gpu()
        except Exception:                                     # noqa: BLE001
            gpu = {}
    return {"ram_gb": resources.total_ram_gb(), "free_ram_gb": resources.free_ram_gb(), "gpu": gpu}


def aggregate_status(*, force: bool = False) -> dict:
    """One honest snapshot of every NEXORA engine (single cached video scan)."""
    snap = detect_video_engines(force=force)
    machine = machine_profile(_cached_hardware_summary())
    engines = []
    for engine in engine_registry(video_snapshot=snap):
        info = engine.detect()
        engines.append({
            "id": engine.id, "label_en": engine.label_en, "label_fr": engine.label_fr,
            "kind": engine.kind, "heavy": engine.heavy, "is_ai": engine.is_ai,
            "status": info.get("status", "not_installed"),
            "detail_en": info.get("detail_en", ""), "detail_fr": info.get("detail_fr", ""),
            "license_note_en": engine.license_note_en, "license_note_fr": engine.license_note_fr,
            "commercial_status": engine.commercial_status,
            "models": info.get("models", []), "version": info.get("version", ""),
            "url": info.get("url", ""),
        })
    video_choice = select_video_engine(machine, statuses_list=snap)
    return {"machine": machine, "engines": engines,
            "chosen_video_engine": video_choice.get("chosen", ""),
            "production_modes": PRODUCTION_MODES,
            "creation_modes": CREATION_MODES}


def resource_report() -> dict:
    """Real machine facts used for MAGIC ENGINE AUTO decisions."""
    from . import resources
    snap = aggregate_status()
    heavy_ready = [e["id"] for e in snap["engines"]
                   if e["heavy"] and e["status"] in ("installed_tested", "installed_untested")]
    return {
        "platform": platform.platform(),
        "machine": snap["machine"],
        "ram_gb": resources.total_ram_gb(),
        "disk_free_gb": resources.free_disk_gb("."),
        "heavy_engines_ready": heavy_ready,
    }


__all__ = ["NexoraEngine", "engine_registry", "aggregate_status", "resource_report", "get_engine"]
