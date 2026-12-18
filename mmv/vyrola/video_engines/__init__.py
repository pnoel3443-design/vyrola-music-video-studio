"""Magic Engine Universal — single adapter registry, TTL cache & smart selection."""
from __future__ import annotations

import platform
import time

from .base import RUN_KIND_LABELS, STATUS_LABELS, TEST_STATUS_LABELS, EngineStatus, GenerationRequest, GenerationResult, VideoEngine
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
        from .sd_cpp import SdCppEngine
        engines.append(SdCppEngine())
    except ImportError:
        pass
    try:
        from .lightx2v import LightX2VEngine
        engines.append(LightX2VEngine())
    except ImportError:
        pass
    try:
        from .fastwan import FastWanEngine
        engines.append(FastWanEngine())
    except ImportError:
        pass
    try:
        from .mlx_video import MlxVideoEngine
        engines.append(MlxVideoEngine())
    except ImportError:
        pass
    engines.extend([PhospheneEngine(), WanGPEngine(), FFmpegMotionEngine()])
    return engines


def get_engine(name: str) -> VideoEngine | None:
    target = (name or "").strip().lower()
    if target == "ffmpeg":
        target = "ffmpeg_motion"
    elif target in ("fastmetal_lota", "fastmetal_subprocess"):
        target = "fastmetal"
    elif target in ("sdcpp", "stable_diffusion_cpp", "stable-diffusion.cpp"):
        target = "sd_cpp"
    for engine in all_engines():
        if engine.name == target:
            return engine
    return None


def resolve_engine(name: str = "auto", *, profile: dict | None = None,
                   mode: str = "auto", require_i2v: bool = False) -> tuple[VideoEngine | None, str]:
    """Resolve an explicit engine name OR ``"auto"`` / ``""`` to a real ready engine."""
    target = (name or "").strip().lower()
    if target in ("", "auto", "magic", "magic_auto", "universal", "vyrola_universal"):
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
    "sd_cpp": ["mac_apple_silicon", "windows_nvidia", "windows_amd", "windows_intel",
               "workstation", "linux_nvidia", "linux_amd"],
    "lightx2v": ["windows_nvidia", "workstation", "linux_nvidia"],
    "mlx_video": ["mac_apple_silicon"],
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
    if name in ("fastmetal", "fastwan", "wangp", "mlx_video", "sd_cpp", "lightx2v") and not models:
        return False
    if require_i2v and name == "fastmetal":
        return False
    if name == "sd_cpp":
        if family == "mac_apple_silicon" and ram_gb and ram_gb < 15.0:
            return False
        if family in ("windows_nvidia", "workstation", "linux_nvidia") and vram_gb and vram_gb < 6.0:
            return False
        if family in ("windows_cpu", "linux_cpu", "unknown"):
            return False
    if name == "lightx2v":
        if family not in ("windows_nvidia", "workstation", "linux_nvidia"):
            return False
        if vram_gb and vram_gb < 11.0:
            return False
    if name == "mlx_video" and ram_gb and ram_gb < 15.0:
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
    is_express = (mode or "auto").strip().lower() == "express"
    # On native Windows NVIDIA, prefer LightX2V (Option 1B) / sd_cpp (true I2V) / native wangp before WSL2 fastwan.
    if not is_express and family in ("windows_nvidia", "workstation", "linux_nvidia"):
        if "sd_cpp" not in preferred:
            preferred.insert(0 if require_i2v else 1, "sd_cpp")
        if "lightx2v" not in preferred:
            preferred.insert(0, "lightx2v")
    if family == "windows_nvidia" and "wangp" in preferred and "fastwan" in preferred:
        preferred.remove("wangp")
        preferred.insert(preferred.index("fastwan"), "wangp")
    # On Apple Silicon when strict I2V is requested, prefer sd_cpp (FastWan 2.2 TI2V) / mlx_video / phosphene
    # (FastMetal MLX is strictly T2V-only).
    if require_i2v and family == "mac_apple_silicon":
        for cand in ("mlx_video", "sd_cpp"):
            if cand in preferred:
                preferred.remove(cand)
            idx = preferred.index("phosphene") if "phosphene" in preferred else (1 if is_express and preferred[:1] == ["ffmpeg_motion"] else max(0, len(preferred) - 1))
            preferred.insert(idx, cand)
    elif not is_express and family in ("windows_amd", "windows_intel", "linux_amd") and "sd_cpp" not in preferred:
        preferred.insert(0, "sd_cpp")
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
        "run_kind_labels": RUN_KIND_LABELS,
        "test_status_labels": TEST_STATUS_LABELS,
        "universal_profiles": universal_hardware_profiles(),
    }


def universal_hardware_profiles() -> list[dict]:
    """Document honest adaptive profiles across modest, intermediate and pro machines (§21)."""
    return [
        {
            "id": "mac_silicon_8gb", "family": "mac_apple_silicon", "memory": "8 Go unifiés",
            "recommended_modes": ["express"], "ai_video": False,
            "note_fr": "Mémoire unifiée trop juste pour FastMetal 1.3B/5B (16 Go+ requis) : animatique FFmpeg + narration + montage.",
            "note_en": "Unified memory too tight for FastMetal 1.3B/5B (16 GB+ required): FFmpeg camera animation + montage.",
        },
        {
            "id": "mac_silicon_16gb", "family": "mac_apple_silicon", "memory": "16 Go unifiés (ex. Air M1/M2/M3)",
            "recommended_modes": ["express", "turbo", "auto"], "ai_video": True,
            "note_fr": "FastMetal 1.3B/5B QAD avec TAEHV + RIFE 2× (--fast). En mode Auto ou sous pression mémoire, VYROLA réduit la résolution native et désactive --compile pour éviter le swap.",
            "note_en": "FastMetal 1.3B/5B QAD with TAEHV + RIFE 2x (--fast). In Auto or under memory pressure, VYROLA lowers native resolution and disables --compile to avoid swap thrashing.",
        },
        {
            "id": "mac_silicon_24_32gb", "family": "mac_apple_silicon", "memory": "24–32 Go unifiés",
            "recommended_modes": ["express", "turbo", "auto", "premium"], "ai_video": True,
            "note_fr": "FastMetal 5B 704p fluide avec TAEHV + --compile (+ RIFE 2× optionnel), mflux FLUX.2-klein-4B / Z-Image-Turbo 4-bit.",
            "note_en": "Smooth FastMetal 5B 704p with TAEHV + --compile (optional RIFE 2x), mflux FLUX.2-klein-4B / Z-Image-Turbo 4-bit.",
        },
        {
            "id": "mac_silicon_36_plus", "family": "mac_apple_silicon", "memory": "36–128+ Go unifiés (Pro/Max/Ultra)",
            "recommended_modes": ["express", "turbo", "auto", "premium", "cinema"], "ai_video": True,
            "note_fr": "FastMetal 5B 704p natif sans RIFE en Premium/Cinéma, FastMetal 14B possible (expérimental, voir FastVideo #2016), mflux 8-bit/BF16.",
            "note_en": "Native FastMetal 5B 704p without RIFE in Premium/Cinema, FastMetal 14B feasible (experimental, see FastVideo #2016), mflux 8-bit/BF16.",
        },
        {
            "id": "win_nvidia_6_8gb", "family": "windows_nvidia", "memory": "6–8 Go VRAM NVIDIA",
            "recommended_modes": ["express", "turbo"], "ai_video": True,
            "note_fr": "480p quantifié (ex. Wan 2.1/2.2 via installation externe utilisateur). FastWan CUDA demande 12 Go+ VRAM.",
            "note_en": "Quantized 480p (e.g. Wan 2.1/2.2 via external user install). FastWan CUDA requires 12 GB+ VRAM.",
        },
        {
            "id": "win_nvidia_12_16gb", "family": "windows_nvidia", "memory": "12–16 Go VRAM NVIDIA (RTX 30/40/50)",
            "recommended_modes": ["express", "turbo", "auto", "premium"], "ai_video": True,
            "note_fr": "FastWan-QAD (Linux/WSL2, Apache-2.0) en 480p/704p, Wan 2.2 TI2V-5B I2V sur CUDA.",
            "note_en": "FastWan-QAD (Linux/WSL2, Apache-2.0) at 480p/704p, Wan 2.2 TI2V-5B I2V on CUDA.",
        },
        {
            "id": "nvidia_24_plus", "family": "workstation", "memory": "24 Go+ VRAM NVIDIA (RTX 3090/4090/5090/Pro)",
            "recommended_modes": ["express", "turbo", "auto", "premium", "cinema"], "ai_video": True,
            "note_fr": "FastWan-QAD FP8/BF16, Wan 2.2 TI2V-5B I2V, modèles 14B/LTX-2.x et Z-Image-Turbo/FLUX.2-klein-4B haute vitesse.",
            "note_en": "FastWan-QAD FP8/BF16, Wan 2.2 TI2V-5B I2V, 14B/LTX-2.x and full-speed Z-Image-Turbo/FLUX.2-klein-4B.",
        },
        {
            "id": "amd_intel_gpu", "family": "windows_amd", "memory": "AMD Radeon / Intel Arc",
            "recommended_modes": ["express"], "ai_video": False,
            "note_fr": "Montage FFmpeg garanti ; accélération IA vidéo dépendante de ROCm/DirectML et d'une installation externe (compatibilité théorique non validée ici).",
            "note_en": "FFmpeg montage guaranteed; AI video depends on ROCm/DirectML and external install (theoretical compatibility, not validated here).",
        },
        {
            "id": "cpu_only", "family": "linux_cpu", "memory": "CPU uniquement (8–64 Go RAM)",
            "recommended_modes": ["express"], "ai_video": False,
            "note_fr": "Animatique FFmpeg, montage multi-pistes, narration, sous-titres et export multi-format. La diffusion vidéo IA sur CPU seul est impraticablement lente.",
            "note_en": "FFmpeg camera animation, multi-track montage, narration, subtitles and multi-format export. CPU-only video diffusion is impractically slow.",
        },
    ]


def classify_hardware_tier(profile: dict | None = None) -> str:
    """Classify machine capability tier without ever capping powerful workstations."""
    prof = profile or machine_profile()
    fam = str(prof.get("family") or "unknown")
    ram = float(prof.get("ram_gb") or 0.0)
    gpu = prof.get("gpu") or {}
    vram = float(gpu.get("nvidia_vram_gb") or gpu.get("amd_vram_gb") or 0.0)
    if fam == "mac_apple_silicon":
        if ram >= 64:
            return "mac_ultra"
        if ram >= 32:
            return "mac_pro_max"
        if ram >= 24:
            return "mac_mid_24gb"
        if ram >= 15:
            return "mac_entry_16gb"
        return "mac_low_8gb"
    if fam in ("workstation", "windows_nvidia"):
        if vram >= 24:
            return "nvidia_workstation_24gb_plus"
        if vram >= 12:
            return "nvidia_mid_12_16gb"
        if vram >= 6:
            return "nvidia_entry_6_8gb"
    return "cpu_or_limited"


def smart_select_pipeline(
    *,
    profile: dict | None = None,
    statuses_list: list[dict] | None = None,
    mode: str = "auto",
    priority: str = "balanced",
    duration_seconds: float = 15.0,
    require_continuity: bool = False,
    require_i2v: bool = False,
    has_reference_images: bool = False,
    aspect: str = "16:9",
    target_resolution: str = "1080p",
    chip_name: str = "",
    gpu_count: int = 1,
    pressure_level: str = "normal",
    use_experimental_kv_cache: bool = False,
) -> dict:
    """MAGIC SMART AI ENGINE — unified image + video + concurrency plan across 5 modes.

    Never caps high-end machines (32–128 GB Mac Pro/Max/Ultra or 24 GB+ CUDA
    workstations) to Mac M2 16 GB limits. Explicitly distinguishes true AI video
    from FFmpeg still-image camera animation (``is_ai_video``).
    """
    prof = profile or machine_profile()
    fam = str(prof.get("family") or "unknown")
    ram = float(prof.get("ram_gb") or 0.0)
    gpu = prof.get("gpu") or {}
    vram = float(gpu.get("nvidia_vram_gb") or gpu.get("amd_vram_gb") or 0.0)
    tier = classify_hardware_tier(prof)
    norm_mode = (mode or "auto").strip().lower()
    if norm_mode not in CREATION_MODES:
        norm_mode = "auto"

    norm_priority = (priority or "balanced").strip().lower()
    if norm_priority not in ("speed", "balanced", "quality", "continuity"):
        norm_priority = "balanced"
    need_i2v = bool(require_i2v or norm_priority == "continuity" or (require_continuity and has_reference_images))
    video_choice = select_video_engine(
        profile=prof, statuses_list=statuses_list, mode=norm_mode, require_i2v=need_i2v,
    )
    chosen_video = str(video_choice.get("chosen") or "ffmpeg_motion")
    is_ai_video = chosen_video != "ffmpeg_motion"

    # Build image plan via MAGIC IMAGE ENGINE (respects PREMIUM/CINEMA native res & 512 tok lock)
    from ..magic_image_engine import plan_image_run
    img_plan = plan_image_run(
        mode=norm_mode,
        aspect=aspect,
        has_reference=bool(has_reference_images or require_continuity),
        ram_gb=ram if ram > 0 else 16.0,
        vram_gb=vram,
        pressure_level=pressure_level,
        platform_name="Darwin" if fam == "mac_apple_silicon" else str(prof.get("system") or ""),
        chip_gen=chip_name,
        options={"use_kv_cache": bool(use_experimental_kv_cache)},
    )

    from ..parallel_engine import compute_worker_budgets
    budgets = compute_worker_budgets(
        ram_gb=ram if ram > 0 else 16.0,
        vram_gb=vram,
        gpu_count=gpu_count,
        pressure_level=pressure_level,
        is_apple_silicon=(fam == "mac_apple_silicon"),
    )

    # Strategy summary (honest about T2V vs I2V vs FFmpeg)
    if has_reference_images and not is_ai_video:
        strategy = "image_first_edit_plus_ffmpeg_motion"
        note_fr = (
            "Images cohérentes via FLUX.2 Edit puis animation caméra FFmpeg "
            "(AUCUN moteur vidéo IA I2V actif — animation d'image fixe, pas de vidéo IA)."
        )
        note_en = (
            "Consistent stills via FLUX.2 Edit then FFmpeg camera motion "
            "(NO active I2V AI video engine — still-image animation, NOT AI video)."
        )
    elif has_reference_images and is_ai_video:
        strategy = "image_first_edit_plus_ai_i2v"
        note_fr = f"Images cohérentes via FLUX.2 Edit puis vraie vidéo IA via {chosen_video}."
        note_en = f"Consistent stills via FLUX.2 Edit then true AI video via {chosen_video}."
    elif is_ai_video:
        strategy = "ai_t2v_direct"
        note_fr = f"Vraie vidéo IA via {chosen_video} (mode {norm_mode.upper()})."
        note_en = f"True AI video via {chosen_video} ({norm_mode.upper()} mode)."
    else:
        strategy = "stills_plus_ffmpeg_motion"
        note_fr = "Animation caméra FFmpeg sur images/cartes (pas de vidéo IA)."
        note_en = "FFmpeg camera motion on stills/cards (NOT AI video)."

    # Live memory pressure / swap / disk snapshot & runtime encoder summary
    mem_snap: dict = {"level": pressure_level}
    try:
        from mmv.nexora import resources as nx_res
        mp = nx_res.memory_pressure() or {}
        mem_snap.update(mp)
    except Exception:                                         # noqa: BLE001
        pass
    swap_mb = float(mem_snap.get("swap_used_mb") or 0.0)
    disk_gb = float(prof.get("disk_free_gb") or 0.0)

    enc_summary: dict = {"preferred_h264": "libx264", "detection_note": "compiled_in_until_runtime_verified"}
    try:
        from .. import export as vy_export
        enc_info = vy_export.detect_hardware_encoders()
        enc_summary = {
            "preferred_h264": "libx264" if norm_mode == "cinema" else enc_info.get("preferred_h264", "libx264"),
            "detection_note": enc_info.get("detection_note", "compiled_in_until_runtime_verified"),
            "runtime_verified": enc_info.get("runtime_verified", {}),
        }
    except Exception:                                         # noqa: BLE001
        pass

    # Explicit native vs final resolution (never hide upscaling from the user!)
    native_w = int(img_plan.get("width") or 832)
    native_h = int(img_plan.get("height") or 480)
    if chosen_video == "fastmetal":
        try:
            from .fastmetal import SUPPORTED_MODELS, resolve_dimensions
            from .base import GenerationRequest
            mk = "fastmetal_1_3b" if (norm_priority == "speed" or norm_mode in ("express", "turbo")) and (0 < ram < 20.0) else "fastmetal_5b"
            native_w, native_h = resolve_dimensions(
                GenerationRequest(prompt="", aspect=aspect, mode=norm_mode, resolution="auto"),
                SUPPORTED_MODELS[mk], ram_gb=ram or 16.0, pressure_level=pressure_level,
            )
        except Exception:                                     # noqa: BLE001
            pass

    target_map = {"480p": (854, 480), "720p": (1280, 720), "full_hd": (1920, 1080), "1080p": (1920, 1080), "4k": (3840, 2160)}
    tw, th = target_map.get((target_resolution or "1080p").strip().lower(), (1920, 1080))
    if aspect == "9:16":
        tw, th = th, tw
    elif aspect == "1:1":
        tw = th = min(tw, th)
    elif aspect == "4:5":
        th = min(tw, th)
        tw = int(round(th * 4 / 5 / 2) * 2)
    is_upscaled = (tw * th) > (native_w * native_h)
    native_res_str = f"{native_w}×{native_h}"
    final_res_str = f"{tw}×{th}"
    res_note_fr = (
        f"Rendu natif {native_res_str} puis redimensionné en {final_res_str} à l'export."
        if is_upscaled else f"Rendu natif {native_res_str} (aucun agrandissement)."
    )
    res_note_en = (
        f"Native render {native_res_str}, then upscaled to {final_res_str} on export."
        if is_upscaled else f"Native render {native_res_str} (no upscaling)."
    )
    use_rife = chosen_video == "fastmetal" and norm_mode in ("express", "turbo", "auto") and norm_priority in ("speed", "balanced")
    batch_size = 1 if (0 < ram < 20.0) else (2 if ram < 36.0 else 4)
    cache_policy = "disk_prompt_cache_release_between_heavy" if (0 < ram < 20.0) else "resident_warm_cache"

    # Recommend chaptered DAG for ALL durations (5 s -> 1 h+)
    use_parallel_dag = True
    return {
        "brand": "VYROLA UNIVERSAL AI ENGINE",
        "mode": norm_mode,
        "priority": norm_priority,
        "hardware_tier": tier,
        "family": fam,
        "ram_gb": ram,
        "vram_gb": vram,
        "disk_free_gb": disk_gb,
        "memory_pressure": mem_snap,
        "swap_used_mb": swap_mb,
        "duration_seconds": float(duration_seconds or 0.0),
        "strategy": strategy,
        "video_engine": chosen_video,
        "video_selection": video_choice,
        "is_ai_video": is_ai_video,
        "video_kind_label_fr": "Vidéo IA" if is_ai_video else "Animation d'image fixe (FFmpeg)",
        "video_kind_label_en": "AI Video" if is_ai_video else "Still-image animation (FFmpeg)",
        "image_engine": img_plan.get("backend", "mflux"),
        "image_plan": img_plan,
        "native_resolution": native_res_str,
        "final_resolution": final_res_str,
        "native_size": [native_w, native_h],
        "final_size": [tw, th],
        "is_upscaled": is_upscaled,
        "resolution_note_fr": res_note_fr,
        "resolution_note_en": res_note_en,
        "interpolation": "rife_2x" if use_rife else "none",
        "encoder": enc_summary,
        "batch_size": batch_size,
        "cache_policy": cache_policy,
        "worker_budgets": budgets,
        "budgets": budgets,
        "use_parallel_dag": use_parallel_dag,
        "native_resolution_locked": norm_mode in ("premium", "cinema"),
        "requires_visual_inspection": bool(require_continuity or has_reference_images or norm_priority == "continuity"),
        "note_fr": note_fr,
        "note_en": note_en,
    }


def active_engine_progress() -> dict:
    """Return real-time live progress from whichever local engine is currently executing."""
    try:
        from .fastmetal import active_job
        job = active_job()
        if job:
            return job
    except Exception:                                         # noqa: BLE001
        pass
    return {"active": False, "state": "idle", "engine": "", "phase": "idle", "pct": None}
