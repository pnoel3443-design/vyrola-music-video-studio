"""Local AI image generation adapter (``mflux`` & optional ComfyUI).

Used by **MAGIC SMART IMAGE-TO-VIDEO** (``T2I → I2V`` and ``MAGIC EXPRESS``).
Commercial-safe defaults ONLY (primary Hugging Face cards verified Dec 2026):
- ``flux2-klein-4b`` (``black-forest-labs/FLUX.2-klein-4B``, **Apache-2.0** —
  ⚠️ the 9B variant is non-commercial and is explicitly **excluded**).
- ``z-image-turbo`` (``Tongyi-MAI/Z-Image-Turbo``, **Apache-2.0**, 8 steps).

Honesty rules:
- Never generates a fake Pillow placeholder pretending to be an AI image.
- Never silently triggers a multi-GB Hugging Face download unless
  ``allow_download=True`` is explicitly confirmed by the user.
- Runs with ``HF_HUB_OFFLINE=1`` by default.
"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

IMAGE_MODELS: dict[str, dict[str, Any]] = {
    "flux2_klein_4b": {
        "name": "FLUX.2 [klein] 4B",
        "repo": "black-forest-labs/FLUX.2-klein-4B",
        "mflux_cli": "mflux-generate-flux2",
        "mflux_edit_cli": "mflux-generate-flux2-edit",
        "mflux_model_arg": "flux2-klein-4b",
        "default_steps": 4,
        "quantize": 4,
        "size_gb_4bit": 4.6,
        "supports_edit": True,
        "supports_negative": False,
        "license": "Apache-2.0 (4B only)",
        "commercial_status": "ok",
    },
    "z_image_turbo": {
        "name": "Z-Image-Turbo (6B)",
        "repo": "Tongyi-MAI/Z-Image-Turbo",
        "mflux_cli": "mflux-generate-z-image-turbo",
        "mflux_edit_cli": "",
        "mflux_model_arg": "",
        "default_steps": 8,
        "quantize": 4,
        "size_gb_4bit": 6.7,
        "supports_edit": False,
        "supports_negative": False,
        "license": "Apache-2.0",
        "commercial_status": "ok",
    },
}

EXCLUDED_MODEL_TOKENS = ("klein-9b", "flux.1-dev", "flux1-dev", "qwen-image", "flux-3", "flux3")


def _find_mflux_cli(binary: str) -> str | None:
    found = shutil.which(binary)
    if found:
        return found
    for base in (
        Path.home() / "AI-ENGINES" / "mflux" / ".venv" / "bin",
        Path.home() / "vyrola-engines" / "mflux" / ".venv" / "bin",
        Path.home() / ".local" / "bin",
    ):
        cand = base / binary
        if cand.is_file():
            return str(cand)
    return None


def _comfy_reachable(url: str = "http://127.0.0.1:8188") -> bool:
    try:
        from .diagnostics import _http_ok
        return _http_ok(url.rstrip("/") + "/system_stats", timeout=0.6)
    except Exception:                                         # noqa: BLE001
        return False


def detect_image_engines() -> dict[str, Any]:
    """Honestly report available local AI image generators (never optimistic)."""
    is_mac_arm = sys.platform == "darwin" and platform.machine() == "arm64"
    mflux_bins = {
        key: _find_mflux_cli(spec["mflux_cli"])
        for key, spec in IMAGE_MODELS.items()
    }
    mflux_ready = is_mac_arm and any(mflux_bins.values())
    comfy_ready = _comfy_reachable()

    engines = [
        {
            "id": "mflux",
            "label": "mflux (Apple Silicon MLX)",
            "installed": mflux_ready,
            "status": "installed_untested" if mflux_ready else ("incompatible" if not is_mac_arm else "not_installed"),
            "license": "MIT (code); FLUX.2-klein-4B & Z-Image-Turbo weights Apache-2.0",
            "available_models": [k for k, v in mflux_bins.items() if v],
            "binaries": {k: v for k, v in mflux_bins.items() if v},
            "detail_fr": ("mflux détecté sur Apple Silicon (CLI MLX locale)." if mflux_ready else
                          "mflux requiert macOS Apple Silicon (MLX)." if not is_mac_arm else
                          "mflux non installé (optionnel : `uv tool install mflux`)."),
            "detail_en": ("mflux detected on Apple Silicon (local MLX CLI)." if mflux_ready else
                          "mflux requires macOS Apple Silicon (MLX)." if not is_mac_arm else
                          "mflux not installed (optional: `uv tool install mflux`)."),
        },
        {
            "id": "comfyui",
            "label": "ComfyUI (API HTTP locale)",
            "installed": comfy_ready,
            "status": "installed_untested" if comfy_ready else "not_installed",
            "license": "GPL-3.0 (installation externe uniquement)",
            "url": "http://127.0.0.1:8188",
            "detail_fr": "ComfyUI joignable localement." if comfy_ready else "ComfyUI non joignable sur 127.0.0.1:8188.",
            "detail_en": "ComfyUI reachable locally." if comfy_ready else "ComfyUI not reachable on 127.0.0.1:8188.",
        },
    ]
    return {
        "available": mflux_ready or comfy_ready,
        "engines": engines,
        "models": IMAGE_MODELS,
        "excluded_note_fr": "Les variantes non commerciales (ex. FLUX.2-klein-9B, FLUX.1-dev) sont explicitement exclues.",
        "excluded_note_en": "Non-commercial variants (e.g. FLUX.2-klein-9B, FLUX.1-dev) are explicitly excluded.",
    }


def _round16(val: int) -> int:
    return max(256, int(round(int(val) / 16)) * 16)


def validate_image_composition(image_path: str | Path) -> dict[str, Any]:
    """Lightweight Pillow pixel check (resolution, brightness, contrast, blur/edge energy).

    Honest technical QA — NOT a semantic VLM check. Catches corrupt, blank,
    near-black, overexposed, or severely soft images before animating them.
    """
    p = Path(image_path)
    if not p.is_file() or p.stat().st_size == 0:
        return {"ok": False, "reason_fr": "Image introuvable ou vide.", "reason_en": "Image missing or empty."}
    try:
        import numpy as np
        from PIL import Image, ImageFilter
        with Image.open(p) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            gray = rgb.resize((min(320, w), min(320, h))).convert("L")
            arr = np.asarray(gray, dtype=np.float32)
            mean_luma = float(arr.mean())
            std_luma = float(arr.std())
            edges = np.asarray(gray.filter(ImageFilter.FIND_EDGES), dtype=np.float32)
            edge_mean = float(edges.mean())
    except Exception as exc:                                  # noqa: BLE001
        return {"ok": False, "reason_fr": f"Image illisible : {exc}", "reason_en": f"Unreadable image: {exc}"}

    warnings_fr: list[str] = []
    warnings_en: list[str] = []
    if w < 256 or h < 256:
        warnings_fr.append(f"Résolution faible ({w}×{h}).")
        warnings_en.append(f"Low resolution ({w}x{h}).")
    if mean_luma < 14.0:
        warnings_fr.append("Image très sombre / quasi noire.")
        warnings_en.append("Image is very dark / near black.")
    elif mean_luma > 242.0:
        warnings_fr.append("Image surexposée / quasi blanche.")
        warnings_en.append("Image is overexposed / near white.")
    if std_luma < 8.0:
        warnings_fr.append("Contraste très faible (image quasi uniforme).")
        warnings_en.append("Very low contrast (nearly flat image).")
    if edge_mean < 3.5:
        warnings_fr.append("Détails / netteté faibles.")
        warnings_en.append("Low edge sharpness / detail.")
    return {
        "ok": True,
        "quality_ok": len(warnings_fr) == 0,
        "width": w, "height": h,
        "mean_luma": round(mean_luma, 1),
        "std_luma": round(std_luma, 1),
        "edge_energy": round(edge_mean, 2),
        "warnings_fr": warnings_fr,
        "warnings_en": warnings_en,
        "check_type": "technical_pixel_only",
    }


def generate_image(
    prompt: str,
    output_path: str | Path,
    *,
    model_id: str = "flux2_klein_4b",
    width: int = 1024,
    height: int = 576,
    steps: int | None = None,
    seed: int = 0,
    quantize: int = 4,
    reference_image: str | Path | None = None,
    low_ram: bool = False,
    allow_download: bool = False,
    timeout: float = 600.0,
) -> dict[str, Any]:
    """Generate (or edit with FLUX.2-klein-4B) one local AI image using ``mflux``."""
    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        raise ValueError("A non-empty prompt is required")
    low_id = (model_id or "").strip().lower()
    if any(tok in low_id for tok in EXCLUDED_MODEL_TOKENS):
        raise ValueError(f"Model '{model_id}' is excluded due to non-commercial/restricted license.")
    spec = IMAGE_MODELS.get(low_id)
    if not spec:
        raise ValueError(f"Unknown or unsupported commercial image model: {model_id}")

    status = detect_image_engines()
    mflux_info = next((e for e in status["engines"] if e["id"] == "mflux"), {})
    ref_path = Path(reference_image).expanduser().resolve() if reference_image else None
    use_edit = bool(ref_path and ref_path.is_file() and spec.get("supports_edit"))
    cli = _find_mflux_cli(spec["mflux_edit_cli"]) if use_edit and spec.get("mflux_edit_cli") else None
    if not cli:
        use_edit = False
        cli = (mflux_info.get("binaries") or {}).get(low_id)
    if not mflux_info.get("installed") or not cli:
        return {
            "ok": False,
            "engine": "mflux",
            "is_ai_image": False,
            "message_fr": (f"Aucun générateur d'image IA local prêt pour {spec['name']}. "
                           "Importez votre propre image ou installez mflux (Mac Apple Silicon)."),
            "message_en": (f"No local AI image generator ready for {spec['name']}. "
                           "Import your own image or install mflux (Apple Silicon Mac)."),
        }

    out = Path(output_path).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    w, h = _round16(width), _round16(height)
    n_steps = int(steps or spec["default_steps"])
    cmd = [cli, "--prompt", clean_prompt, "--width", str(w), "--height", str(h),
           "--steps", str(n_steps), "--quantize", str(int(quantize or spec["quantize"])),
           "--output", str(out)]
    if spec.get("mflux_model_arg"):
        cmd += ["--model", spec["mflux_model_arg"]]
    if use_edit and ref_path:
        cmd += ["--image-paths", str(ref_path)]
    if low_ram:
        if low_id == "flux2_klein_4b":
            cmd.append("--small-text-encoder")
        cmd.append("--low-ram")
    if seed:
        cmd += ["--seed", str(int(seed))]

    env = dict(os.environ)
    if not allow_download:
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"

    started = time.monotonic()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "engine": "mflux", "message_fr": f"Génération image expirée ({timeout:.0f} s).",
                "message_en": f"Image generation timed out ({timeout:.0f}s)."}
    except OSError as exc:
        return {"ok": False, "engine": "mflux", "message_fr": f"Erreur mflux : {exc}",
                "message_en": f"mflux error: {exc}"}

    elapsed = round(time.monotonic() - started, 2)
    if proc.returncode != 0 or not out.is_file() or out.stat().st_size == 0:
        err = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()[-400:]
        hint = " (Poids absents localement : confirmez le téléchargement avec allow_download=True.)" if (
            not allow_download and ("offline" in err.lower() or "local" in err.lower() or "not found" in err.lower())
        ) else ""
        return {"ok": False, "engine": "mflux", "seconds": elapsed,
                "message_fr": f"Échec mflux : {err}{hint}", "message_en": f"mflux failed: {err}{hint}"}
    return {
        "ok": True,
        "engine": "mflux",
        "model_id": low_id,
        "is_ai_image": True,
        "used_edit": use_edit,
        "output": str(out),
        "width": w, "height": h,
        "steps": n_steps,
        "render_seconds": elapsed,
        "bytes": out.stat().st_size,
        "validation": validate_image_composition(out),
    }
