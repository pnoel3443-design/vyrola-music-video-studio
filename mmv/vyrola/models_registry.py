"""Magic Model Manager — model registry with full disclosure before download.

**No automatic downloads.** Every model is listed with its function, total
size, licence, hardware compatibility, memory needs, disk needs, known
performance and OUR test status. A download happens only after explicit
confirmation, into a shared model folder (to avoid duplicates across projects
and apps of the NEXORA family).
"""
from __future__ import annotations

from pathlib import Path

from mmv.storage import read_json, write_json

# Registry entries — sizes and licences verified on official model cards
# (Dec 2026). Test status is OURS: honest "not tested" until we ran it.
MODEL_REGISTRY = [
    {
        "id": "wan22_ti2v_5B",
        "name": "Wan 2.2 TI2V-5B",
        "function_en": "Text/image to video (start frame, 720p-class)",
        "function_fr": "Texte/image vers vidéo (image de départ, classe 720p)",
        "size_gb": 17, "license": "Apache 2.0",
        "compat_en": "WanGP (NVIDIA GTX 10XX+, AMD RDNA 2-4); 6-8 GB VRAM quantized",
        "compat_fr": "WanGP (NVIDIA GTX 10XX+, AMD RDNA 2-4) ; 6-8 Go VRAM quantifié",
        "memory_gb": 8, "disk_gb": 20,
        "test_status": "not_tested",
    },
    {
        "id": "ltx_2_5",
        "name": "LTX-2.5 (Lightricks)",
        "function_en": "Image-to-video with start & end frames, extend, audio",
        "function_fr": "Image vers vidéo avec images de début/fin, extension, audio",
        "size_gb": 20, "license": "LTX-2.x Community Licence",
        "compat_en": "Phosphene (Apple Silicon 16 GB+); WanGP",
        "compat_fr": "Phosphene (Apple Silicon 16 Go+) ; WanGP",
        "memory_gb": 16, "disk_gb": 25,
        "test_status": "not_tested",
    },
    {
        "id": "minimax_h3",
        "name": "MiniMax H3 / Hailuo H3",
        "function_en": "Image-to-video, lip-sync, keyframes",
        "function_fr": "Image vers vidéo, lip-sync, images clés",
        "size_gb": 24, "license": "MiniMax H3 Community Licence",
        "compat_en": "Phosphene / WanGP — LICENCE EXCLUDES EU, UK, South Korea, US",
        "compat_fr": "Phosphene / WanGP — LICENCE EXCLUANT UE, R.-U., Corée du Sud, États-Unis",
        "memory_gb": 16, "disk_gb": 30,
        "test_status": "not_tested",
        "warning_en": "Not licensed for the European Union — do not use in France.",
        "warning_fr": "Non licencié pour l'Union européenne — à ne pas utiliser en France.",
    },
    {
        "id": "cogvideox_5b_i2v",
        "name": "CogVideoX-5B I2V",
        "function_en": "Image-to-video (6 s, 720×480)",
        "function_fr": "Image vers vidéo (6 s, 720×480)",
        "size_gb": 11, "license": "CogVideoX LICENSE (free incl. commercial with credit)",
        "compat_en": "ComfyUI (diffusers); 12 GB VRAM",
        "compat_fr": "ComfyUI (diffusers) ; 12 Go VRAM",
        "memory_gb": 12, "disk_gb": 15,
        "test_status": "not_tested",
    },
]


def shared_models_dir(home: Path) -> Path:
    directory = Path(home) / "models-shared"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def list_models(home: Path | None = None) -> dict:
    entries = [dict(entry) for entry in MODEL_REGISTRY]
    directory = shared_models_dir(home) if home else None
    if directory:
        present = {path.name for path in directory.iterdir()} if directory.is_dir() else set()
        for entry in entries:
            entry["downloaded"] = entry["id"] in present
    return {"models": entries,
            "policy_en": ("VYROLA never downloads models automatically. A download needs your explicit "
                          "confirmation and uses the shared model folder."),
            "policy_fr": ("VYROLA ne télécharge jamais les modèles automatiquement. Un téléchargement "
                          "demande votre confirmation explicite et utilise le dossier de modèles partagé.")}


def confirm_download(home: Path, model_id: str, confirmed: bool) -> dict:
    """Only an explicit confirmation may start a download — and we don't run
    downloads from the studio; we hand the user the engine's own downloader."""
    entry = next((model for model in MODEL_REGISTRY if model["id"] == model_id), None)
    if not entry:
        raise ValueError("Unknown model")
    if not confirmed:
        raise ValueError("Explicit confirmation is required before any model download")
    record = read_json(Path(home) / "vyrola" / "model-confirmed.json") or {}
    record[model_id] = {"confirmed": True, "size_gb": entry["size_gb"], "license": entry["license"]}
    write_json(Path(home) / "vyrola" / "model-confirmed.json", record)
    return {"model_id": model_id, "confirmed": True,
            "next_en": "Use the engine's own downloader (WanGP / Phosphene / ComfyUI) — VYROLA stays download-free.",
            "next_fr": "Utilisez le téléchargeur du moteur (WanGP / Phosphene / ComfyUI) — VYROLA reste sans téléchargement."}
