"""Dual-platform compatibility matrix, NVIDIA readiness & path safety (Chantier 3)."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from .video_engines.fastwan import inspect_nvidia_gpu

VALID_STATUSES = {"testé", "simulé", "non testé", "non applicable"}

_COMPAT_ROWS: list[dict[str, str]] = [
    {"feature_fr": "Interface Web & 12 langues (RTL arabe)", "mac_m2_16gb": "non testé", "windows_nvidia": "non testé", "linux_cpu_sandbox": "testé"},
    {"feature_fr": "Animation caméra FFmpeg (sans IA) & montage -c copy", "mac_m2_16gb": "non testé", "windows_nvidia": "non testé", "linux_cpu_sandbox": "testé"},
    {"feature_fr": "Upscale Lanczos passe unique (FFmpeg)", "mac_m2_16gb": "non testé", "windows_nvidia": "non testé", "linux_cpu_sandbox": "testé"},
    {"feature_fr": "Encodage matériel VideoToolbox (macOS)", "mac_m2_16gb": "non testé", "windows_nvidia": "non applicable", "linux_cpu_sandbox": "non applicable"},
    {"feature_fr": "Encodage matériel NVENC (h264/hevc)", "mac_m2_16gb": "non applicable", "windows_nvidia": "non testé", "linux_cpu_sandbox": "non applicable"},
    {"feature_fr": "Vidéo IA FastMetal-QAD (MLX, worker persistant)", "mac_m2_16gb": "non testé", "windows_nvidia": "non applicable", "linux_cpu_sandbox": "simulé"},
    {"feature_fr": "Vidéo IA FastWan / FastVideo (CUDA / WSL2)", "mac_m2_16gb": "non applicable", "windows_nvidia": "non testé", "linux_cpu_sandbox": "simulé"},
    {"feature_fr": "Vidéo IA WanGP (natif Windows, bridge JSON)", "mac_m2_16gb": "non applicable", "windows_nvidia": "non testé", "linux_cpu_sandbox": "simulé"},
    {"feature_fr": "Vidéo IA sd.cpp (FastWan 2.2 TI2V-5B I2V)", "mac_m2_16gb": "non testé", "windows_nvidia": "non testé", "linux_cpu_sandbox": "simulé"},
    {"feature_fr": "Vidéo IA LightX2V (CUDA optionnel)", "mac_m2_16gb": "non applicable", "windows_nvidia": "non testé", "linux_cpu_sandbox": "simulé"},
    {"feature_fr": "Profil TURBO / garde --compile / FPS réduit + RIFE", "mac_m2_16gb": "non testé", "windows_nvidia": "non testé", "linux_cpu_sandbox": "testé"},
    {"feature_fr": "Découpe scènes > 3 s & extraction dernière frame", "mac_m2_16gb": "non testé", "windows_nvidia": "non testé", "linux_cpu_sandbox": "testé"},
    {"feature_fr": "Bench A/B tools/bench-speed.py (JSON + HTML)", "mac_m2_16gb": "non testé", "windows_nvidia": "non testé", "linux_cpu_sandbox": "testé"},
    {"feature_fr": "LoRA : préparation dataset, QC, manifeste DROITS", "mac_m2_16gb": "non testé", "windows_nvidia": "non testé", "linux_cpu_sandbox": "testé"},
    {"feature_fr": "LoRA : inférence .safetensors (sd_cpp/fastwan/wangp)", "mac_m2_16gb": "non testé", "windows_nvidia": "non testé", "linux_cpu_sandbox": "simulé"},
    {"feature_fr": "LoRA : inférence sur FastMetal-QAD MLX", "mac_m2_16gb": "non applicable", "windows_nvidia": "non applicable", "linux_cpu_sandbox": "non applicable"},
    {"feature_fr": "Rendu cloud optionnel RunPod (désactivé par défaut)", "mac_m2_16gb": "non testé", "windows_nvidia": "non testé", "linux_cpu_sandbox": "simulé"},
]


def compatibility_matrix() -> list[dict[str, str]]:
    """Return the honest per-platform compatibility table (tested / simulated / not tested)."""
    return [dict(r) for r in _COMPAT_ROWS]


def check_path_safety(path: str | Path, *, assume_windows: bool | None = None) -> dict[str, Any]:
    """Check spaces, accents, and Windows MAX_PATH (260 chars) hazards."""
    s = str(path)
    is_win = (os.name == "nt") if assume_windows is None else bool(assume_windows)
    warnings: list[str] = []
    has_spaces = " " in s
    has_non_ascii = any(ord(ch) > 127 for ch in s)
    length = len(s)
    if length >= 240:
        warnings.append(
            f"Chemin très long ({length} caractères). Sur Windows sans LongPathsEnabled, "
            "les fichiers dépassant 260 caractères échouent : déplacez VYROLA vers ex. C:\\vyrola\\."
        )
    if is_win and has_spaces:
        warnings.append("Le chemin contient des espaces : VYROLA protège ses arguments FFmpeg, mais certains scripts tiers Python/WSL préfèrent un chemin sans espace.")
    if is_win and has_non_ascii:
        warnings.append("Le chemin contient des caractères accentués : privilégiez un dossier ASCII (ex. C:\\vyrola\\) pour les modèles et LoRA.")
    return {
        "path": s, "length": length, "has_spaces": has_spaces, "has_non_ascii": has_non_ascii,
        "long_path_risk": length >= 240, "ok": length < 240, "warnings": warnings,
    }


def evaluate_nvidia_readiness(nv: dict[str, Any] | None = None) -> dict[str, Any]:
    """Evaluate NVIDIA GPU/VRAM/driver/CUDA readiness with explicit fallback to FFmpeg-only."""
    info = inspect_nvidia_gpu() if nv is None else dict(nv)
    if not info.get("has_nvidia"):
        return {
            "compatible": False, "recommended_engine": "ffmpeg_motion", "fallback_engine": "ffmpeg_motion",
            "vram_gb": 0.0, "driver_version": "", "cuda_version": "", "precision": "cpu",
            "message_fr": "Aucun GPU NVIDIA détecté (ou pilote/nvidia-smi absent). Repli propre vers le mode FFmpeg sans IA (ou FastMetal sur Mac).",
            "message_en": "No NVIDIA GPU detected (or driver/nvidia-smi missing). Clean fallback to FFmpeg-only mode.",
        }
    vram = float(info.get("vram_gb") or 0.0)
    sm = int(info.get("compute_sm") or 0)
    drv = str(info.get("driver_version") or "")
    cuda = str(info.get("cuda_version") or "")
    prec = "fp8" if sm >= 89 else ("bf16" if sm >= 80 else "fp16")
    if vram < 8.0:
        return {
            "compatible": False, "recommended_engine": "ffmpeg_motion", "fallback_engine": "ffmpeg_motion",
            "vram_gb": vram, "compute_sm": sm, "driver_version": drv, "cuda_version": cuda, "precision": prec,
            "message_fr": f"VRAM NVIDIA insuffisante ({vram} Go < 8 Go minimum pour la vidéo IA locale). Repli vers FFmpeg sans IA ou rendu cloud optionnel.",
            "message_en": f"Insufficient NVIDIA VRAM ({vram} GB < 8 GB minimum for local AI video). Fallback to FFmpeg-only or optional cloud.",
        }
    if sm and sm < 70:
        return {
            "compatible": False, "recommended_engine": "ffmpeg_motion", "fallback_engine": "ffmpeg_motion",
            "vram_gb": vram, "compute_sm": sm, "driver_version": drv, "cuda_version": cuda, "precision": "fp16",
            "message_fr": f"Architecture GPU NVIDIA trop ancienne (sm{sm} < sm70). Repli vers FFmpeg sans IA.",
            "message_en": f"NVIDIA GPU architecture too old (sm{sm} < sm70). Fallback to FFmpeg-only.",
        }
    rec = "fastwan" if (info.get("is_wsl") or os.name != "nt") else "sd_cpp"
    tier = "TURBO / 1.3B recommandé (8–15 Go VRAM)" if vram < 16.0 else (
        "1.3B & 5B OK ; 14B/LoRA limite (16–23 Go VRAM)" if vram < 24.0 else "1.3B / 5B / 14B & entraînement LoRA OK (≥ 24 Go VRAM)"
    )
    return {
        "compatible": True, "recommended_engine": rec, "fallback_engine": "ffmpeg_motion",
        "vram_gb": vram, "compute_sm": sm, "driver_version": drv, "cuda_version": cuda,
        "precision": prec, "supports_fp8": sm >= 89, "supports_bf16": sm >= 80,
        "tier_fr": tier,
        "message_fr": f"GPU NVIDIA détecté ({vram} Go VRAM, sm{sm}, pilote {drv or '?'}, CUDA {cuda or '?'}, précision auto {prec.upper()}). {tier}.",
        "message_en": f"NVIDIA GPU detected ({vram} GB VRAM, sm{sm}, driver {drv or '?'}, CUDA {cuda or '?'}, auto precision {prec.upper()}).",
    }
