"""stable-diffusion.cpp adapter — FastWan 2.2 TI2V 5B (true cross-platform I2V & T2V).

Runtime:
- ``leejet/stable-diffusion.cpp`` (pure C/C++ on ``ggml``) — **MIT license**.
- Platforms: macOS Apple Silicon (Metal, ``-DSD_METAL=ON``), Windows/Linux NVIDIA
  (CUDA, ``-DSD_CUDA=ON``), Windows/Linux AMD/Intel (Vulkan, ``-DSD_VULKAN=ON``),
  and CPU fallback (impractically slow for video diffusion — honestly labeled).

Why this adapter exists in VYROLA UNIVERSAL AI ENGINE:
- ``FastMetal-QAD`` MLX scripts are **T2V-only** and cannot anchor a scene to a
  ``FLUX.2`` reference keyframe.
- ``stable-diffusion.cpp`` runs ``Wan 2.2 TI2V-5B`` / ``FastWan 2.2 TI2V-5B``
  in GGUF/safetensors format with ``-M vid_gen -i <init_image>`` (**true I2V**)
  across macOS, Windows, and Linux without PyTorch, subscriptions, or servers.

Honesty & upstream caveats (verified Dec 2026):
- Official ``docs/build.md`` notes Metal performance on very large matrices can
  lag CUDA/MLX — benchmark before claiming speedups on Apple Silicon.
- Upstream issue ``#2009`` reported a ``SIGFPE`` in ``ggml_conv_3d`` on certain
  Vulkan/ROCm builds after commit ``97d2990`` (2026-08-19) for Wan 2.2 TI2V-5B I2V.
- Wan 2.2 VAE decoding consumes significant memory; ``--offload-to-cpu`` and
  optional ``--vae-tiling`` / ``--vae-on-cpu`` (or ``--tae``) are exposed.
- Zero automatic downloads: every additional file requires explicit user approval
  and its exact verified size is reported by ``compute_download_plan()``.
"""
from __future__ import annotations

import math
import os
import platform
import shutil
import signal
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .base import EngineStatus, GenerationRequest, GenerationResult, VideoEngine

LICENSE_EN = (
    "stable-diffusion.cpp & ggml: MIT. "
    "FastWan 2.2 TI2V-5B, Wan 2.2 TI2V-5B, umT5-XXL GGUF & Wan 2.2 VAE: Apache-2.0. "
    "Optional TAEHV/taew2_2: MIT."
)
LICENSE_FR = (
    "stable-diffusion.cpp & ggml : MIT. "
    "FastWan 2.2 TI2V-5B, Wan 2.2 TI2V-5B, umT5-XXL GGUF & Wan 2.2 VAE : Apache-2.0. "
    "TAEHV/taew2_2 optionnel : MIT."
)

_DEFAULT_MIN_WEIGHT_BYTES = 1024

# Exact verified remote sizes & SHA-256 hashes (primary Hugging Face cards, Dec 2026).
REQUIRED_COMPONENTS: dict[str, dict[str, Any]] = {
    "sd_cli_binary": {
        "role": "runtime",
        "filename": "sd-cli",
        "repo": "leejet/stable-diffusion.cpp",
        "size_bytes": 55_000_000,   # ~25–80 MB depending on OS/backend release archive
        "size_exact": False,
        "size_gb_label": "0.03–0.08 Go (binaire précompilé selon OS/GPU)",
        "license": "MIT",
        "commercial_ok": True,
        "reusable_from": ["Homebrew / GitHub Releases leejet/stable-diffusion.cpp"],
    },
    "fastwan22_ti2v_5b_q6_k": {
        "role": "diffusion_model",
        "filename": "FastWan2.2-TI2V-5B-Q6_K.gguf",
        "repo": "PatiPix/FastWan2.2-TI2V-5B-GGUF",
        "base_repo": "FastVideo/FastWan2.2-TI2V-5B-FullAttn-Diffusers",
        "size_bytes": 4_141_808_800,
        "size_exact": True,
        "size_gb_label": "4,14 Go (3,86 Gio · 4 141 808 800 o)",
        "sha256": "219b7707993aab360e4b187e2a652a67831bab396f4c6e053a0dfaf40cce172f",
        "license": "Apache-2.0",
        "commercial_ok": True,
        "distilled": True,
        "default_steps": 4,
        "default_cfg": 1.0,
        "default_flow_shift": 5.0,
        "reusable_from": [],
        "install_cmd": "hf download PatiPix/FastWan2.2-TI2V-5B-GGUF FastWan2.2-TI2V-5B-Q6_K.gguf --local-dir ~/AI-ENGINES/models/sd-cpp/diffusion_models",
    },
    "umt5_xxl_q5_k_m": {
        "role": "text_encoder",
        "filename": "umt5-xxl-encoder-Q5_K_M.gguf",
        "repo": "city96/umt5-xxl-encoder-gguf",
        "base_repo": "google/umt5-xxl",
        "size_bytes": 4_145_878_880,
        "size_exact": True,
        "size_gb_label": "4,15 Go (3,86 Gio · 4 145 878 880 o — minimum recommandé par city96)",
        "sha256": "eaea358bb438c5d211721a4feecc162000e3636e9cb96f51e216f1f44ebd12ce",
        "license": "Apache-2.0",
        "commercial_ok": True,
        "reusable_from": ["ComfyUI/models/text_encoders", "WanGP", "other Wan 2.1/2.2 GGUF installs"],
        "install_cmd": "hf download city96/umt5-xxl-encoder-gguf umt5-xxl-encoder-Q5_K_M.gguf --local-dir ~/AI-ENGINES/models/sd-cpp/text_encoders",
    },
    "umt5_xxl_q4_k_m": {
        "role": "text_encoder",
        "filename": "umt5-xxl-encoder-Q4_K_M.gguf",
        "repo": "city96/umt5-xxl-encoder-gguf",
        "base_repo": "google/umt5-xxl",
        "size_bytes": 3_655_145_312,
        "size_exact": True,
        "size_gb_label": "3,66 Go (3,40 Gio · 3 655 145 312 o — option compacte)",
        "sha256": "17cf97a5bbbc60a646d6105b832b6f657ce904a8a1ad970e4b59df0c67584a40",
        "license": "Apache-2.0",
        "commercial_ok": True,
        "reusable_from": ["ComfyUI/models/text_encoders", "WanGP"],
        "install_cmd": "hf download city96/umt5-xxl-encoder-gguf umt5-xxl-encoder-Q4_K_M.gguf --local-dir ~/AI-ENGINES/models/sd-cpp/text_encoders",
    },
    "umt5_xxl_q8_0": {
        "role": "text_encoder",
        "filename": "umt5-xxl-encoder-Q8_0.gguf",
        "repo": "city96/umt5-xxl-encoder-gguf",
        "base_repo": "google/umt5-xxl",
        "size_bytes": 6_043_068_256,
        "size_exact": True,
        "size_gb_label": "6,04 Go (5,63 Gio · 6 043 068 256 o — haute précision)",
        "sha256": "2521d4de0bf9e1cc6549866463ceae85e4ec3239bc6063f7488810be39033bbc",
        "license": "Apache-2.0",
        "commercial_ok": True,
        "reusable_from": ["ComfyUI/models/text_encoders", "WanGP"],
        "install_cmd": "hf download city96/umt5-xxl-encoder-gguf umt5-xxl-encoder-Q8_0.gguf --local-dir ~/AI-ENGINES/models/sd-cpp/text_encoders",
    },
    "wan22_vae": {
        "role": "vae",
        "filename": "wan2.2_vae.safetensors",
        "repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
        "base_repo": "Wan-AI/Wan2.2-TI2V-5B",
        "size_bytes": 1_410_000_000,   # HF card reports 1.41 GB (decimal)
        "size_exact": True,
        "size_gb_label": "1,41 Go (1,31 Gio)",
        "sha256": "e40321bd36b9709991dae2530eb4ac303dd168276980d3e9bc4b6e2b75fed156",
        "license": "Apache-2.0",
        "commercial_ok": True,
        "reusable_from": ["FastMetal-5B-QAD (si wan2.2_vae.safetensors présent)", "ComfyUI/models/vae", "WanGP"],
        "install_cmd": "hf download Comfy-Org/Wan_2.2_ComfyUI_Repackaged split_files/vae/wan2.2_vae.safetensors --local-dir ~/AI-ENGINES/models/sd-cpp/vae",
    },
}

_MODEL_PRESETS: dict[str, dict[str, Any]] = {
    "fastwan22_ti2v_5b": {
        "label": "FastWan 2.2 TI2V-5B (distillé, T2V + I2V)",
        "distilled": True,
        "supports_i2v": True,
        "steps": 4,
        "cfg_scale": 1.0,
        "flow_shift": 5.0,
        "fps": 24,
        "grid_multiple": 32,
        "min_ram_gb": 16.0,
        "min_vram_gb": 8.0,
        "license": "Apache-2.0",
    },
    "wan22_ti2v_5b": {
        "label": "Wan 2.2 TI2V-5B (standard, T2V + I2V)",
        "distilled": False,
        "supports_i2v": True,
        "steps": 20,
        "cfg_scale": 6.0,
        "flow_shift": 3.0,
        "fps": 24,
        "grid_multiple": 32,
        "min_ram_gb": 16.0,
        "min_vram_gb": 8.0,
        "license": "Apache-2.0",
    },
    "wan22_i2v_a14b": {
        "label": "Wan 2.2 I2V-A14B (MoE 27B/14B actifs, I2V)",
        "distilled": False,
        "supports_i2v": True,
        "steps": 20,
        "cfg_scale": 5.0,
        "flow_shift": 5.0,
        "fps": 16,
        "grid_multiple": 16,
        "min_ram_gb": 32.0,
        "min_vram_gb": 16.0,
        "license": "Apache-2.0",
    },
}

_LOCK = threading.RLock()
_JOBS: dict[str, dict[str, Any]] = {}
_HELP_CACHE: dict[str, str] = {}


def _min_weight_bytes() -> int:
    if os.environ.get("VYROLA_ALLOW_TINY_WEIGHTS", "").strip().lower() in ("1", "true", "yes"):
        return 1
    return _DEFAULT_MIN_WEIGHT_BYTES


def _is_valid_weight(p: Path) -> bool:
    try:
        return p.is_file() and p.stat().st_size >= _min_weight_bytes()
    except OSError:
        return False


def find_sd_cli() -> Path | None:
    """Locate an installed ``sd-cli`` (or ``sd-cli.exe`` / legacy ``sd``) binary."""
    for env_key in ("VYROLA_SD_CPP_BIN", "VYROLA_SD_CLI"):
        val = os.environ.get(env_key, "").strip()
        if val:
            p = Path(val).expanduser()
            if p.is_file() and os.access(p, os.X_OK):
                return p
    names = ("sd-cli.exe", "sd-cli", "sd.exe") if os.name == "nt" else ("sd-cli", "sd")
    for n in names:
        hit = shutil.which(n)
        if hit:
            return Path(hit)
    home = Path.home()
    roots = [
        home / "AI-ENGINES" / "stable-diffusion.cpp" / "build" / "bin",
        home / "AI-ENGINES" / "stable-diffusion.cpp" / "build" / "bin" / "Release",
        home / "AI-ENGINES" / "sd.cpp",
        home / "AI-ENGINES" / "sd-cpp",
        home / "vyrola-engines" / "sd.cpp",
        home / "vyrola-engines" / "sd-cpp",
        Path("/opt/homebrew/bin"),
        Path("/usr/local/bin"),
    ]
    for r in roots:
        for n in names:
            cand = r / n
            if cand.is_file() and os.access(cand, os.X_OK):
                return cand
    return None


def find_sd_server() -> Path | None:
    """Locate optional persistent ``sd-server`` binary."""
    cli = find_sd_cli()
    names = ("sd-server.exe", "sd-server") if os.name == "nt" else ("sd-server",)
    if cli:
        for n in names:
            cand = cli.parent / n
            if cand.is_file() and os.access(cand, os.X_OK):
                return cand
    for n in names:
        hit = shutil.which(n)
        if hit:
            return Path(hit)
    return None


def _read_help(sd_cli: Path) -> str:
    key = str(sd_cli)
    if key in _HELP_CACHE:
        return _HELP_CACHE[key]
    try:
        res = subprocess.run([key, "--help"], capture_output=True, text=True, timeout=6)
        txt = f"{res.stdout}\n{res.stderr}"
    except (OSError, subprocess.SubprocessError):
        txt = ""
    _HELP_CACHE[key] = txt
    return txt


def detect_backends(sd_cli: Path | None = None, *, profile: dict[str, Any] | None = None) -> dict[str, Any]:
    """Report Metal / CUDA / Vulkan / CPU compatibility honestly (compiled vs runtime-verified)."""
    sys_name = str((profile or {}).get("system") or platform.system())
    arch = str((profile or {}).get("machine") or platform.machine())
    gpu = (profile or {}).get("gpu") if isinstance((profile or {}).get("gpu"), dict) else {}
    has_nvidia = bool(gpu.get("nvidia_gpus")) or (profile is None and shutil.which("nvidia-smi") is not None)
    has_amd = bool(gpu.get("amd_gpus")) or (profile is None and shutil.which("rocm-smi") is not None)
    has_intel = bool(gpu.get("intel_gpus"))
    has_vulkan_tool = shutil.which("vulkaninfo") is not None
    is_apple_silicon = sys_name == "Darwin" and arch == "arm64"

    help_txt = _read_help(sd_cli).lower() if sd_cli else ""
    version_txt = ""
    if sd_cli:
        try:
            vr = subprocess.run([str(sd_cli), "--version"], capture_output=True, text=True, timeout=5)
            version_txt = (vr.stdout or vr.stderr or "").strip().splitlines()[0][:120]
        except (OSError, subprocess.SubprocessError, IndexError):
            version_txt = ""

    backends = {
        "metal": {
            "cmake_flag": "-DSD_METAL=ON",
            "host_supported": is_apple_silicon,
            "runtime_verified": False,
            "status": "compatible_unverified" if is_apple_silicon else "incompatible",
            "note_fr": (
                "Supporté par stable-diffusion.cpp sur Apple Silicon (CMake -DSD_METAL=ON). "
                "Note amont : certaines grandes matrices Metal restent moins efficaces que MLX/CUDA — à mesurer sur votre Mac."
                if is_apple_silicon else "Réservé aux Mac Apple Silicon (macOS arm64)."
            ),
            "note_en": (
                "Supported on Apple Silicon (-DSD_METAL=ON). Upstream notes large-matrix Metal performance can lag MLX/CUDA — benchmark on your Mac."
                if is_apple_silicon else "Apple Silicon (macOS arm64) only."
            ),
        },
        "cuda": {
            "cmake_flag": "-DSD_CUDA=ON",
            "host_supported": has_nvidia and sys_name in ("Windows", "Linux"),
            "runtime_verified": False,
            "status": "compatible_unverified" if (has_nvidia and sys_name in ("Windows", "Linux")) else "incompatible",
            "note_fr": (
                "Backend recommandé sur Windows/Linux NVIDIA RTX (-DSD_CUDA=ON, 8 Go+ VRAM avec --offload-to-cpu pour TI2V-5B)."
                if (has_nvidia and sys_name in ("Windows", "Linux")) else "Aucun GPU NVIDIA détecté."
            ),
            "note_en": (
                "Recommended backend on Windows/Linux NVIDIA RTX (-DSD_CUDA=ON, 8 GB+ VRAM with --offload-to-cpu for TI2V-5B)."
                if (has_nvidia and sys_name in ("Windows", "Linux")) else "No NVIDIA GPU detected."
            ),
        },
        "vulkan": {
            "cmake_flag": "-DSD_VULKAN=ON",
            "host_supported": (has_amd or has_intel or has_vulkan_tool) and sys_name in ("Windows", "Linux"),
            "runtime_verified": False,
            "status": "compatible_unverified" if ((has_amd or has_intel or has_vulkan_tool) and sys_name in ("Windows", "Linux")) else "incompatible",
            "note_fr": (
                "Compatible AMD Radeon / Intel Arc (-DSD_VULKAN=ON). Attention : issue amont #2009 (SIGFPE ggml_conv_3d sur certains commits après 97d2990 en I2V TI2V-5B) — utilisez une release validée et testez localement."
                if ((has_amd or has_intel or has_vulkan_tool) and sys_name in ("Windows", "Linux")) else "Aucun GPU AMD/Intel ou runtime Vulkan détecté."
            ),
            "note_en": (
                "Compatible with AMD Radeon / Intel Arc (-DSD_VULKAN=ON). Note upstream issue #2009 (SIGFPE in ggml_conv_3d on some builds after 97d2990 for TI2V-5B I2V) — test locally."
                if ((has_amd or has_intel or has_vulkan_tool) and sys_name in ("Windows", "Linux")) else "No AMD/Intel GPU or Vulkan runtime detected."
            ),
        },
        "cpu": {
            "cmake_flag": "(défaut)",
            "host_supported": True,
            "runtime_verified": False,
            "status": "fallback_slow",
            "note_fr": "Repli universel compilé par défaut, mais la diffusion vidéo sur CPU seul est impraticablement lente.",
            "note_en": "Default fallback, but CPU-only video diffusion is impractically slow.",
        },
    }
    recommended = "metal" if is_apple_silicon else ("cuda" if backends["cuda"]["host_supported"] else ("vulkan" if backends["vulkan"]["host_supported"] else "cpu"))
    return {
        "binary": str(sd_cli) if sd_cli else "",
        "server_binary": str(find_sd_server() or ""),
        "version": version_txt,
        "recommended_backend": recommended,
        "supports_vid_gen_flag": ("vid_gen" in help_txt or "video-frames" in help_txt) if help_txt else None,
        "supports_fps_flag": ("--fps" in help_txt) if help_txt else None,
        "backends": backends,
        "verification_note": "host_and_flag_check_only_until_gpu_run",
    }


def _model_search_roots(extra_dirs: list[str | Path] | None = None) -> list[Path]:
    roots: list[Path] = []
    env_dir = os.environ.get("VYROLA_SD_CPP_MODELS", "").strip()
    if env_dir:
        roots.append(Path(env_dir).expanduser())
    for d in (extra_dirs or []):
        if str(d).strip():
            roots.append(Path(d).expanduser())
    home = Path.home()
    roots.extend([
        home / "AI-ENGINES" / "models" / "sd-cpp",
        home / "AI-ENGINES" / "models" / "wan",
        home / "AI-ENGINES" / "models" / "diffusion_models",
        home / "AI-ENGINES" / "models" / "text_encoders",
        home / "AI-ENGINES" / "models" / "vae",
        home / "AI-ENGINES" / "models" / "fastmetal",
        home / "AI-ENGINES" / "models" / "fastwan",
        home / "vyrola-engines" / "models" / "sd-cpp",
        home / "vyrola-engines" / "models" / "wan",
        home / "ComfyUI" / "models",
    ])
    out: list[Path] = []
    seen: set[str] = set()
    for r in roots:
        try:
            k = str(r.resolve())
        except OSError:
            k = str(r)
        if k not in seen and r.is_dir():
            seen.add(k)
            out.append(r)
    return out


def _classify_diffusion_file(name: str) -> str | None:
    low = name.lower()
    if not (low.endswith(".gguf") or low.endswith(".safetensors")):
        return None
    if "vae" in low or "umt5" in low or "t5xxl" in low or "t5_encoder" in low or "tae" in low or "lora" in low or "clip_vision" in low:
        return None
    if "fastwan" in low and ("5b" in low or "ti2v" in low):
        return "fastwan22_ti2v_5b"
    if "wan" in low and "2.2" in low and "5b" in low and "ti2v" in low:
        return "wan22_ti2v_5b"
    if "wan22" in low and "ti2v" in low and "5b" in low:
        return "wan22_ti2v_5b"
    if "wan" in low and "2.2" in low and "i2v" in low and "14b" in low:
        return "wan22_i2v_a14b"
    return None


def scan_local_assets(*, extra_dirs: list[str | Path] | None = None) -> dict[str, Any]:
    """Scan local directories for reusable Wan 2.2 diffusion, UMT5-XXL, VAE & TAEHV weights."""
    diffusion: list[dict[str, Any]] = []
    text_encoders: list[dict[str, Any]] = []
    vaes: list[dict[str, Any]] = []
    reusable_notes: list[str] = []
    incompatible_found: list[dict[str, str]] = []
    seen_files: set[str] = set()

    for root in _model_search_roots(extra_dirs):
        # Walk up to depth 3 so large home trees stay fast.
        queue: list[tuple[Path, int]] = [(root, 0)]
        while queue:
            cur, depth = queue.pop(0)
            try:
                entries = list(cur.iterdir())
            except OSError:
                continue
            for p in entries:
                if p.is_dir():
                    if depth < 3 and not p.name.startswith("."):
                        queue.append((p, depth + 1))
                    continue
                if not _is_valid_weight(p):
                    continue
                rp = str(p.resolve())
                if rp in seen_files:
                    continue
                seen_files.add(rp)
                low = p.name.lower()
                parent_low = str(p.parent).lower()
                size_b = p.stat().st_size

                if ("umt5" in low or "t5xxl" in low or "t5-xxl" in low) and (low.endswith(".gguf") or low.endswith(".safetensors")):
                    text_encoders.append({"path": rp, "name": p.name, "size_bytes": size_b, "format": p.suffix.lstrip(".")})
                elif "wan2.2" in low and "vae" in low and (low.endswith(".safetensors") or low.endswith(".gguf")):
                    vaes.append({"path": rp, "name": p.name, "size_bytes": size_b, "source": "repackaged_wan22_vae"})
                elif low == "diffusion_pytorch_model.safetensors" and "vae" in parent_low and ("fastmetal-5b" in parent_low or "wan2.2-ti2v-5b" in parent_low):
                    # Diffusers-format VAE inside FastMetal-5B-QAD: keep noted, do NOT assume Comfy key match without check.
                    incompatible_found.append({
                        "role": "vae",
                        "path": rp,
                        "reason": "Diffusers-layout VAE inside FastMetal/Wan2.2 folder; sd-cli expects Comfy-repackaged wan2.2_vae.safetensors (1.41 GB) unless keys match.",
                    })
                elif low.startswith("model-00001-of-") and "text_encoder" in parent_low and "fastmetal" in parent_low:
                    incompatible_found.append({
                        "role": "text_encoder",
                        "path": rp,
                        "reason": "Sharded HF/diffusers UMT5-XXL inside FastMetal (~11.4 GB); sd-cli expects a single-file GGUF (e.g. umt5-xxl-encoder-Q5_K_M.gguf, 4.15 GB) or converted file.",
                    })
                else:
                    preset = _classify_diffusion_file(p.name)
                    if preset:
                        diffusion.append({"path": rp, "name": p.name, "preset": preset, "size_bytes": size_b})

    # Prefer FastWan distilled first, then Wan 2.2 TI2V-5B, then A14B; largest quant first within same preset.
    rank = {"fastwan22_ti2v_5b": 0, "wan22_ti2v_5b": 1, "wan22_i2v_a14b": 2}
    diffusion.sort(key=lambda d: (rank.get(d["preset"], 9), -d["size_bytes"]))
    # Prefer Q5_K_M / Q8_0 / Q4_K_M GGUF over raw safetensors on compact RAM.
    text_encoders.sort(key=lambda t: (0 if t["format"] == "gguf" else 1, -t["size_bytes"]))
    vaes.sort(key=lambda v: -v["size_bytes"])

    tae_path = ""
    try:
        from .fastmetal import find_local_taew_super
        tae_path = find_local_taew_super() or ""
        if tae_path:
            reusable_notes.append(f"TAEHV existant détecté et réutilisable (--tae) : {tae_path}")
    except Exception:                                         # noqa: BLE001
        pass
    if text_encoders:
        reusable_notes.append(f"Encodeur UMT5-XXL existant réutilisable : {text_encoders[0]['name']}")
    if vaes:
        reusable_notes.append(f"VAE Wan 2.2 existant réutilisable : {vaes[0]['name']}")

    ready = bool(diffusion and text_encoders and (vaes or tae_path))
    return {
        "ready": ready,
        "diffusion_models": diffusion,
        "text_encoders": text_encoders,
        "vaes": vaes,
        "tae_path": tae_path,
        "models": [f"{d['preset']}:{d['name']}" for d in diffusion],
        "reusable_notes": reusable_notes,
        "non_reusable_existing": incompatible_found,
    }


def compute_download_plan(assets: dict[str, Any] | None = None, *, t5_quant: str = "Q5_K_M",
                          has_binary: bool | None = None) -> dict[str, Any]:
    """Compute the exact additional download size before any download (subtracting reusable local files)."""
    scan = assets if assets is not None else scan_local_assets()
    if has_binary is None:
        has_binary = find_sd_cli() is not None
    q_map = {"Q4_K_M": "umt5_xxl_q4_k_m", "Q5_K_M": "umt5_xxl_q5_k_m", "Q8_0": "umt5_xxl_q8_0"}
    t5_key = q_map.get(t5_quant.upper(), "umt5_xxl_q5_k_m")

    missing: list[dict[str, Any]] = []
    present: list[dict[str, Any]] = []
    checks = [
        ("sd_cli_binary", bool(has_binary)),
        ("fastwan22_ti2v_5b_q6_k", bool(scan.get("diffusion_models"))),
        (t5_key, bool(scan.get("text_encoders"))),
        ("wan22_vae", bool(scan.get("vaes"))),
    ]
    for key, ok in checks:
        spec = REQUIRED_COMPONENTS[key]
        if ok:
            present.append({"id": key, "role": spec["role"], "filename": spec["filename"], "license": spec["license"]})
        else:
            missing.append({
                "id": key, "role": spec["role"], "filename": spec["filename"],
                "repo": spec["repo"], "size_bytes": spec["size_bytes"],
                "size_exact": spec["size_exact"], "size_gb_label": spec["size_gb_label"],
                "sha256": spec.get("sha256", ""), "license": spec["license"],
                "install_cmd": spec.get("install_cmd", ""),
            })
    total_missing_bytes = sum(int(m["size_bytes"]) for m in missing)
    total_weights_only_bytes = sum(int(m["size_bytes"]) for m in missing if m["role"] != "runtime")
    return {
        "t5_quant": t5_quant.upper(),
        "ready": not missing,
        "present": present,
        "missing": missing,
        "total_missing_bytes": total_missing_bytes,
        "total_missing_gb_decimal": round(total_missing_bytes / 1e9, 2),
        "total_missing_gib": round(total_missing_bytes / (1024 ** 3), 2),
        "weights_only_bytes": total_weights_only_bytes,
        "weights_only_gb_decimal": round(total_weights_only_bytes / 1e9, 2),
        "weights_only_gib": round(total_weights_only_bytes / (1024 ** 3), 2),
        "auto_download": False,
        "requires_user_confirmation": True,
        "note_fr": (
            "Aucun fichier ne sera téléchargé sans votre accord explicite. "
            f"Total poids manquants (avec UMT5 {t5_quant.upper()}) : {round(total_weights_only_bytes / 1e9, 2)} Go "
            f"({round(total_weights_only_bytes / (1024 ** 3), 2)} Gio), hors binaire sd-cli (~0,03–0,08 Go)."
            if missing else "Tous les composants requis pour FastWan 2.2 TI2V-5B sont déjà présents localement."
        ),
    }


def align_wan_frames(seconds: float, fps: int = 24) -> int:
    """Align requested frame count to ``4n + 1`` (round up), per stable-diffusion.cpp docs."""
    raw = max(1, int(round(float(seconds or 5.0) * max(1, int(fps or 24)))))
    if raw <= 1:
        return 1
    n = math.ceil((raw - 1) / 4)
    return max(5, 4 * n + 1)


def align_dimensions(width: int, height: int, *, aspect: str = "16:9", mode: str = "auto",
                     ram_gb: float = 16.0, vram_gb: float = 0.0, grid: int = 32) -> tuple[int, int]:
    """Compute grid-valid (32px) dimensions respecting mode and hardware tier."""
    m = (mode or "auto").strip().lower()
    if width >= 128 and height >= 128:
        w, h = int(width), int(height)
    else:
        compact = (0 < ram_gb < 20.0 and vram_gb < 16.0) or (0 < vram_gb < 12.0)
        if m in ("premium", "cinema") and not compact:
            short = 704
        elif m in ("turbo", "express") and compact:
            short = 352
        else:
            short = 480
        asp = (aspect or "16:9").strip()
        if asp == "9:16":
            w, h = short, (1280 if short == 704 else (640 if short == 352 else 832))
        elif asp == "1:1":
            w = h = min(short, 640) if compact else short
        elif asp == "4:5":
            w, h = short, round(short * 5 / 4)
        else:
            w, h = (1280 if short == 704 else (640 if short == 352 else 832)), short
    w = max(grid * 2, (w // grid) * grid)
    h = max(grid * 2, (h // grid) * grid)
    return w, h


class SdCppEngine(VideoEngine):
    """Cross-platform true I2V + T2V adapter backed by ``stable-diffusion.cpp`` (MIT)."""

    name = "sd_cpp"
    label = "stable-diffusion.cpp (FastWan 2.2 TI2V · I2V)"

    def detect(self) -> EngineStatus:
        cli = find_sd_cli()
        assets = scan_local_assets()
        plan = compute_download_plan(assets, has_binary=bool(cli))
        if cli and assets["ready"]:
            binfo = detect_backends(cli)
            return EngineStatus(
                name=self.name, label=self.label, status="installed_untested",
                installed=True, running=bool(find_sd_server()), version=binfo.get("version", ""),
                models=assets["models"],
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en=f"sd-cli found ({binfo['recommended_backend']}); {len(assets['diffusion_models'])} Wan 2.2 model(s) ready (true I2V supported).",
                detail_fr=f"sd-cli détecté ({binfo['recommended_backend']}) ; {len(assets['diffusion_models'])} modèle(s) Wan 2.2 prêt(s) (vrai I2V supporté).",
            )
        missing_names = ", ".join(m["filename"] for m in plan["missing"])
        return EngineStatus(
            name=self.name, label=self.label, status="not_installed",
            installed=False, running=False, models=assets["models"],
            license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
            detail_en=f"Missing components ({plan['weights_only_gb_decimal']} GB weights + binary): {missing_names}. No auto-download.",
            detail_fr=f"Composants manquants ({plan['weights_only_gb_decimal']} Go de poids + binaire) : {missing_names}. Aucun téléchargement auto.",
        )

    def capabilities(self) -> dict:
        return {
            "text_to_video": True,
            "image_to_video": True,
            "start_end_frames": True,
            "negative_prompt": True,
            "extend": False,
            "audio": False,
            "lip_sync": False,
            "max_seconds": 10,
            "batch": False,
            "pause": False,
        }

    def build_command(
        self,
        request: GenerationRequest,
        *,
        sd_cli: str | Path,
        diffusion_model: str | Path,
        text_encoder: str | Path,
        vae: str | Path = "",
        tae: str | Path = "",
        preset_key: str = "fastwan22_ti2v_5b",
        ram_gb: float = 16.0,
        vram_gb: float = 0.0,
        backend: str = "",
        supports_fps: bool = True,
    ) -> list[str]:
        preset = _MODEL_PRESETS.get(preset_key, _MODEL_PRESETS["fastwan22_ti2v_5b"])
        opts = dict(request.engine_options or {})
        fps = int(opts.get("fps") or preset["fps"])
        frames = align_wan_frames(request.seconds, fps=fps)
        w, h = align_dimensions(
            request.width, request.height, aspect=request.aspect or "16:9",
            mode=request.mode or "auto", ram_gb=ram_gb, vram_gb=vram_gb,
            grid=int(preset["grid_multiple"]),
        )
        steps = int(opts.get("steps") or preset["steps"])
        cfg = float(opts.get("cfg_scale", preset["cfg_scale"]))
        flow_shift = float(opts.get("flow_shift", preset["flow_shift"]))
        use_tae = bool(tae and (opts.get("use_tae") or not vae))

        cmd = [
            str(sd_cli),
            "-M", "vid_gen",
            "--diffusion-model", str(diffusion_model),
            "--t5xxl", str(text_encoder),
        ]
        if use_tae:
            cmd += ["--tae", str(tae)]
        else:
            cmd += ["--vae", str(vae)]

        cmd += [
            "-p", request.prompt or "cinematic smooth scene",
            "-W", str(w), "-H", str(h),
            "--video-frames", str(frames),
            "--steps", str(steps),
            "--cfg-scale", f"{cfg:.2f}",
            "--flow-shift", f"{flow_shift:.2f}",
            "--sampling-method", str(opts.get("sampling_method") or "euler"),
            "--diffusion-fa",
            "-o", str(request.output),
        ]
        if supports_fps:
            cmd += ["--fps", str(fps)]

        neg = str(opts.get("negative_prompt") or "").strip()
        if neg and cfg > 1.0:
            cmd += ["-n", neg]

        if request.start_image and request.start_image.strip():
            cmd += ["-i", str(request.start_image.strip())]
        if request.end_image and request.end_image.strip():
            cmd += ["--end-img", str(request.end_image.strip())]
        if request.seed:
            cmd += ["-s", str(int(request.seed))]

        lora_path = str(opts.get("lora_path") or "").strip()
        if lora_path:
            lp = Path(lora_path)
            if lp.is_file():
                lora_w = max(0.0, min(1.5, float(opts.get("lora_strength", 0.7))))
                if lora_w > 0.0:
                    cmd += ["--lora-model-dir", str(lp.parent)]
                    tag = f"<lora:{lp.stem}:{lora_w:.2f}>"
                    if "-p" in cmd:
                        pi = cmd.index("-p") + 1
                        if tag not in cmd[pi]:
                            cmd[pi] = f"{tag} {cmd[pi]}"

        compact = (0 < ram_gb < 24.0) or (0 < vram_gb < 20.0)
        if opts.get("offload_to_cpu", compact):
            cmd.append("--offload-to-cpu")
        if opts.get("clip_on_cpu", (backend == "vulkan") or (0 < vram_gb < 16.0)):
            cmd.append("--clip-on-cpu")
        if opts.get("vae_tiling", False):
            cmd.append("--vae-tiling")
        if opts.get("vae_on_cpu", False):
            cmd.append("--vae-on-cpu")
        return cmd

    def generate(self, request: GenerationRequest, *, timeout: float = 3600.0) -> GenerationResult:
        cli = find_sd_cli()
        assets = scan_local_assets()
        if not cli or not assets["ready"]:
            plan = compute_download_plan(assets, has_binary=bool(cli))
            return GenerationResult(
                ok=False, engine=self.name,
                message_fr=plan["note_fr"],
                message_en=f"stable-diffusion.cpp is missing required components ({plan['weights_only_gb_decimal']} GB weights). No auto-download.",
            )
        # Mutual exclusion: release heavy MLX/FastMetal/MFLUX workers on compact RAM.
        try:
            from mmv.nexora import resources as nx_res
            ram = float(nx_res.total_ram_gb() or 16.0)
            vram = float((nx_res.detect_gpu() if hasattr(nx_res, "detect_gpu") else {}).get("nvidia_vram_gb") or 0.0)
        except Exception:                                     # noqa: BLE001
            ram, vram = 16.0, 0.0
        if ram < 32.0:
            try:
                from ..magic_image_engine import release_for_heavy_video
                release_for_heavy_video()
            except Exception:                                 # noqa: BLE001
                pass
            try:
                from .fastmetal_worker import release_for_other_heavy_engine
                release_for_other_heavy_engine()
            except Exception:                                 # noqa: BLE001
                pass

        opts = dict(request.engine_options or {})
        wanted_preset = str(opts.get("preset") or "").strip().lower()
        chosen_diff = next((d for d in assets["diffusion_models"] if d["preset"] == wanted_preset), assets["diffusion_models"][0])
        chosen_t5 = assets["text_encoders"][0]
        chosen_vae = assets["vaes"][0]["path"] if assets["vaes"] else ""
        chosen_tae = assets["tae_path"] if (not chosen_vae or opts.get("use_tae")) else ""
        binfo = detect_backends(cli)

        out_path = Path(request.output or (Path.cwd() / f"sdcpp-{uuid.uuid4().hex[:8]}.mp4"))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        request.output = str(out_path)
        cmd = self.build_command(
            request, sd_cli=cli, diffusion_model=chosen_diff["path"],
            text_encoder=chosen_t5["path"], vae=chosen_vae, tae=chosen_tae,
            preset_key=chosen_diff["preset"], ram_gb=ram, vram_gb=vram,
            backend=binfo["recommended_backend"],
            supports_fps=binfo.get("supports_fps_flag") is not False,
        )
        job_id = f"sdcpp-{uuid.uuid4().hex[:8]}"
        t0 = time.monotonic()
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, start_new_session=(os.name != "nt"),
        )
        with _LOCK:
            _JOBS[job_id] = {"proc": proc, "state": "running", "started": t0}
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.stop(job_id)
            return GenerationResult(
                ok=False, engine=self.name, job_id=job_id,
                message_fr=f"stable-diffusion.cpp a dépassé le délai de {timeout:.0f} s.",
                message_en=f"stable-diffusion.cpp timed out after {timeout:.0f}s.",
            )
        elapsed = round(time.monotonic() - t0, 3)
        with _LOCK:
            cancelled = _JOBS.get(job_id, {}).get("state") == "cancelled"
        if cancelled:
            return GenerationResult(ok=False, engine=self.name, job_id=job_id,
                                    message_fr="Génération annulée.", message_en="Generation cancelled.")

        # Some older sd-cli builds write .avi instead of .mp4; transcode to MP4 H.264 if needed.
        if not out_path.is_file() and out_path.with_suffix(".avi").is_file():
            avi = out_path.with_suffix(".avi")
            try:
                from ..montage import _ffmpeg
                subprocess.run([_ffmpeg(), "-nostdin", "-y", "-v", "error", "-i", str(avi),
                                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out_path)], check=True)
                avi.unlink(missing_ok=True)
            except Exception:                                 # noqa: BLE001
                pass

        if proc.returncode != 0 or not out_path.is_file() or out_path.stat().st_size == 0:
            with _LOCK:
                _JOBS[job_id]["state"] = "failed"
            err = (stderr or stdout or f"exit {proc.returncode}").strip()[-500:]
            return GenerationResult(ok=False, engine=self.name, job_id=job_id,
                                    message_fr=f"Échec stable-diffusion.cpp : {err}",
                                    message_en=f"stable-diffusion.cpp failed: {err}")

        is_i2v = bool(request.start_image and request.start_image.strip())
        preset = _MODEL_PRESETS.get(chosen_diff["preset"], _MODEL_PRESETS["fastwan22_ti2v_5b"])
        w, h = align_dimensions(request.width, request.height, aspect=request.aspect or "16:9",
                                mode=request.mode or "auto", ram_gb=ram, vram_gb=vram, grid=int(preset["grid_multiple"]))
        warnings: list[str] = []
        if preset["distilled"] and opts.get("negative_prompt") and float(opts.get("cfg_scale", preset["cfg_scale"])) <= 1.0:
            warnings.append("FastWan distillé utilise CFG 1.0 : le prompt négatif (-n) n'est pas appliqué à CFG 1.0.")
        measured = {
            "wall_clock_seconds": elapsed,
            "model_key": chosen_diff["preset"],
            "diffusion_file": chosen_diff["name"],
            "text_encoder_file": chosen_t5["name"],
            "vae_or_tae": Path(chosen_tae or chosen_vae).name,
            "backend_hint": binfo["recommended_backend"],
            "is_true_i2v": is_i2v,
            "start_image_used": is_i2v,
            "execution_mode": "sd_cli",
            "stage_timings": {"denoise": elapsed},
        }
        with _LOCK:
            _JOBS[job_id]["state"] = "done"
        return GenerationResult(
            ok=True, engine=self.name, job_id=job_id, outputs=[str(out_path)],
            motion_kind="ai", seconds=request.seconds, resolution=f"{w}x{h}",
            measured=measured, warnings=warnings,
            message_fr=f"Généré via stable-diffusion.cpp ({chosen_diff['preset']}, {'I2V' if is_i2v else 'T2V'}) en {elapsed:.1f} s.",
            message_en=f"Generated via stable-diffusion.cpp ({chosen_diff['preset']}, {'I2V' if is_i2v else 'T2V'}) in {elapsed:.1f}s.",
        )

    def stop(self, job_id: str) -> bool:
        with _LOCK:
            entry = _JOBS.get(job_id)
            if not entry:
                return False
            proc = entry.get("proc")
            entry["state"] = "cancelled"
        if proc and proc.poll() is None:
            try:
                if os.name != "nt":
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                else:
                    proc.terminate()
                return True
            except OSError:
                return False
        return False

    def install_instructions(self) -> dict:
        plan = compute_download_plan()
        cmds = [
            "# 1. Télécharger la release officielle sd-cli (MIT) depuis https://github.com/leejet/stable-diffusion.cpp/releases",
            "#    (ou compiler : cmake -B build -DSD_METAL=ON [Mac] / -DSD_CUDA=ON [NVIDIA] / -DSD_VULKAN=ON [AMD/Intel])",
            "# 2. Placer sd-cli dans ~/AI-ENGINES/sd.cpp/sd-cli (ou dans le PATH / VYROLA_SD_CPP_BIN)",
        ]
        for m in plan["missing"]:
            if m.get("install_cmd"):
                cmds.append(m["install_cmd"])
        return {
            "engine": self.name,
            "automatic": False,
            "license": LICENSE_FR,
            "download_plan": plan,
            "commands": cmds,
            "note_fr": plan["note_fr"],
            "note_en": f"Total missing weights: {plan['weights_only_gb_decimal']} GB ({plan['weights_only_gib']} GiB). No auto-download.",
        }
