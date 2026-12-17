"""Magic Smart Install (§13) — hardware-tailored install plan with zero auto-downloads.

Shows exact approximate download size, required free disk space, hardware
compatibility, licence, features, and whether files already exist locally
before ANY download happens. Supports SHA-256 integrity verification and
resumable commands (``hf download`` / ``curl -C -``) for macOS, Linux & Windows.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from . import diagnostics, models_registry
from .video_engines import all_engines, machine_profile


def verify_sha256(path: str | Path, expected_hex: str) -> dict:
    """Verify integrity of a downloaded file without loading it all into RAM."""
    target = Path(path).expanduser()
    if not target.is_file():
        return {"ok": False, "error": "File not found", "path": str(target)}
    expected = (expected_hex or "").strip().lower()
    if not expected:
        return {"ok": False, "error": "Expected SHA-256 hex digest is required"}
    digest = hashlib.sha256()
    with target.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    actual = digest.hexdigest()
    return {"ok": actual == expected, "actual": actual, "expected": expected,
            "bytes": target.stat().st_size, "path": str(target)}


def build_install_plan(home: str | Path | None = None, *, report: dict | None = None) -> dict:
    """Compute the personalized, honest install plan for the detected machine."""
    rep = report or diagnostics.run_diagnostics(home)
    profile = machine_profile(rep)
    family = profile["family"]
    ram_gb = float(rep.get("ram_gb") or 0.0)
    gpu = rep.get("gpu") or {}
    vram_gb = float(gpu.get("nvidia_vram_gb") or 0.0)
    is_mac = bool(gpu.get("apple_silicon"))
    effective_mem = ram_gb if is_mac else (vram_gb if vram_gb > 0 else ram_gb)
    disk_free = float(rep.get("disk_free_gb") or 0.0)
    home_path = Path(home).expanduser() if home else None

    recommended: list[dict] = []
    skipped: list[dict] = []

    for model in models_registry.list_models(home_path, include_blocked=False)["models"]:
        families = model.get("families") or []
        is_llm = model.get("engine") == "ollama"
        mem_needed = float(model.get("memory_gb") or 0.0)
        disk_needed = float(model.get("disk_gb") or 0.0)
        compat_family = family in families
        fits_mem = (ram_gb >= mem_needed - 0.5) if (is_llm or is_mac) else (
            (vram_gb >= mem_needed - 0.5) if vram_gb > 0 else False
        )
        fits_disk = disk_free >= disk_needed
        entry = {
            **model,
            "fits_family": compat_family,
            "fits_memory": fits_mem,
            "fits_disk": fits_disk,
            "already_present": bool(model.get("downloaded")),
            "requires_confirmation": True,
        }
        if compat_family and fits_mem:
            entry["status_fr"] = "Déjà présent (réutilisé)" if entry["already_present"] else (
                "Recommandé" if fits_disk else f"Espace disque insuffisant ({disk_free:.1f}/{disk_needed:.0f} Go)"
            )
            entry["status_en"] = "Already present (reused)" if entry["already_present"] else (
                "Recommended" if fits_disk else f"Not enough disk space ({disk_free:.1f}/{disk_needed:.0f} GB)"
            )
            recommended.append(entry)
        else:
            reason_fr = "OS/GPU incompatible" if not compat_family else f"Mémoire insuffisante ({effective_mem:.1f}/{mem_needed:.0f} Go)"
            reason_en = "Incompatible OS/GPU" if not compat_family else f"Insufficient memory ({effective_mem:.1f}/{mem_needed:.0f} GB)"
            entry["skip_reason_fr"] = reason_fr
            entry["skip_reason_en"] = reason_en
            skipped.append(entry)

    engine_steps = [
        {**eng.install_instructions(), "status": eng.detect().status}
        for eng in all_engines()
    ]

    total_download_gb = round(sum(float(m["size_gb"]) for m in recommended if not m["already_present"]), 1)
    total_disk_gb = round(sum(float(m["disk_gb"]) for m in recommended if not m["already_present"]), 1)

    return {
        "machine": profile,
        "ram_gb": ram_gb,
        "vram_gb": vram_gb,
        "disk_free_gb": disk_free,
        "recommended_models": recommended,
        "skipped_models": skipped,
        "engine_install": engine_steps,
        "total_download_gb": total_download_gb,
        "total_disk_needed_gb": total_disk_gb,
        "auto_download": False,
        "note_fr": ("Aucun téléchargement n'est lancé sans votre accord explicite. "
                    "Seuls les composants réellement compatibles avec votre machine sont recommandés."),
        "note_en": ("No download starts without your explicit approval. "
                    "Only components compatible with your detected hardware are recommended."),
    }
