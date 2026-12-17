"""Magic Engine Universal — single adapter registry, TTL cache & smart selection."""
from __future__ import annotations

import platform
import time

from .base import STATUS_LABELS, EngineStatus, GenerationRequest, GenerationResult, VideoEngine
from .ffmpeg_motion import FFmpegMotionEngine, MOTIONS, motion_from_description
from .phosphene import PhospheneEngine
from .wangp import WanGPEngine

_DETECT_CACHE: tuple[float, list[dict]] | None = None
_CACHE_TTL = 5.0


def all_engines() -> list[VideoEngine]:
    """Return every registered video engine adapter (optional adapters imported lazily)."""
    engines: list[VideoEngine] = []
    try:
        from .fastmetal import FastMetalEngine
        engines.append(FastMetalEngine())
    except ImportError:
        pass
    try:
        from .fastwan import FastWanEngine
        engines.append(FastWanEngine())
    except ImportError:
        pass
    engines.extend([PhospheneEngine(), WanGPEngine(), FFmpegMotionEngine()])
    return engines


def get_engine(name: str) -> VideoEngine | None:
    target = (name or "").strip().lower()
    if target == "ffmpeg":
        target = "ffmpeg_motion"
    for engine in all_engines():
        if engine.name == target:
            return engine
    return None


def resolve_engine(name: str = "auto", *, profile: dict | None = None,
                   mode: str = "auto", require_i2v: bool = False) -> tuple[VideoEngine | None, str]:
    """Resolve an explicit engine name OR ``"auto"`` / ``""`` to a real ready engine."""
    target = (name or "").strip().lower()
    if target in ("", "auto", "magic", "magic_auto"):
        choice = select_video_engine(profile=profile, mode=mode, require_i2v=require_i2v)
        chosen = choice.get("chosen") or "ffmpeg_motion"
        return get_engine(chosen), chosen
    eng = get_engine(target)
    return eng, (eng.name if eng else target)


def detect_all(*, force: bool = False, ttl: float = _CACHE_TTL) -> list[dict]:
    """Detect all registered video engines, cached for ``ttl`` seconds."""
    global _DETECT_CACHE
    now = time.monotonic()
    if not force and _DETECT_CACHE is not None and (now - _DETECT_CACHE[0]) < ttl:
        return [dict(item) for item in _DETECT_CACHE[1]]
    results = [engine.detect().as_dict() for engine in all_engines()]
    _DETECT_CACHE = (now, results)
    return [dict(item) for item in results]


def invalidate_cache() -> None:
    global _DETECT_CACHE
    _DETECT_CACHE = None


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
        if gpu.get("nvidia_gpus"):
            family = "workstation"
        elif gpu.get("amd_gpus"):
            family = "linux_amd"
        else:
            family = "linux_cpu"
    else:
        family = "unknown"
    return {
        "family": family, "system": system, "machine": machine,
        "ram_gb": report.get("ram_gb", 0) if isinstance(report, dict) else 0,
        "gpu": gpu,
    }


ENGINE_TARGETS = {
    "fastmetal": ["mac_apple_silicon"],
    "fastwan": ["workstation", "windows_nvidia"],   # Linux & Windows WSL2 CUDA
    "phosphene": ["mac_apple_silicon"],
    "wangp": ["windows_nvidia", "windows_amd", "windows_cpu", "workstation"],
    "ffmpeg_motion": ["mac_apple_silicon", "windows_nvidia", "windows_amd",
                      "windows_intel", "windows_cpu", "linux_amd", "linux_cpu", "workstation"],
}

# 5 VYROLA Ultimate creation modes (§18) — always honest about real hardware limits.
CREATION_MODES = {
    "express": {
        "label_en": "EXPRESS", "label_fr": "EXPRESS",
        "resolution": "480p", "quality": "fast", "seconds_per_scene": 4, "fps": 16,
        "prefer_engines": ["ffmpeg_motion", "fastwan", "fastmetal"],
        "fast_preview": True,
        "note_en": "Fastest preview: FFmpeg camera animation on images/cards (or lightest installed AI model). Not AI video when using FFmpeg.",
        "note_fr": "Aperçu le plus rapide : animation caméra FFmpeg sur images/cartes (ou modèle IA le plus léger installé). Pas de vidéo IA avec FFmpeg.",
    },
    "turbo": {
        "label_en": "TURBO", "label_fr": "TURBO",
        "resolution": "480p", "quality": "fast", "seconds_per_scene": 5, "fps": 16,
        "prefer_engines": ["fastwan", "fastmetal", "phosphene", "wangp", "ffmpeg_motion"],
        "fast_preview": False,
        "note_en": "Prioritizes distilled fast AI engines (FastWan QAD / FastMetal MLX 1.3B) when installed; falls back honestly otherwise.",
        "note_fr": "Privilégie les moteurs IA distillés rapides (FastWan QAD / FastMetal MLX 1.3B) s'ils sont installés ; sinon repli honnête.",
    },
    "premium": {
        "label_en": "PREMIUM", "label_fr": "PREMIUM",
        "resolution": "720p", "quality": "balanced", "seconds_per_scene": 6, "fps": 24,
        "prefer_engines": ["fastmetal", "fastwan", "phosphene", "wangp", "ffmpeg_motion"],
        "fast_preview": False,
        "note_en": "Balanced quality/speed at 720p (e.g. FastMetal 5B / FastWan / Phosphene LTX balanced).",
        "note_fr": "Équilibre qualité/vitesse en 720p (ex. FastMetal 5B / FastWan / Phosphene LTX équilibré).",
    },
    "cinema": {
        "label_en": "CINEMA", "label_fr": "CINÉMA",
        "resolution": "1080p", "quality": "ultra", "seconds_per_scene": 8, "fps": 24,
        "prefer_engines": ["phosphene", "fastwan", "fastmetal", "wangp", "ffmpeg_motion"],
        "fast_preview": False,
        "note_en": "Highest quality supported by local hardware (may upscale from native 720p and take several minutes per scene).",
        "note_fr": "Qualité maximale supportée par le matériel local (peut agrandir depuis du 720p natif et prendre plusieurs minutes par scène).",
    },
    "auto": {
        "label_en": "AUTO", "label_fr": "AUTO",
        "resolution": "auto", "quality": "balanced", "seconds_per_scene": 5, "fps": 24,
        "prefer_engines": ["fastwan", "fastmetal", "phosphene", "wangp", "ffmpeg_motion"],
        "fast_preview": False,
        "note_en": "Automatically adapts engine and resolution to detected RAM/VRAM/GPU (always displays real limits).",
        "note_fr": "Adapte automatiquement moteur et résolution à la RAM/VRAM/GPU détectée (affiche toujours les vraies limites).",
    },
}

# Legacy 3-key aliases preserved for existing callers and tests.
PRODUCTION_MODES = {
    "fast": CREATION_MODES["turbo"],
    "balanced": CREATION_MODES["premium"],
    "ultra": CREATION_MODES["cinema"],
}


def _is_engine_usable(name: str, status: dict, *, require_i2v: bool = False,
                      ram_gb: float = 0.0, vram_gb: float = 0.0, family: str = "") -> bool:
    """True only if the engine is installed, has verified models (when AI), fits memory, and matches I2V."""
    if not status or not status.get("installed"):
        return False
    if name == "ffmpeg_motion":
        return True
    # Never auto-select an AI engine without verified local models (except Phosphene if live API handles catalog).
    models = status.get("models") or []
    if name in ("fastmetal", "fastwan", "wangp") and not models:
        return False
    if require_i2v and name == "fastmetal":
        return False
    if require_i2v and name == "fastwan":
        if not any("ti2v" in m.lower() or "i2v" in m.lower() for m in models):
            return False
    # Memory guards: never provoke OOM on small Macs/GPUs, never restrict high-end machines.
    if name == "fastmetal" and ram_gb and ram_gb < 15.0:
        return False
    if name == "fastwan" and vram_gb and vram_gb < 11.0:
        return False
    if name == "wangp" and vram_gb and vram_gb < 4.0 and family.startswith("windows_nvidia"):
        return False
    return True


def select_video_engine(profile: dict | None = None, *, statuses_list: list[dict] | None = None,
                        mode: str = "auto", require_i2v: bool = False) -> dict:
    """Pick the real engine for this machine: verified installed+running first, never incompatible or empty."""
    profile = profile or machine_profile()
    family = profile["family"]
    ram_gb = float(profile.get("ram_gb") or 0.0)
    gpu = profile.get("gpu") or {}
    vram_gb = float(gpu.get("nvidia_vram_gb") or gpu.get("amd_vram_gb") or 0.0)
    snap = statuses_list if statuses_list is not None else detect_all()
    statuses = {item["name"]: item for item in snap}
    mode_cfg = CREATION_MODES.get((mode or "auto").lower(), CREATION_MODES["auto"])
    preferred = list(mode_cfg["prefer_engines"])
    # On native Windows, prefer native engines (wangp) before WSL2-only fastwan when both are ready.
    if family == "windows_nvidia" and "wangp" in preferred and "fastwan" in preferred:
        preferred.remove("wangp")
        preferred.insert(preferred.index("fastwan"), "wangp")
    compatible_order = [n for n in preferred if family in ENGINE_TARGETS.get(n, [])]
    for n in ENGINE_TARGETS:
        if n not in compatible_order and family in ENGINE_TARGETS[n]:
            compatible_order.append(n)

    chosen = ""
    for name in compatible_order:
        status = statuses.get(name) or {}
        if status.get("running") and _is_engine_usable(
            name, status, require_i2v=require_i2v, ram_gb=ram_gb, vram_gb=vram_gb, family=family
        ):
            chosen = name
            break
    if not chosen:
        for name in compatible_order:
            status = statuses.get(name) or {}
            if _is_engine_usable(
                name, status, require_i2v=require_i2v, ram_gb=ram_gb, vram_gb=vram_gb, family=family
            ):
                chosen = name
                break
    if not chosen and "ffmpeg_motion" in statuses:
        chosen = "ffmpeg_motion"
    return {
        "machine": profile,
        "chosen": chosen,
        "mode": mode,
        "require_i2v": require_i2v,
        "engines": list(statuses.values()),
        "production_modes": PRODUCTION_MODES,
        "creation_modes": CREATION_MODES,
        "status_labels": STATUS_LABELS,
    }
