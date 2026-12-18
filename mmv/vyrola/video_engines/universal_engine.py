"""VYROLA UNIVERSAL AI ENGINE — intelligent cross-platform video engine selector.

Unifies Option 1A (``FastMetal`` persistent worker w/ Lot A subprocess fallback +
``stable-diffusion.cpp`` ``FastWan 2.2 TI2V 5B`` true I2V) and Option 1B prep
(optional ``LightX2V`` NVIDIA CUDA backend) under one transparent selector.

Standing guarantees:
- Zero paid training, zero mandatory server, zero subscription, zero AI credits.
- Zero automatic heavy downloads: exact sizes are reported before any confirmation.
- Never pretends FastMetal MLX accepts reference images (T2V-only).
- Never presents FFmpeg camera motion as generative AI video.
- Never caps powerful machines to 16 GB Mac limits, never forces swap on 16 GB Macs.
"""
from __future__ import annotations

from typing import Any

ENGINE_BRAND = "VYROLA UNIVERSAL AI ENGINE"
ENGINE_VERSION = "1.0"
ENGINE_EDITION = "Option 1A + 1B-ready"

COMMERCIAL_CONSTRAINTS: dict[str, Any] = {
    "no_paid_training": True,
    "no_mandatory_server": True,
    "no_subscription": True,
    "no_ai_credits": True,
    "no_auto_download": True,
    "local_first": True,
    "main_branch_untouched": True,
}

VERIFIED_LICENSES: list[dict[str, Any]] = [
    {"component": "FastVideo / FastMetal-QAD (1.3B / 5B)", "license": "Apache-2.0", "commercial_ok": True, "role": "Mac MLX T2V"},
    {"component": "TAEHV / taew2_2 / rife-mlx", "license": "MIT", "commercial_ok": True, "role": "Fast VAE decode & 2x interpolation"},
    {"component": "stable-diffusion.cpp & ggml", "license": "MIT", "commercial_ok": True, "role": "Cross-platform C/C++ runtime (Metal/CUDA/Vulkan/CPU)"},
    {"component": "FastWan 2.2 TI2V-5B (GGUF)", "license": "Apache-2.0", "commercial_ok": True, "role": "Distilled 4-step T2V + true I2V"},
    {"component": "Wan 2.2 TI2V-5B & A14B / wan2.2_vae", "license": "Apache-2.0", "commercial_ok": True, "role": "Base weights & 16x16x4 VAE"},
    {"component": "umT5-XXL GGUF (city96 / google/umt5-xxl)", "license": "Apache-2.0", "commercial_ok": True, "role": "Multilingual text encoder"},
    {"component": "ModelTC/LightX2V (optionnel 1B)", "license": "Apache-2.0", "commercial_ok": True, "role": "Optional NVIDIA CUDA accelerator"},
    {"component": "FLUX.2-klein-4B & mflux", "license": "Apache-2.0 / MIT", "commercial_ok": True, "role": "Reference keyframes & FLUX.2 EDIT"},
    {"component": "LTX-2 / 2.5 (externe optionnel)", "license": "LTX-2 Community (< $10M ARR)", "commercial_ok": "conditional", "role": "External optional (gated)"},
    {"component": "HunyuanVideo 1.5 (EXCLU)", "license": "Tencent Community (excludes EU/UK/KR)", "commercial_ok": False, "role": "Blocked — not usable in EU"},
    {"component": "Kandinsky 6.0 (EXCLU)", "license": "Excluded per project policy", "commercial_ok": False, "role": "Blocked"},
]


def _order_for_machine(
    *,
    family: str,
    mode: str,
    priority: str,
    require_i2v: bool,
    ram_gb: float,
    vram_gb: float,
) -> list[str]:
    m = (mode or "auto").strip().lower()
    if m == "express":
        if require_i2v:
            return ["ffmpeg_motion", "sd_cpp", "mlx_video", "phosphene"]
        return ["ffmpeg_motion", "fastmetal", "lightx2v", "sd_cpp", "fastwan"]

    if family == "mac_apple_silicon":
        if ram_gb and ram_gb < 15.0:
            return ["ffmpeg_motion"]
        if require_i2v or priority == "continuity":
            # FastMetal MLX is strictly T2V-only — never pick it for I2V continuity!
            return ["sd_cpp", "mlx_video", "phosphene", "ffmpeg_motion"]
        if m == "cinema" and ram_gb >= 36.0:
            return ["fastmetal", "sd_cpp", "phosphene", "ffmpeg_motion"]
        return ["fastmetal", "sd_cpp", "mlx_video", "phosphene", "ffmpeg_motion"]

    if family in ("windows_nvidia", "workstation", "linux_nvidia"):
        if vram_gb and vram_gb < 6.0:
            return ["wangp", "ffmpeg_motion"]
        if vram_gb >= 12.0 or vram_gb == 0.0:
            return ["lightx2v", "sd_cpp", "fastwan", "wangp", "ffmpeg_motion"]
        # 6–8 GB VRAM: quantized GGUF via sd_cpp + offload, or WanGP.
        return ["sd_cpp", "wangp", "ffmpeg_motion"]

    if family in ("windows_amd", "windows_intel", "linux_amd"):
        return ["sd_cpp", "wangp", "ffmpeg_motion"]

    return ["ffmpeg_motion"]


def select_universal_engine(
    *,
    profile: dict[str, Any] | None = None,
    statuses_list: list[dict[str, Any]] | None = None,
    mode: str = "auto",
    priority: str = "balanced",
    require_i2v: bool = False,
    has_reference_images: bool = False,
    duration_seconds: float = 5.0,
    scene_count: int = 1,
    pressure_level: str = "normal",
    prefer_lota_fallback: bool = False,
) -> dict[str, Any]:
    """Choose the best real, verified engine for the current computer and workload."""
    from . import _is_engine_usable, classify_hardware_tier, detect_all, machine_profile

    prof = profile or machine_profile()
    family = str(prof.get("family") or "unknown")
    ram_gb = float(prof.get("ram_gb") or 0.0)
    gpu = prof.get("gpu") if isinstance(prof.get("gpu"), dict) else {}
    vram_gb = float(gpu.get("nvidia_vram_gb") or gpu.get("amd_vram_gb") or 0.0)
    norm_mode = (mode or "auto").strip().lower()
    norm_prio = (priority or "balanced").strip().lower()
    need_i2v = bool(require_i2v or (norm_prio == "continuity" and (has_reference_images or scene_count >= 2)))

    snap = statuses_list if statuses_list is not None else detect_all()
    statuses = {str(s["name"]): s for s in snap}

    order = _order_for_machine(
        family=family, mode=norm_mode, priority=norm_prio,
        require_i2v=need_i2v, ram_gb=ram_gb, vram_gb=vram_gb,
    )

    chosen = ""
    skipped: list[dict[str, str]] = []
    for name in order:
        st = statuses.get(name) or {}
        if _is_engine_usable(name, st, require_i2v=need_i2v, ram_gb=ram_gb, vram_gb=vram_gb, family=family):
            chosen = name
            break
        skipped.append({"engine": name, "status": str(st.get("status") or "missing"),
                        "reason": str(st.get("detail_en") or "not installed or incompatible")})

    if not chosen:
        chosen = "ffmpeg_motion"

    engine_options: dict[str, Any] = {}
    if norm_prio != "balanced":
        engine_options["priority"] = norm_prio
    if chosen == "fastmetal" and prefer_lota_fallback:
        engine_options["use_worker"] = False
    elif chosen == "fastmetal":
        engine_options["use_worker"] = True

    is_ai = chosen != "ffmpeg_motion"
    supports_i2v = chosen in ("sd_cpp", "lightx2v", "mlx_video", "fastwan", "phosphene", "wangp")

    if chosen == "fastmetal":
        exec_lbl = "sous-processus Lot A (repli)" if prefer_lota_fallback else "worker persistant + repli automatique Lot A"
        reason_fr = f"FastMetal-QAD MLX sélectionné ({exec_lbl}) — le plus rapide sur Apple Silicon pour la vidéo IA texte-vers-vidéo."
        reason_en = f"FastMetal-QAD MLX selected ({'Lot A subprocess fallback' if prefer_lota_fallback else 'persistent worker + Lot A auto-fallback'}) for Apple Silicon T2V."
    elif chosen == "sd_cpp":
        reason_fr = (
            "stable-diffusion.cpp (FastWan 2.2 TI2V-5B) sélectionné pour un véritable Image-vers-Vidéo ancré sur vos images de référence FLUX.2."
            if need_i2v else
            "stable-diffusion.cpp (FastWan 2.2 TI2V-5B, MIT/Apache-2.0) sélectionné comme moteur vidéo IA local multi-plateforme."
        )
        reason_en = (
            "stable-diffusion.cpp (FastWan 2.2 TI2V-5B) selected for true Image-to-Video anchored to your FLUX.2 reference frames."
            if need_i2v else
            "stable-diffusion.cpp (FastWan 2.2 TI2V-5B, MIT/Apache-2.0) selected as cross-platform local AI video engine."
        )
    elif chosen == "lightx2v":
        reason_fr = "LightX2V (Apache-2.0, Option 1B) sélectionné pour tirer parti de votre GPU NVIDIA CUDA."
        reason_en = "LightX2V (Apache-2.0, Option 1B) selected to accelerate on your NVIDIA CUDA GPU."
    elif chosen == "ffmpeg_motion" and need_i2v:
        reason_fr = (
            "Aucun moteur IA Image-vers-Vidéo (I2V) validé n'est encore installé (ex. stable-diffusion.cpp + FastWan 2.2 TI2V-5B). "
            "Repli honnête sur l'animation caméra FFmpeg (conserve 100 % des images de référence, PAS de vidéo IA générative)."
        )
        reason_en = (
            "No true Image-to-Video AI engine is installed yet (e.g. stable-diffusion.cpp + FastWan 2.2 TI2V-5B). "
            "Honest fallback to FFmpeg camera animation (preserves reference pixels 100%, NOT generative AI video)."
        )
    elif chosen == "ffmpeg_motion":
        reason_fr = "Animation caméra FFmpeg (PAS de vidéo IA générative) — aucun moteur vidéo IA compatible n'est prêt ou le mode Express/matériel l'impose."
        reason_en = "FFmpeg camera animation (NOT generative AI video) — no compatible local AI video engine is ready or Express/hardware limits apply."
    else:
        reason_fr = f"Moteur local {chosen} sélectionné selon votre matériel ({family})."
        reason_en = f"Local engine {chosen} selected for your hardware ({family})."

    # Build a crisp fallback chain starting after chosen.
    fb_chain = [n for n in order if n != chosen]
    if chosen == "fastmetal" and not prefer_lota_fallback:
        fb_chain = ["fastmetal_lota"] + fb_chain

    return {
        "brand": ENGINE_BRAND,
        "version": ENGINE_VERSION,
        "edition": ENGINE_EDITION,
        "hardware_tier": classify_hardware_tier(prof),
        "family": family,
        "ram_gb": ram_gb,
        "vram_gb": vram_gb,
        "mode": norm_mode,
        "priority": norm_prio,
        "require_i2v": need_i2v,
        "pressure_level": pressure_level,
        "duration_seconds": float(duration_seconds or 0.0),
        "scene_count": int(scene_count or 1),
        "chosen_engine": chosen,
        "engine_options": engine_options,
        "fallback_chain": fb_chain,
        "lota_fallback_available": family == "mac_apple_silicon",
        "is_ai_video": is_ai,
        "supports_true_i2v": supports_i2v,
        "video_kind_label_fr": "Vidéo IA" if is_ai else "Animation caméra FFmpeg (PAS vidéo IA)",
        "video_kind_label_en": "AI Video" if is_ai else "FFmpeg camera animation (NOT AI video)",
        "reason_fr": reason_fr,
        "reason_en": reason_en,
        "skipped": skipped,
        "commercial_constraints": dict(COMMERCIAL_CONSTRAINTS),
    }


def universal_engine_overview(*, profile: dict[str, Any] | None = None,
                              statuses_list: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Full VYROLA UNIVERSAL AI ENGINE overview: selection, backends, asset reuse, exact sizes & licenses."""
    from . import detect_all, machine_profile
    from . import sd_cpp, lightx2v

    prof = profile or machine_profile()
    snap = statuses_list if statuses_list is not None else detect_all()
    cli = sd_cpp.find_sd_cli()
    sd_assets = sd_cpp.scan_local_assets()
    sd_backends = sd_cpp.detect_backends(cli, profile=prof)
    sd_plan_q5 = sd_cpp.compute_download_plan(sd_assets, t5_quant="Q5_K_M", has_binary=bool(cli))
    sd_plan_q4 = sd_cpp.compute_download_plan(sd_assets, t5_quant="Q4_K_M", has_binary=bool(cli))

    reused: list[dict[str, Any]] = []
    try:
        from ..magic_image_engine import find_local_flux2_model
        f2 = find_local_flux2_model("flux2_klein_4b")
        if f2.get("found"):
            reused.append({"component": "FLUX.2-klein-4B (mflux)", "path": f2["path"], "role": "reference_keyframes_and_edit"})
    except Exception:                                         # noqa: BLE001
        pass
    try:
        from .fastmetal import scan_local_models
        for m in scan_local_models():
            if m.get("valid"):
                reused.append({"component": m["name"], "path": m["path"], "role": "mac_mlx_t2v"})
    except Exception:                                         # noqa: BLE001
        pass
    for note in sd_assets.get("reusable_notes") or []:
        reused.append({"component": "sd_cpp_reusable", "note": note, "role": "cross_platform_i2v"})

    t2v_pick = select_universal_engine(profile=prof, statuses_list=snap, require_i2v=False)
    i2v_pick = select_universal_engine(profile=prof, statuses_list=snap, require_i2v=True, has_reference_images=True)

    return {
        "brand": ENGINE_BRAND,
        "version": ENGINE_VERSION,
        "edition": ENGINE_EDITION,
        "machine": prof,
        "selection_t2v": t2v_pick,
        "selection_i2v": i2v_pick,
        "engines": snap,
        "backends_summary": sd_backends,
        "sd_cpp_assets": sd_assets,
        "sd_cpp_download_plan_recommended_q5": sd_plan_q5,
        "sd_cpp_download_plan_compact_q4": sd_plan_q4,
        "lightx2v_option_1b": {
            "status": lightx2v.LightX2VEngine().detect().as_dict(),
            "optional": True,
            "mandatory": False,
            "install": lightx2v.LightX2VEngine().install_instructions(),
        },
        "reused_assets": reused,
        "licenses": list(VERIFIED_LICENSES),
        "commercial_constraints": dict(COMMERCIAL_CONSTRAINTS),
    }
