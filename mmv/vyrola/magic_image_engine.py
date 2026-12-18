"""MAGIC IMAGE ENGINE — adaptive optimization layer over local image generators.

Wraps ``mflux`` (via the persistent ``mflux_worker.py`` IPC daemon or CLI fallback)
and optional ``stable-diffusion.cpp`` (``sd-cli``, MIT) for Windows/Linux/AMD/NVIDIA.

Sub-systems:
- **MAGIC GPU** : selects ``compute_precision="float16"`` on Apple M1/M2 (matching
  the user's real M2 baseline — *not* counted as an extra gain!) and keeps native
  ``bf16`` without unnecessary quantization on M3/M4/M5 workstations (>= 24 GB)
  or high-VRAM NVIDIA/AMD GPUs.
- **MAGIC SMART RAM** : enforces mutual exclusion with heavy video engines,
  configures MLX memory/cache budgets from ``resources.memory_pressure()``, and
  keeps ``--small-text-encoder`` strictly opt-in & decoupled from ``low_ram``.
- **MAGIC PROMPT CACHE** : content-addressed disk/RAM reuse of prompt embeddings
  plus optional Qwen3-4B early-exit after layer 27.
- **MAGIC REFERENCE CACHE** : deterministic aspect-preserving reference scaling,
  cached VAE reference latents, and **experimental** ``Flux2KVCache`` (OFF by
  default until validated on real Mac M2 hardware).
- **MAGIC PERSISTENT ENGINE** : keeps one loaded FLUX.2-klein-4B instance alive
  across T2I, img2img, and Edit calls with automatic idle unload.
- **MAGIC TOKEN OPTIMIZER** : adapts ``max_sequence_length`` only in fast modes
  when explicitly opted in; ``PREMIUM`` and ``CINEMA`` always keep 512 tokens.
- **MAGIC SMART BATCH** : orders storyboard image tasks into T2I -> Edit (grouped
  by reference SHA-256) -> img2img to maximize cache hits and avoid reloads.
- **MAGIC QUALITY** : **never** downscales native resolution in ``PREMIUM`` or
  ``CINEMA``. Adaptive downscaling is restricted to ``EXPRESS``, ``TURBO``, and
  ``AUTO`` on compact/pressured hardware.
- **MAGIC FAST DECODER** : uses ``black-forest-labs/FLUX.2-small-decoder``
  (Apache-2.0, if cached locally) and optional ``mlx-taef`` TAEF2 (MIT) live previews.

Honesty rule:
- Experimental flags (``use_kv_cache``, ``reuse_kv_cache``, ``experimental_compile``,
  ``max_sequence_length < 512``) are labeled ``experimental`` and never presented
  as validated until measured on the user's real hardware.
- Zero automatic model downloads (``HF_HUB_OFFLINE=1`` by default).
"""
from __future__ import annotations

import atexit
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from . import image_gen
from .cache import MagicCache, cache_key

# Aspect -> canonical native 1K-class target (all multiples of 16)
NATIVE_TARGETS: dict[str, tuple[int, int]] = {
    "16:9": (1024, 576),
    "9:16": (576, 1024),
    "1:1": (1024, 1024),
    "4:5": (768, 960),
    "4:3": (896, 672),
    "21:9": (1152, 496),
}

# Scale factors restricted strictly to non-premium modes (1.0 == full native).
MODE_SCALE_COMPACT: dict[str, float] = {
    "express": 0.625,   # 1024x576 -> 640x368
    "turbo": 0.75,      # 1024x576 -> 768x432
    "auto": 0.8125,     # 1024x576 -> 832x464 (or 480)
    "premium": 1.0,     # NEVER downscaled
    "cinema": 1.0,      # NEVER downscaled
}

MODE_SCALE_HIGH: dict[str, float] = {
    "express": 0.75,
    "turbo": 0.875,
    "auto": 1.0,
    "premium": 1.0,
    "cinema": 1.0,
}

# Reference max area (pixels) — FLUX.2 edit keeps ref aspect ratio independent of output.
REF_AREA_BY_MODE: dict[str, int] = {
    "express": 640 * 368,    # ~920 tokens
    "turbo": 768 * 432,      # ~1296 tokens
    "auto": 768 * 432,       # ~1296 tokens (1024x576 = 589824 on >=24 GB)
    "premium": 1024 * 1024,  # FULL upstream MAX_REFERENCE_AREA (no downscale)
    "cinema": 1024 * 1024,   # FULL upstream MAX_REFERENCE_AREA (no downscale)
}


def _snap16(val: float) -> int:
    return max(256, int(round(float(val) / 16.0)) * 16)


def detect_apple_chip_gen() -> str:
    """Return lowercase Apple Silicon family hint (``m1``..``m6`` or ``""``)."""
    if sys.platform != "darwin" or platform.machine() not in ("arm64", "aarch64"):
        return ""
    try:
        brand = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True, timeout=3).lower()
    except (OSError, subprocess.SubprocessError):
        return ""
    for gen in ("m6", "m5", "m4", "m3", "m2", "m1"):
        if f"apple {gen}" in brand:
            return gen
    return "apple_silicon"


def detect_apple_chip_brand() -> str:
    if sys.platform != "darwin" or platform.machine() not in ("arm64", "aarch64"):
        return ""
    try:
        return subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True, timeout=3).strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _is_m1_or_m2(chip_gen: str) -> bool:
    return chip_gen in ("m1", "m2")


def _hf_repo_cached(repo_id: str) -> bool:
    """Read-only check whether a Hugging Face repo appears cached locally."""
    slug = "models--" + repo_id.replace("/", "--")
    roots = [
        os.environ.get("HF_HUB_CACHE", "").strip(),
        str(Path(os.environ.get("HF_HOME", str(Path.home() / ".cache" / "huggingface"))).expanduser() / "hub"),
        os.environ.get("MFLUX_MODELS_DIR", "").strip(),
        str(Path.home() / "AI-ENGINES" / "models" / "mflux"),
        str(Path.home() / "vyrola-engines" / "models" / "mflux"),
    ]
    for root in roots:
        if not root:
            continue
        p = Path(root).expanduser()
        if (p / slug / "snapshots").is_dir() and any((p / slug / "snapshots").iterdir()):
            return True
        if (p / repo_id.split("/")[-1]).is_dir() and any((p / repo_id.split("/")[-1]).iterdir()):
            return True
    return False


_LOCAL_MFLUX_SLUGS: dict[str, tuple[str, ...]] = {
    "flux2_klein_4b": (
        "FLUX.2-klein-4B-mflux-4bit",
        "FLUX.2-klein-4B-mflux-8bit",
        "FLUX.2-klein-4B-mflux",
        "FLUX.2-klein-4B",
    ),
    "z_image_turbo": (
        "Z-Image-Turbo-mflux-4bit",
        "Z-Image-Turbo-mflux-8bit",
        "Z-Image-Turbo",
    ),
}


def find_local_flux2_model(
    model_id: str = "flux2_klein_4b",
    *,
    extra_dirs: list[str | Path] | None = None,
) -> dict[str, Any]:
    """Locate a pre-downloaded / pre-quantized local MFLUX checkpoint without downloading.

    Explicitly prioritizes ``~/AI-ENGINES/models/mflux/FLUX.2-klein-4B-mflux-4bit``
    (plus ``VYROLA_MFLUX_MODEL_PATH``, ``MFLUX_MODELS_DIR``, ``~/vyrola-engines/models/mflux``).
    Detects pre-quantized directories so callers pass ``quantize=None`` and avoid
    re-quantizing already 4-bit / 8-bit weights at load time.
    """
    explicit = os.environ.get("VYROLA_MFLUX_MODEL_PATH", "").strip()
    candidates: list[Path] = []
    if explicit and model_id == "flux2_klein_4b":
        candidates.append(Path(explicit).expanduser())
    roots = [
        Path(d).expanduser() for d in (extra_dirs or []) if str(d).strip()
    ] + [
        Path(os.environ["MFLUX_MODELS_DIR"]).expanduser() for _ in [0] if os.environ.get("MFLUX_MODELS_DIR", "").strip()
    ] + [
        Path.home() / "AI-ENGINES" / "models" / "mflux",
        Path.home() / "vyrola-engines" / "models" / "mflux",
        Path.home() / "AI-ENGINES" / "models",
    ]
    slugs = _LOCAL_MFLUX_SLUGS.get(model_id, ())
    for r in roots:
        if r.is_dir() and r.name in slugs:
            candidates.append(r)
        for s in slugs:
            candidates.append(r / s)

    seen: set[str] = set()
    for cand in candidates:
        key = str(cand)
        if key in seen:
            continue
        seen.add(key)
        if not cand.is_dir():
            continue
        entries = list(cand.iterdir())
        if not entries:
            continue
        low = cand.name.lower()
        prequant_bits: int | None = None
        if "4bit" in low or "q4" in low or "-4b-" in low and "mflux" in low and "4" in low:
            prequant_bits = 4
        elif "8bit" in low or "q8" in low:
            prequant_bits = 8
        elif "6bit" in low or "q6" in low:
            prequant_bits = 6
        # Also inspect saved mflux config.json if present for quantization_level.
        cfg_file = cand / "config.json"
        if prequant_bits is None and cfg_file.is_file():
            try:
                cfg = json.loads(cfg_file.read_text(encoding="utf-8", errors="ignore"))
                ql = cfg.get("quantization_level") or cfg.get("quantize")
                if ql in (3, 4, 5, 6, 8):
                    prequant_bits = int(ql)
            except (OSError, ValueError):
                pass
        return {
            "found": True,
            "model_id": model_id,
            "path": str(cand),
            "name": cand.name,
            "is_prequantized": prequant_bits is not None,
            "prequant_bits": prequant_bits,
            "skip_requantize": prequant_bits is not None,
        }
    return {
        "found": False,
        "model_id": model_id,
        "path": "",
        "name": "",
        "is_prequantized": False,
        "prequant_bits": None,
        "skip_requantize": False,
    }


def detect_sd_cpp() -> dict[str, Any]:
    """Detect optional ``stable-diffusion.cpp`` CLI (``sd-cli`` / ``sd`` — MIT)."""
    exe = None
    for name in ("sd-cli", "sd-cli.exe", "sd"):
        exe = shutil.which(name)
        if exe:
            break
    if not exe:
        for base in (
            Path.home() / "AI-ENGINES" / "stable-diffusion.cpp" / "build" / "bin",
            Path.home() / "vyrola-engines" / "sd.cpp",
            Path.home() / ".local" / "bin",
        ):
            for name in ("sd-cli", "sd-cli.exe"):
                cand = base / name
                if cand.is_file():
                    exe = str(cand)
                    break
            if exe:
                break
    return {
        "id": "sd_cpp",
        "label": "stable-diffusion.cpp (sd-cli)",
        "installed": bool(exe),
        "binary": exe or "",
        "status": "installed_untested" if exe else "not_installed",
        "license": "MIT (code); requires Apache-2.0 FLUX.2-klein-4B GGUF/safetensors weights",
        "detail_fr": (
            f"sd-cli détecté ({exe}) — recommandé Windows/Linux NVIDIA/AMD/CPU (mflux reste prioritaire sur Mac)."
            if exe else "sd-cli (stable-diffusion.cpp, MIT) non installé."
        ),
        "detail_en": (
            f"sd-cli detected ({exe}) — recommended on Windows/Linux NVIDIA/AMD/CPU (mflux remains preferred on Mac)."
            if exe else "sd-cli (stable-diffusion.cpp, MIT) not installed."
        ),
    }


def plan_image_run(
    *,
    mode: str = "auto",
    aspect: str = "16:9",
    width: int = 0,
    height: int = 0,
    model_id: str = "flux2_klein_4b",
    has_reference: bool = False,
    continuity_strength: str = "edit",
    ram_gb: float = 16.0,
    vram_gb: float = 0.0,
    pressure_level: str = "normal",
    platform_name: str = "",
    chip_gen: str = "",
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute a transparent, hardware-aware MAGIC IMAGE ENGINE execution plan.

    Invariants:
    - ``PREMIUM`` and ``CINEMA`` **never** reduce target resolution, reference
      resolution, or ``max_sequence_length``.
    - ``use_kv_cache`` (``Flux2KVCache``) is **always** ``False`` by default
      and only enabled when explicitly requested via ``options["use_kv_cache"]=True``.
    - ``small_text_encoder`` is strictly opt-in (never silently triggered by ``low_ram``).
    - High-end machines (>= 24 GB unified M3+ or >= 16 GB VRAM) are never capped
      to Mac M2 16 GB quantization or resolution.
    """
    opts = dict(options or {})
    m = (mode or "auto").strip().lower()
    if m not in MODE_SCALE_COMPACT:
        m = "auto"
    plat = (platform_name or ("mac_apple_silicon" if sys.platform == "darwin" and platform.machine() == "arm64" else sys.platform)).lower()
    is_mac = "mac" in plat or "darwin" in plat
    gen = (chip_gen or (detect_apple_chip_gen() if is_mac else "")).lower()
    is_compact = 0 < float(ram_gb or 0) < 22.0
    is_high_mac = is_mac and float(ram_gb or 0) >= 24.0
    is_high_gpu = (not is_mac) and float(vram_gb or 0) >= 16.0
    is_m12 = _is_m1_or_m2(gen)

    base_w, base_h = NATIVE_TARGETS.get(aspect, (1024, 576))
    if width > 0 and height > 0:
        base_w, base_h = _snap16(width), _snap16(height)

    scale_table = MODE_SCALE_HIGH if (is_high_mac or is_high_gpu) else MODE_SCALE_COMPACT
    scale = scale_table[m]
    notes_fr: list[str] = []
    notes_en: list[str] = []

    if m in ("premium", "cinema"):
        scale = 1.0
    elif pressure_level == "critical" and is_compact and m == "auto":
        scale = min(scale, 0.75)
        notes_fr.append("Pression mémoire critique : résolution native adaptée à 75 % en mode AUTO (upscale à l'export).")
        notes_en.append("Critical memory pressure: native resolution scaled to 75% in AUTO mode (upscaled at export).")
    elif opts.get("force_native_resolution"):
        scale = 1.0

    gen_w, gen_h = _snap16(base_w * scale), _snap16(base_h * scale)
    needs_upscale = (gen_w < base_w) or (gen_h < base_h)

    # MAGIC GPU precision & quantization (do NOT throttle >= 24 GB M3+ Macs!)
    if is_mac and is_m12:
        compute_precision = "float16"
        notes_fr.append("Attention/FFN en float16 (flux résiduel BF16) sur Apple M1/M2 — conforme à votre référence M2 (pas compté comme nouveau gain).")
        notes_en.append("Attention/FFN in float16 (BF16 residual) on Apple M1/M2 — matches your M2 baseline (not counted as a new gain).")
    elif is_mac:
        compute_precision = "bfloat16"
    else:
        compute_precision = "bfloat16"

    if "quantize" in opts and opts["quantize"] is not None:
        quantize = opts["quantize"]
    elif is_high_mac and float(ram_gb) >= 32.0 and not is_m12:
        quantize = None   # native bf16 (avoids dequant overhead on M3+/M4/M5 >= 32 GB)
    elif is_high_mac and m in ("premium", "cinema"):
        quantize = 8
    elif is_compact:
        quantize = 4
    else:
        quantize = 8

    # Steps
    spec = image_gen.IMAGE_MODELS.get(model_id, image_gen.IMAGE_MODELS["flux2_klein_4b"])
    steps = int(opts.get("steps") or spec["default_steps"])

    # Continuity method: img2img (light polish, fewer steps, no doubled ref tokens) vs FLUX.2 Edit
    edit_mode = "none"
    image_strength = None
    ref_max_area = REF_AREA_BY_MODE[m]
    if is_high_mac and m == "auto":
        ref_max_area = 1024 * 1024
    if has_reference:
        if continuity_strength == "subtle_img2img":
            edit_mode = "img2img"
            image_strength = float(opts.get("image_strength", 0.55))
        elif spec.get("supports_edit"):
            edit_mode = "flux2_edit"
        else:
            edit_mode = "img2img"
            image_strength = float(opts.get("image_strength", 0.65))
    if m in ("premium", "cinema"):
        ref_max_area = 1024 * 1024
    elif opts.get("ref_max_area"):
        ref_max_area = int(opts["ref_max_area"])

    # MAGIC TOKEN OPTIMIZER (keep 512 in PREMIUM/CINEMA; only trim when explicitly allowed)
    if m in ("premium", "cinema"):
        max_seq_len = 512
    elif opts.get("max_sequence_length"):
        max_seq_len = max(64, min(512, int(opts["max_sequence_length"])))
    else:
        max_seq_len = 512   # Safe default until A/B fidelity verified on real Mac M2

    # Early-exit Qwen3-4B after layer 27 (opt-in / verifiable; mathematically identical for layers 9,18,27)
    early_exit = bool(opts.get("early_exit_text_encoder", False))

    # Experimental Flux2KVCache — STRICTLY OFF BY DEFAULT
    use_kv_cache = bool(opts.get("use_kv_cache", False)) and (edit_mode == "flux2_edit")
    reuse_kv_cache = bool(opts.get("reuse_kv_cache", False)) and use_kv_cache
    if use_kv_cache:
        notes_fr.append("Mode expérimental : Flux2KVCache activé (vérification visuelle requise sur FLUX.2-klein-4B).")
        notes_en.append("Experimental mode: Flux2KVCache enabled (visual verification required on FLUX.2-klein-4B).")

    # MAGIC FAST DECODER (only if cached locally or allow_download=True)
    small_decoder_cached = _hf_repo_cached("black-forest-labs/FLUX.2-small-decoder")
    want_small_decoder = opts.get("small_decoder")
    small_decoder = bool(want_small_decoder) if want_small_decoder is not None else (
        model_id == "flux2_klein_4b" and small_decoder_cached and m in ("express", "turbo", "auto")
    )

    # Small text encoder: strictly opt-in AND never silently turned on by low_ram
    small_text_encoder = bool(opts.get("small_text_encoder", False))
    low_ram = bool(opts.get("low_ram", is_compact and pressure_level == "critical"))

    # Token estimate (patch 16x16)
    img_tokens = (gen_w // 16) * (gen_h // 16)
    ref_tokens = 0
    if edit_mode == "flux2_edit":
        ref_scale = min(1.0, math.sqrt(ref_max_area / max(1, base_w * base_h)))
        rw, rh = _snap16(base_w * ref_scale), _snap16(base_h * ref_scale)
        ref_tokens = (rw // 16) * (rh // 16)
    kv_est_mb = round(ref_tokens * 25 * 2 * 3072 * 2 / (1024 ** 2), 1)
    max_ref_kv_mb = 512.0 if is_compact else (2048.0 if float(ram_gb or 0) >= 32.0 else 1024.0)

    backend = "mflux" if is_mac else "sd_cpp"
    if opts.get("backend") in ("mflux", "sd_cpp", "comfyui"):
        backend = str(opts["backend"])

    local_ckpt = find_local_flux2_model(model_id) if backend == "mflux" else {"found": False, "path": "", "is_prequantized": False, "prequant_bits": None, "skip_requantize": False}
    local_model_path = str(opts.get("model_path") or local_ckpt.get("path") or "").strip()
    is_prequantized = bool(local_ckpt.get("is_prequantized")) and (local_model_path == local_ckpt.get("path"))
    effective_quantize = None if is_prequantized else quantize
    if local_ckpt.get("found") and is_prequantized:
        notes_fr.append(f"Modèle préquantifié local détecté et réutilisé sans requantification : {local_ckpt['path']} ({local_ckpt['prequant_bits']}-bit).")
        notes_en.append(f"Local pre-quantized checkpoint reused without re-quantization: {local_ckpt['path']} ({local_ckpt['prequant_bits']}-bit).")

    return {
        "backend": backend,
        "model_id": model_id,
        "model_path": local_model_path,
        "local_model_path": local_model_path,
        "local_model_found": bool(local_model_path and Path(local_model_path).is_dir()),
        "is_prequantized": is_prequantized,
        "prequant_bits": local_ckpt.get("prequant_bits") if is_prequantized else None,
        "skip_requantize": is_prequantized,
        "effective_quantize": effective_quantize,
        "mflux_024_row_strip_vae": backend == "mflux",
        "mode": m,
        "aspect": aspect,
        "target_width": base_w,
        "target_height": base_h,
        "width": gen_w,
        "height": gen_h,
        "scale": scale,
        "needs_upscale": needs_upscale,
        "steps": steps,
        "quantize": quantize,
        "compute_precision": compute_precision,
        "edit_mode": edit_mode,
        "image_strength": image_strength,
        "ref_max_area": ref_max_area,
        "max_sequence_length": max_seq_len,
        "early_exit_text_encoder": early_exit,
        "use_kv_cache": use_kv_cache,
        "reuse_kv_cache": reuse_kv_cache,
        "kv_cache_experimental": True,
        "kv_cache_est_mb": kv_est_mb,
        "max_ref_kv_mb": max_ref_kv_mb,
        "small_decoder": small_decoder,
        "small_decoder_cached": small_decoder_cached,
        "small_text_encoder": small_text_encoder,
        "low_ram": low_ram,
        "persistent_worker": bool(opts.get("persistent_worker", True)) and backend == "mflux",
        "experimental_compile": opts.get("experimental_compile", None),
        "live_preview": bool(opts.get("live_preview", True)) and backend == "mflux",
        "memory_limit_mb": int(float(ram_gb) * 1024 * 0.72) if is_compact else None,
        "cache_limit_mb": 1024 if is_compact else (4096 if float(ram_gb or 0) >= 32.0 else 2048),
        "tokens": {
            "image": img_tokens,
            "reference": ref_tokens,
            "text": max_seq_len,
            "total": img_tokens + ref_tokens + max_seq_len,
        },
        "preserves_native_quality": (gen_w == base_w and gen_h == base_h and ref_max_area >= base_w * base_h and max_seq_len == 512 and not small_text_encoder and not use_kv_cache),
        "hardware": {
            "platform": plat, "chip_gen": gen, "ram_gb": float(ram_gb or 0),
            "vram_gb": float(vram_gb or 0), "pressure_level": pressure_level,
        },
        "notes_fr": notes_fr,
        "notes_en": notes_en,
    }


def prepare_reference_copy(
    source_path: str | Path,
    cache_root: str | Path,
    *,
    max_area: int = 1024 * 1024,
) -> dict[str, Any]:
    """Return an aspect-preserving, 16-aligned cached copy if larger than ``max_area``.

    Never alters the user's original reference image.
    """
    from PIL import Image
    src = Path(source_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Reference image not found: {src}")
    sha = hashlib.sha256(src.read_bytes()).hexdigest()[:24]
    with Image.open(src) as im:
        w, h = im.size
        area = w * h
        if area <= max_area and w % 16 == 0 and h % 16 == 0:
            return {"path": str(src), "width": w, "height": h, "scaled": False, "sha256": sha}
        scale = min(1.0, math.sqrt(max_area / max(1, area)))
        tw = max(16, int(round(w * scale)) - (int(round(w * scale)) % 16))
        th = max(16, int(round(h * scale)) - (int(round(h * scale)) % 16))
        out_dir = Path(cache_root) / "vyrola" / "cache" / "ref_scaled"
        out_dir.mkdir(parents=True, exist_ok=True)
        dst = out_dir / f"ref_{sha}_{tw}x{th}.png"
        if not dst.is_file():
            resized = im.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
            resized.save(dst, format="PNG")
        return {"path": str(dst), "width": tw, "height": th, "scaled": True, "sha256": sha, "orig_size": [w, h]}


def _upscale_image_clean(src_path: str | Path, dst_path: str | Path, width: int, height: int) -> None:
    """Crisp Lanczos upscale + very subtle unsharp mask (never degrades PREMIUM/CINEMA)."""
    from PIL import Image, ImageFilter
    with Image.open(src_path) as im:
        if im.size == (width, height):
            if Path(src_path).resolve() != Path(dst_path).resolve():
                shutil.copyfile(src_path, dst_path)
            return
        up = im.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)
        up = up.filter(ImageFilter.UnsharpMask(radius=0.8, percent=45, threshold=3))
        up.save(dst_path)


def plan_smart_batch(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order image tasks for maximum cache locality (MAGIC SMART BATCH).

    Phases:
    1. Independent T2I generations (no reference) — also produces scene anchors first.
    2. FLUX.2 Edit generations — grouped by ``reference_key`` / path so cached
       reference latents and (when enabled) ``Flux2KVCache`` stay hot across scenes.
    3. ``img2img`` refinements — ordered by reference path then scene index.

    Original ``scene_index`` / ``task_id`` are preserved untouched.
    """
    t2i: list[dict[str, Any]] = []
    edits: list[dict[str, Any]] = []
    i2i: list[dict[str, Any]] = []
    for idx, task in enumerate(tasks):
        item = dict(task)
        item.setdefault("_orig_pos", idx)
        refs = item.get("reference_images") or ([item["reference_image"]] if item.get("reference_image") else [])
        strength = item.get("image_strength")
        if refs and strength is not None and 0.0 < float(strength) < 1.0:
            item["_phase"] = "img2img"
            item["_ref_group"] = "|".join(str(r) for r in refs)
            i2i.append(item)
        elif refs:
            item["_phase"] = "edit"
            item["_ref_group"] = str(item.get("reference_key") or "|".join(str(r) for r in refs))
            edits.append(item)
        else:
            item["_phase"] = "t2i"
            item["_ref_group"] = ""
            t2i.append(item)
    t2i.sort(key=lambda x: (int(x.get("scene_index", x["_orig_pos"]))))
    edits.sort(key=lambda x: (x["_ref_group"], int(x.get("scene_index", x["_orig_pos"]))))
    i2i.sort(key=lambda x: (x["_ref_group"], int(x.get("scene_index", x["_orig_pos"]))))
    return t2i + edits + i2i


def compute_image_metrics(reference_path: str | Path, candidate_path: str | Path) -> dict[str, Any]:
    """Compute honest **technical** pixel metrics (PSNR, global SSIM, RGB histogram correlation).

    NOTE: These metrics measure low-level pixel/color similarity only — they do
    **NOT** verify semantic identity of faces, vehicles, products, or decors.
    Pair with visual inspection sheets (``continuity.generate_visual_inspection_report``).
    """
    import numpy as np
    from PIL import Image
    with Image.open(reference_path) as im_a, Image.open(candidate_path) as im_b:
        a = np.asarray(im_a.convert("RGB"), dtype=np.float64)
        b_im = im_b.convert("RGB")
        if b_im.size != im_a.size:
            b_im = b_im.resize(im_a.size, Image.Resampling.LANCZOS)
        b = np.asarray(b_im, dtype=np.float64)
    diff = a - b
    mse = float(np.mean(diff * diff))
    max_abs = float(np.max(np.abs(diff)))
    psnr = 99.99 if mse == 0.0 else round(10.0 * math.log10((255.0 ** 2) / mse), 2)

    # Windowless / patch-mean SSIM on luminance (lightweight, deterministic, 0..1)
    la = 0.299 * a[:, :, 0] + 0.587 * a[:, :, 1] + 0.114 * a[:, :, 2]
    lb = 0.299 * b[:, :, 0] + 0.587 * b[:, :, 1] + 0.114 * b[:, :, 2]
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    h, w = la.shape
    bh, bw = max(1, h // 8), max(1, w // 8)
    la_p = la[: bh * 8, : bw * 8].reshape(bh, 8, bw, 8)
    lb_p = lb[: bh * 8, : bw * 8].reshape(bh, 8, bw, 8)
    mu_x = la_p.mean(axis=(1, 3))
    mu_y = lb_p.mean(axis=(1, 3))
    var_x = la_p.var(axis=(1, 3))
    var_y = lb_p.var(axis=(1, 3))
    cov_xy = ((la_p - mu_x[:, None, :, None]) * (lb_p - mu_y[:, None, :, None])).mean(axis=(1, 3))
    ssim_map = ((2 * mu_x * mu_y + c1) * (2 * cov_xy + c2)) / ((mu_x ** 2 + mu_y ** 2 + c1) * (var_x + var_y + c2))
    ssim = round(float(np.clip(ssim_map.mean(), -1.0, 1.0)), 4)

    # RGB histogram Pearson correlation
    corrs: list[float] = []
    for ch in range(3):
        ha, _ = np.histogram(a[:, :, ch], bins=32, range=(0, 256))
        hb, _ = np.histogram(b[:, :, ch], bins=32, range=(0, 256))
        sa, sb = ha.std(), hb.std()
        if sa > 0 and sb > 0:
            corrs.append(float(np.corrcoef(ha, hb)[0, 1]))
        else:
            corrs.append(1.0 if np.array_equal(ha, hb) else 0.0)
    hist_corr = round(float(sum(corrs) / len(corrs)), 4)

    return {
        "psnr_db": psnr,
        "ssim": ssim,
        "hist_corr": hist_corr,
        "max_abs_diff": round(max_abs, 2),
        "bit_identical": mse == 0.0,
        "metric_scope": "technical_pixel_only",
        "note_fr": "Métriques techniques pixels uniquement — ne remplace pas l'inspection visuelle des personnages, véhicules, produits et décors.",
        "note_en": "Technical pixel metrics only — does not replace visual inspection of characters, vehicles, products, and decors.",
    }


class PersistentMfluxClient:
    """Thread-safe manager for a single persistent ``mflux_worker.py`` subprocess."""

    def __init__(self, *, idle_timeout_s: float = 300.0) -> None:
        self._lock = threading.RLock()
        self._proc: subprocess.Popen[str] | None = None
        self._python_exe: str = ""
        self._last_used: float = 0.0
        self._idle_timeout_s = float(idle_timeout_s)
        self._capabilities: dict[str, Any] = {}
        self._timer: threading.Timer | None = None

    def is_running(self) -> bool:
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    def _schedule_idle(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
        if self._idle_timeout_s <= 0:
            return
        self._timer = threading.Timer(self._idle_timeout_s, self._idle_check)
        self._timer.daemon = True
        self._timer.start()

    def _idle_check(self) -> None:
        with self._lock:
            if self.is_running() and (time.monotonic() - self._last_used) >= self._idle_timeout_s:
                self.stop()

    def start(self, python_exe: str | None = None, *, timeout: float = 30.0) -> dict[str, Any]:
        with self._lock:
            py = python_exe or image_gen.find_mflux_python()
            if not py:
                raise RuntimeError("No mflux Python executable found.")
            if self.is_running() and self._python_exe == py:
                return {"ok": True, "reused": True, "capabilities": dict(self._capabilities)}
            self.stop()
            worker_script = str(Path(__file__).with_name("mflux_worker.py"))
            env = dict(os.environ)
            env.setdefault("PYTHONUNBUFFERED", "1")
            env.setdefault("HF_HUB_OFFLINE", "1")
            env.setdefault("TRANSFORMERS_OFFLINE", "1")
            self._proc = subprocess.Popen(
                [py, "-u", worker_script],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                env=env,
            )
            self._python_exe = py
            self._last_used = time.monotonic()
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if self._proc.poll() is not None:
                    err = (self._proc.stderr.read() if self._proc.stderr else "").strip()[-400:]
                    self.stop()
                    raise RuntimeError(f"mflux worker exited early: {err}")
                line = self._proc.stdout.readline() if self._proc.stdout else ""
                if not line:
                    time.sleep(0.05)
                    continue
                msg = json.loads(line)
                if msg.get("event") == "ready":
                    self._capabilities = dict(msg.get("capabilities") or {})
                    self._schedule_idle()
                    return {"ok": True, "reused": False, "pid": msg.get("pid"), "capabilities": dict(self._capabilities)}
            self.stop()
            raise TimeoutError("Timed out waiting for persistent mflux worker readiness.")

    def send(
        self,
        payload: dict[str, Any],
        *,
        on_event: Callable[[dict[str, Any]], None] | None = None,
        stop_event: threading.Event | None = None,
        timeout: float = 900.0,
    ) -> dict[str, Any]:
        with self._lock:
            if not self.is_running():
                self.start()
            assert self._proc is not None and self._proc.stdin is not None and self._proc.stdout is not None
            req_id = str(payload.get("id") or uuid.uuid4().hex[:10])
            wire = {**payload, "id": req_id}
            self._proc.stdin.write(json.dumps(wire, ensure_ascii=False) + "\n")
            self._proc.stdin.flush()
            self._last_used = time.monotonic()
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if stop_event is not None and stop_event.is_set():
                    self.stop()
                    return {"ok": False, "cancelled": True, "error": "Cancelled by user"}
                if self._proc.poll() is not None:
                    err = (self._proc.stderr.read() if self._proc.stderr else "").strip()[-400:]
                    self.stop()
                    return {"ok": False, "error": f"mflux worker crashed: {err}"}
                line = self._proc.stdout.readline()
                if not line:
                    time.sleep(0.05)
                    continue
                msg = json.loads(line)
                if str(msg.get("id") or "") not in ("", req_id):
                    continue
                ev = msg.get("event")
                if ev in ("stage", "step", "preview"):
                    if on_event:
                        try:
                            on_event(msg)
                        except Exception:                     # noqa: BLE001
                            pass
                elif ev in ("result", "error"):
                    self._last_used = time.monotonic()
                    self._schedule_idle()
                    return msg
            self.stop()
            return {"ok": False, "error": f"mflux worker timed out after {timeout:.0f}s"}

    def unload(self) -> dict[str, Any]:
        with self._lock:
            if not self.is_running():
                return {"ok": True, "unloaded": False}
            return self.send({"cmd": "unload"}, timeout=30.0)

    def stop(self) -> None:
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            proc = self._proc
            self._proc = None
            if proc is None:
                return
            try:
                if proc.poll() is None and proc.stdin is not None:
                    proc.stdin.write(json.dumps({"cmd": "quit"}) + "\n")
                    proc.stdin.flush()
                    proc.wait(timeout=3.0)
            except Exception:                                 # noqa: BLE001
                pass
            if proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=3.0)
                except Exception:                             # noqa: BLE001
                    try:
                        proc.kill()
                    except Exception:                         # noqa: BLE001
                        pass

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "running": self.is_running(),
                "pid": self._proc.pid if self.is_running() and self._proc else None,
                "python": self._python_exe,
                "idle_timeout_s": self._idle_timeout_s,
                "capabilities": dict(self._capabilities),
            }


_CLIENT = PersistentMfluxClient()
atexit.register(_CLIENT.stop)


def get_persistent_client() -> PersistentMfluxClient:
    return _CLIENT


def release_for_heavy_video() -> dict[str, Any]:
    """Unload persistent mflux weights before starting FastMetal/FastWan/mlx-video."""
    return _CLIENT.unload()


def preencode_prompts(
    prompts: list[str],
    *,
    home: str | Path | None = None,
    mode: str = "auto",
    model_id: str = "flux2_klein_4b",
    options: dict[str, Any] | None = None,
    allow_download: bool = False,
    timeout: float = 600.0,
) -> dict[str, Any]:
    """Batch pre-encode storyboard prompts via the persistent mflux worker (1 load, offline-safe).

    Returns an honest ``skipped=True`` payload when ``mflux`` is not installed;
    never downloads weights unless ``allow_download=True``.
    """
    unique = list(dict.fromkeys(str(p).strip() for p in (prompts or []) if str(p).strip()))
    if not unique:
        return {"ok": True, "skipped": True, "reason": "no_prompts", "total": 0, "encoded": 0, "cache_hits": 0}
    py_exe = image_gen.find_mflux_python()
    if not py_exe:
        return {"ok": False, "skipped": True, "reason": "mflux_not_installed", "total": len(unique), "encoded": 0, "cache_hits": 0}
    from mmv.nexora import resources as nx_res
    ram = float(nx_res.total_ram_gb() or 16.0)
    plan = plan_image_run(mode=mode, model_id=model_id, ram_gb=ram, options=options)
    if plan["backend"] != "mflux":
        return {"ok": False, "skipped": True, "reason": f"backend_{plan['backend']}_not_supported", "total": len(unique), "encoded": 0, "cache_hits": 0}
    cache_dir = Path(home or (Path.home() / ".vyrola")) / "vyrola" / "cache" / "prompt_embeds"
    cache_dir.mkdir(parents=True, exist_ok=True)
    _CLIENT.start(py_exe)
    return _CLIENT.send({
        "cmd": "preencode",
        "model_id": model_id,
        "model_path": plan.get("model_path") or None,
        "prompts": unique,
        "quantize": plan.get("effective_quantize") if plan.get("is_prequantized") else plan["quantize"],
        "compute_precision": plan["compute_precision"],
        "max_sequence_length": plan["max_sequence_length"],
        "early_exit_text_encoder": plan["early_exit_text_encoder"],
        "small_text_encoder": plan["small_text_encoder"],
        "prompt_cache_dir": str(cache_dir),
        "allow_download": bool(allow_download),
    }, timeout=timeout)


def draft_and_refine_plans(
    *,
    aspect: str = "16:9",
    width: int = 0,
    height: int = 0,
    refine_mode: str = "premium",
    has_reference: bool = False,
    ram_gb: float = 16.0,
    chip_gen: str = "",
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return paired fast-draft (express) and native-quality-locked refine plans."""
    target_mode = refine_mode if refine_mode in ("premium", "cinema") else "premium"
    draft = plan_image_run(
        mode="express", aspect=aspect, width=width, height=height,
        has_reference=has_reference, ram_gb=ram_gb, chip_gen=chip_gen, options=options,
    )
    refine = plan_image_run(
        mode=target_mode, aspect=aspect, width=width, height=height,
        has_reference=has_reference, ram_gb=ram_gb, chip_gen=chip_gen, options=options,
    )
    return {"draft": draft, "refine": refine}


def generate_optimized(
    prompt: str,
    output_path: str | Path,
    *,
    home: str | Path | None = None,
    mode: str = "auto",
    aspect: str = "16:9",
    width: int = 0,
    height: int = 0,
    model_id: str = "flux2_klein_4b",
    seed: int = 42,
    reference_images: list[str | Path] | None = None,
    continuity_strength: str = "edit",
    allow_download: bool = False,
    options: dict[str, Any] | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
    stop_event: threading.Event | None = None,
    timeout: float = 900.0,
) -> dict[str, Any]:
    """Generate or edit one image using the full MAGIC IMAGE ENGINE pipeline."""
    from mmv.nexora import resources as nx_res

    mp = nx_res.memory_pressure()
    ram = float(nx_res.total_ram_gb() or 16.0)
    refs_in = [str(Path(r).expanduser().resolve()) for r in (reference_images or []) if r and Path(r).is_file()]
    plan = plan_image_run(
        mode=mode, aspect=aspect, width=width, height=height, model_id=model_id,
        has_reference=bool(refs_in), continuity_strength=continuity_strength,
        ram_gb=ram, pressure_level=str(mp.get("level") or "normal"), options=options,
    )
    out = Path(output_path).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    cache_root = Path(home) if home else Path.home() / ".vyrola"

    # Prepare scaled copies of references when plan lowers ref_max_area (never touches originals)
    prepared_refs: list[str] = []
    for rp in refs_in:
        if plan["edit_mode"] == "flux2_edit":
            info = prepare_reference_copy(rp, cache_root, max_area=int(plan["ref_max_area"]))
            prepared_refs.append(info["path"])
        else:
            prepared_refs.append(rp)

    raw_out = out.with_name(f".{out.stem}_native{out.suffix}") if plan["needs_upscale"] else out

    # Mutual exclusion: ensure no heavy video engine is active simultaneously
    try:
        from .video_engines import active_engine_progress
        if (active_engine_progress() or {}).get("active"):
            _CLIENT.unload()
    except Exception:                                         # noqa: BLE001
        pass

    result: dict[str, Any]
    if plan["backend"] == "mflux" and plan["persistent_worker"] and image_gen.find_mflux_python():
        # Mutual exclusion: release persistent FastMetal worker before running FLUX.2 on compact RAM.
        try:
            from .video_engines.fastmetal_worker import release_for_other_heavy_engine
            release_for_other_heavy_engine()
        except Exception:                                     # noqa: BLE001
            pass
        req = {
            "cmd": "generate",
            "model_id": model_id,
            "model_path": plan.get("model_path") or None,
            "prompt": prompt,
            "output_path": str(raw_out),
            "width": plan["width"],
            "height": plan["height"],
            "steps": plan["steps"],
            "seed": int(seed),
            "quantize": plan.get("effective_quantize") if plan.get("is_prequantized") else plan["quantize"],
            "compute_precision": plan["compute_precision"],
            "reference_images": prepared_refs,
            "image_strength": plan["image_strength"],
            "max_sequence_length": plan["max_sequence_length"],
            "early_exit_text_encoder": plan["early_exit_text_encoder"],
            "use_kv_cache": plan["use_kv_cache"],
            "reuse_kv_cache": plan["reuse_kv_cache"],
            "max_ref_kv_mb": plan["max_ref_kv_mb"],
            "small_decoder": plan["small_decoder"],
            "small_text_encoder": plan["small_text_encoder"],
            "experimental_compile": plan["experimental_compile"],
            "live_preview": plan["live_preview"],
            "memory_limit_mb": plan["memory_limit_mb"],
            "cache_limit_mb": plan["cache_limit_mb"],
            "prompt_cache_dir": str(cache_root / "vyrola" / "cache" / "mflux_prompts"),
            "preview_dir": str(cache_root / "vyrola" / "cache" / "live_previews"),
            "allow_download": allow_download,
        }
        try:
            result = _CLIENT.send(req, on_event=on_event, stop_event=stop_event, timeout=timeout)
            result["engine"] = "mflux_persistent"
            result["is_ai_image"] = bool(result.get("ok"))
        except Exception as exc:                              # noqa: BLE001
            result = {"ok": False, "error": str(exc), "engine": "mflux_persistent"}
        # Clean fallback to CLI if worker failed to import/start
        if not result.get("ok") and not result.get("cancelled"):
            cli_res = image_gen.generate_image(
                prompt, raw_out, model_id=model_id,
                width=plan["width"], height=plan["height"], steps=plan["steps"],
                seed=seed, quantize=plan["quantize"] or 4,
                reference_image=prepared_refs[0] if prepared_refs else None,
                reference_images=prepared_refs if len(prepared_refs) > 1 else None,
                image_strength=plan["image_strength"],
                low_ram=plan["low_ram"],
                small_text_encoder=plan["small_text_encoder"],
                small_decoder=plan["small_decoder"],
                compute_precision=plan["compute_precision"],
                allow_download=allow_download, timeout=timeout,
            )
            cli_res["worker_fallback_reason"] = result.get("error", "")
            result = cli_res
    elif plan["backend"] == "sd_cpp":
        sd = detect_sd_cpp()
        if not sd["installed"]:
            result = {
                "ok": False, "engine": "sd_cpp", "is_ai_image": False,
                "message_fr": sd["detail_fr"], "message_en": sd["detail_en"],
            }
        else:
            result = {
                "ok": False, "engine": "sd_cpp", "is_ai_image": False,
                "message_fr": "sd-cli détecté : indiquez les chemins GGUF/safetensors locaux dans options (aucun téléchargement automatique).",
                "message_en": "sd-cli detected: pass local GGUF/safetensors paths in options (no automatic download).",
            }
    else:
        result = image_gen.generate_image(
            prompt, raw_out, model_id=model_id,
            width=plan["width"], height=plan["height"], steps=plan["steps"],
            seed=seed, quantize=plan["quantize"] or 4,
            reference_image=prepared_refs[0] if prepared_refs else None,
            reference_images=prepared_refs if len(prepared_refs) > 1 else None,
            image_strength=plan["image_strength"],
            low_ram=plan["low_ram"],
            small_text_encoder=plan["small_text_encoder"],
            small_decoder=plan["small_decoder"],
            compute_precision=plan["compute_precision"],
            allow_download=allow_download, timeout=timeout,
        )

    if result.get("ok") and raw_out.is_file():
        if plan["needs_upscale"]:
            _upscale_image_clean(raw_out, out, plan["target_width"], plan["target_height"])
            try:
                raw_out.unlink()
            except OSError:
                pass
            result["output"] = str(out)
            result["upscaled_from"] = [plan["width"], plan["height"]]
            result["width"] = plan["target_width"]
            result["height"] = plan["target_height"]
        result["validation"] = image_gen.validate_image_composition(out)
    result["plan"] = plan
    return result


def generate_storyboard_images(
    scenes: list[dict[str, Any]],
    output_dir: str | Path,
    *,
    home: str | Path | None = None,
    mode: str = "auto",
    aspect: str = "16:9",
    model_id: str = "flux2_klein_4b",
    base_seed: int = 42,
    force: bool = False,
    allow_download: bool = False,
    options: dict[str, Any] | None = None,
    on_progress: Callable[[dict[str, Any]], None] | None = None,
    stop_event: threading.Event | None = None,
    unload_after: bool = False,
) -> dict[str, Any]:
    """Batch-generate storyboard keyframes using ``plan_smart_batch`` (cache-aware)."""
    out_root = Path(output_dir).expanduser().resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    cache = MagicCache(home or (Path.home() / ".vyrola"))

    tasks: list[dict[str, Any]] = []
    for i, sc in enumerate(scenes):
        sid = str(sc.get("scene_id") or f"sc-{i + 1:03d}")
        target = out_root / f"{sid}.png"
        prompt = str(sc.get("image_prompt") or sc.get("visual_prompt") or sc.get("prompt") or "").strip()
        refs = sc.get("reference_images") or ([sc["reference_image"]] if sc.get("reference_image") else [])
        tasks.append({
            "scene_index": int(sc.get("index", i)),
            "scene_id": sid,
            "prompt": prompt,
            "output_path": str(target),
            "reference_images": refs,
            "image_strength": sc.get("image_strength"),
            "continuity_strength": str(sc.get("continuity_strength") or "edit"),
            "seed": int(sc.get("seed") or (base_seed + i * 17)),
        })

    ordered = plan_smart_batch(tasks)
    results: dict[int, dict[str, Any]] = {}
    started = time.perf_counter()
    completed = 0
    cache_hits = 0
    failed = 0
    cancelled = False

    for task in ordered:
        if stop_event is not None and stop_event.is_set():
            cancelled = True
            break
        idx = task["scene_index"]
        target = Path(task["output_path"])
        ck_payload = {
            "prompt": task["prompt"], "refs": task["reference_images"],
            "mode": mode, "aspect": aspect, "model_id": model_id, "seed": task["seed"],
        }
        cached = None if force else cache.get("image", ck_payload)
        if not force and target.is_file() and target.stat().st_size > 0 and cached:
            results[idx] = {"ok": True, "cached": True, "output": str(target), "scene_id": task["scene_id"]}
            completed += 1
            cache_hits += 1
        elif not task["prompt"]:
            results[idx] = {"ok": False, "error": "Empty prompt", "scene_id": task["scene_id"]}
            failed += 1
        else:
            res = generate_optimized(
                task["prompt"], target, home=home, mode=mode, aspect=aspect,
                model_id=model_id, seed=task["seed"],
                reference_images=task["reference_images"],
                continuity_strength=task["continuity_strength"],
                allow_download=allow_download, options=options, stop_event=stop_event,
            )
            res["scene_id"] = task["scene_id"]
            results[idx] = res
            if res.get("cancelled"):
                cancelled = True
                break
            if res.get("ok"):
                completed += 1
                cache.put("image", ck_payload, {"output": str(target), "key": cache_key(ck_payload)}, file_path=str(target))
            else:
                failed += 1
        if on_progress:
            on_progress({
                "phase": "images", "done": completed, "failed": failed,
                "total": len(ordered), "scene_index": idx, "scene_id": task["scene_id"],
                "cache_hits": cache_hits, "elapsed_s": round(time.perf_counter() - started, 2),
            })

    if unload_after:
        _CLIENT.unload()

    return {
        "ok": failed == 0 and not cancelled and completed == len(ordered),
        "cancelled": cancelled,
        "total": len(ordered),
        "completed": completed,
        "cache_hits": cache_hits,
        "failed": failed,
        "elapsed_s": round(time.perf_counter() - started, 2),
        "order": [t["scene_index"] for t in ordered],
        "results": {str(k): v for k, v in sorted(results.items())},
    }


def generate_consistent_shots(
    master_prompt: str,
    angle_prompts: list[dict[str, Any]],
    output_dir: str | Path,
    *,
    existing_master_image: str | Path | None = None,
    extra_reference_images: list[str | Path] | None = None,
    model_id: str = "flux2_klein_4b",
    mode: str = "auto",
    aspect: str = "16:9",
    seed: int = 42,
    home: str | Path | None = None,
    allow_download: bool = False,
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a master keyframe (or reuse one) then batch-generate coherent angles via FLUX.2 Edit.

    Groups all Edit calls on the same master reference SHA-256 to maximize
    persistent-worker & reference-latent reuse, without downloading weights.
    """
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    local_ckpt = find_local_flux2_model(model_id)
    py_exe = image_gen.find_mflux_python() if hasattr(image_gen, "find_mflux_python") else None
    if not py_exe:
        return {
            "ok": False,
            "skipped": True,
            "reason": "mflux_not_installed",
            "local_model": local_ckpt,
            "shots": [],
            "message_fr": "MFLUX non détecté — impossible de générer les plans de référence FLUX.2 (aucune fausse image créée).",
            "message_en": "MFLUX not detected — cannot generate FLUX.2 reference shots (no fake images created).",
        }

    t0 = time.perf_counter()
    master_path = Path(existing_master_image).expanduser() if existing_master_image else (out_dir / "master-000.png")
    master_result: dict[str, Any] = {"reused": True, "path": str(master_path)}
    if not (existing_master_image and master_path.is_file()):
        master_result = generate_optimized(
            prompt=master_prompt,
            output_path=master_path,
            model_id=model_id,
            mode=mode,
            aspect=aspect,
            seed=seed,
            home=home,
            allow_download=allow_download,
            options=options,
        )
        if not master_result.get("ok") or not master_path.is_file():
            return {
                "ok": False,
                "reason": "master_generation_failed",
                "master": master_result,
                "local_model": local_ckpt,
                "shots": [],
            }
        master_result["reused"] = False

    ref_sha = hashlib.sha256(master_path.read_bytes()).hexdigest()
    refs = [str(master_path)] + [str(Path(p).expanduser()) for p in (extra_reference_images or []) if p and Path(p).expanduser().is_file()]

    # Pre-encode all angle prompts in one batch to warm prompt cache before Edit calls.
    prompts_to_encode = [str(a.get("prompt") or "").strip() for a in angle_prompts if str(a.get("prompt") or "").strip()]
    preencode_res = preencode_prompts(prompts_to_encode, model_id=model_id, mode=mode, home=home, allow_download=allow_download, options=options) if prompts_to_encode else {"skipped": True}

    shots: list[dict[str, Any]] = []
    for i, angle in enumerate(angle_prompts):
        sid = str(angle.get("scene_id") or f"angle-{i + 1:03d}")
        ap = str(angle.get("prompt") or master_prompt).strip()
        dst = out_dir / f"{sid}.png"
        res = generate_optimized(
            prompt=ap,
            output_path=dst,
            model_id=model_id,
            mode=mode,
            aspect=aspect,
            seed=int(angle.get("seed", seed + i + 1)),
            reference_images=refs,
            continuity_strength="flux2_edit",
            home=home,
            allow_download=allow_download,
            options=options,
        )
        shots.append({
            "scene_id": sid,
            "label": str(angle.get("label") or sid),
            "prompt": ap,
            "output_path": str(dst) if dst.is_file() else "",
            "reference_sha256": ref_sha,
            "ok": bool(res.get("ok") and dst.is_file()),
            "edit_mode": "flux2_edit",
            "total_s": res.get("total_s"),
            "error": res.get("error", ""),
        })

    return {
        "ok": all(s["ok"] for s in shots),
        "master_path": str(master_path),
        "master": master_result,
        "reference_sha256": ref_sha,
        "local_model": local_ckpt,
        "preencode": preencode_res,
        "shots": shots,
        "elapsed_s": round(time.perf_counter() - t0, 3),
    }
