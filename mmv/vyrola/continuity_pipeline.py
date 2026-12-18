"""MAGIC CONTINUITY ENGINE — true 8-step visual identity pipeline (Lot B Phase 4).

Why this module exists:
- Real MacBook Air M2 testing showed that ``FastMetal-5B-QAD`` (T2V-only on MLX)
  generates *different* vehicles (rims, headlights, grilles, decors) across
  adjacent scenes even when text prompts and seeds are repeated.
- Text repetition and seeds alone **cannot** guarantee subject identity in T2V.

The 8-step pipeline:
1. ``master_image``      — generate a single master keyframe (FLUX.2-klein-4B) or reuse an imported one.
2. ``identity_profile``  — capture the 12 visual traits (faces, hairstyles, clothes, morphology,
                           vehicles, products, animals, accessories, decors, architecture, lighting, colors).
3. ``lock_references``   — persist and lock references in ``ReferenceLibrary`` (11 categories).
4. ``generate_angles``   — generate all scene keyframes anchored to the master + locked references
                           via ``FLUX.2 EDIT`` (reusing ``~/AI-ENGINES/models/mflux/FLUX.2-klein-4B-mflux-4bit``).
5. ``visual_inspection`` — build a side-by-side PNG contact sheet + HTML report with an explicit
                           human checklist (logos/emblems, license plates, rims/headlights/grille,
                           faces, brand text like ``SITEVORYX``, decor/lighting).
6. ``select_i2v_engine`` — pick a **true Image-to-Video (I2V)** engine compatible with the host.
                           Never pretends FastMetal T2V accepts reference images. If no validated
                           I2V engine is installed, honestly returns ``ffmpeg_motion`` camera
                           animation (explicitly labeled *not* generative AI video) and zero auto-downloads.
7. ``check_cuts``        — inspect adjacent scene cuts (auxiliary pixel/luma/color continuity metrics
                           plus explicit requirement for human visual review).
8. ``regenerate_scene``  — invalidate & regenerate only rejected scenes in ``ParallelRenderEngine``.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from . import continuity as cont_mod
from . import magic_image_engine as mie
from .reference_library import REFERENCE_CATEGORIES, ReferenceLibrary

IDENTITY_TRAITS: tuple[tuple[str, str, str], ...] = (
    ("face", "Visage", "Face"),
    ("hairstyle", "Coiffure", "Hairstyle"),
    ("clothes", "Vêtements", "Clothes"),
    ("morphology", "Morphologie", "Morphology"),
    ("vehicle", "Véhicule (carrosserie, jantes, phares, calandre)", "Vehicle (body, rims, headlights, grille)"),
    ("product", "Produit", "Product"),
    ("animal", "Animal", "Animal"),
    ("accessories", "Accessoires", "Accessories"),
    ("decor", "Décor", "Decor"),
    ("architecture", "Architecture", "Architecture"),
    ("lighting", "Éclairage", "Lighting"),
    ("colors", "Couleurs / palette", "Colors / palette"),
)

PIPELINE_STEPS: tuple[dict[str, str], ...] = (
    {"step": "1", "id": "master_image", "label_fr": "Image maîtresse", "label_en": "Master image"},
    {"step": "2", "id": "identity_profile", "label_fr": "Identité visuelle (12 traits)", "label_en": "Visual identity (12 traits)"},
    {"step": "3", "id": "lock_references", "label_fr": "Verrouillage des références", "label_en": "Lock references"},
    {"step": "4", "id": "generate_angles", "label_fr": "Angles cohérents (FLUX.2 Edit)", "label_en": "Consistent angles (FLUX.2 Edit)"},
    {"step": "5", "id": "visual_inspection", "label_fr": "Contrôle visuel & planche contact", "label_en": "Visual inspection & contact sheet"},
    {"step": "6", "id": "select_i2v_engine", "label_fr": "Animation Image-vers-Vidéo (I2V)", "label_en": "Image-to-Video (I2V) animation"},
    {"step": "7", "id": "check_cuts", "label_fr": "Vérification des raccords", "label_en": "Cut continuity check"},
    {"step": "8", "id": "regenerate_scene", "label_fr": "Régénération ciblée", "label_en": "Targeted regeneration"},
)


def compare_i2v_engines(*, ram_gb: float = 0.0, family: str = "", statuses: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Honest, license-verified comparison of local Image-to-Video (I2V) & fallback engines (Dec 2026)."""
    if ram_gb <= 0 or not family:
        try:
            from .video_engines import machine_profile
            prof = machine_profile()
            ram_gb = ram_gb or float(prof.get("ram_gb") or 0.0)
            family = family or str(prof.get("family") or "")
        except Exception:                                     # noqa: BLE001
            pass

    st_map = {str(s.get("name")): s for s in (statuses or [])}
    is_mac = family == "mac_apple_silicon"
    is_win_or_linux_gpu = family in ("windows_nvidia", "workstation", "linux_nvidia")
    is_amd_or_intel = family in ("windows_amd", "windows_intel", "linux_amd")

    rows: list[dict[str, Any]] = [
        {
            "id": "sd_cpp_fastwan22_ti2v_5b",
            "label": "stable-diffusion.cpp — FastWan 2.2 TI2V-5B (GGUF · vrai I2V)",
            "supports_true_i2v": True,
            "is_ai_video": True,
            "platforms": ["mac_apple_silicon", "windows_nvidia", "windows_amd", "windows_intel", "workstation", "linux_nvidia", "linux_amd"],
            "min_ram_gb": 16,
            "min_vram_gb": 8,
            "approx_download_gb": 9.70,
            "license": "MIT (stable-diffusion.cpp) + Apache-2.0 (FastWan 2.2 TI2V-5B, umT5-XXL Q5_K_M, wan2.2_vae)",
            "commercial_ok": True,
            "status": str(st_map.get("sd_cpp", {}).get("status") or "not_installed"),
            "installed": bool(st_map.get("sd_cpp", {}).get("installed")),
            "fits_ram": (ram_gb >= 15.0 or ram_gb <= 0),
            "recommended_for_continuity": bool((is_mac and (ram_gb >= 15.0 or ram_gb <= 0)) or is_win_or_linux_gpu or is_amd_or_intel),
            "note_fr": "Vrai moteur Image-vers-Vidéo (-M vid_gen -i image.png) multi-plateforme (Metal / CUDA / Vulkan). Total poids recommandés si absents : 9,70 Go (4,14 Go FastWan Q6_K + 4,15 Go umT5 Q5_K_M + 1,41 Go wan2.2_vae), 9,21 Go avec umT5 Q4_K_M, hors binaire sd-cli (~0,05 Go). Aucun téléchargement automatique.",
            "note_en": "True cross-platform Image-to-Video (-M vid_gen -i image.png) over Metal/CUDA/Vulkan. Total recommended weights if absent: 9.70 GB (4.14 GB FastWan Q6_K + 4.15 GB umT5 Q5_K_M + 1.41 GB wan2.2_vae), 9.21 GB with umT5 Q4_K_M, plus sd-cli (~0.05 GB). No auto-download.",
        },
        {
            "id": "lightx2v_wan22_i2v",
            "label": "LightX2V — Wan 2.2 I2V (NVIDIA RTX · optionnel 1B)",
            "supports_true_i2v": True,
            "is_ai_video": True,
            "platforms": ["windows_nvidia", "workstation", "linux_nvidia"],
            "min_ram_gb": 16,
            "min_vram_gb": 12,
            "approx_download_gb": 19.0,
            "license": "Apache-2.0 (ModelTC/LightX2V + Wan 2.2)",
            "commercial_ok": True,
            "status": str(st_map.get("lightx2v", {}).get("status") or "not_installed"),
            "installed": bool(st_map.get("lightx2v", {}).get("installed")),
            "fits_ram": is_win_or_linux_gpu,
            "recommended_for_continuity": bool(is_win_or_linux_gpu),
            "note_fr": "Backend NVIDIA CUDA optionnel (Option 1B, jamais installé automatiquement). Inférence en quelques étapes FP8/INT8/NVFP4.",
            "note_en": "Optional NVIDIA CUDA backend (Option 1B, never auto-installed). Few-step FP8/INT8/NVFP4 inference.",
        },
        {
            "id": "fastmetal_5b_official",
            "label": "FastMetal-5B-QAD (officiel MLX)",
            "supports_true_i2v": False,
            "is_ai_video": True,
            "platforms": ["mac_apple_silicon"],
            "min_ram_gb": 16,
            "approx_download_gb": 19.5,
            "license": "Apache-2.0 (FastVideo & poids) / MIT (MLX, TAEHV, RIFE)",
            "commercial_ok": True,
            "status": "t2v_only",
            "installed": bool(st_map.get("fastmetal", {}).get("installed")),
            "recommended_for_continuity": False,
            "note_fr": "Le script MLX officiel (mlx_wan22_generate.py) est T2V uniquement : il n'accepte PAS d'image de référence et ne conserve pas un même véhicule entre deux scènes.",
            "note_en": "Official MLX script (mlx_wan22_generate.py) is T2V-only: does NOT accept a reference image and cannot preserve the same vehicle across scenes.",
        },
        {
            "id": "fastmetal_5b_latent_i2v_exp",
            "label": "FastMetal-5B-QAD (ancrage 1re frame latente, EXPÉRIMENTAL)",
            "supports_true_i2v": False,  # Experimental heuristic, NOT upstream-validated I2V
            "experimental": True,
            "default_enabled": False,
            "is_ai_video": True,
            "platforms": ["mac_apple_silicon"],
            "min_ram_gb": 16,
            "approx_download_gb": 0.0,
            "license": "Apache-2.0 (réutilise FastMetal-5B-QAD déjà installé)",
            "commercial_ok": True,
            "status": "experimental_untested",
            "installed": bool(st_map.get("fastmetal", {}).get("installed")),
            "recommended_for_continuity": False,
            "note_fr": "Piste expérimentale (désactivée par défaut) : verrouiller la 1re frame latente à t=0 dans le sampler DMD. Non testé ni validé sur Mac M2 — ne jamais activer silencieusement.",
            "note_en": "Experimental path (OFF by default): pin the first latent frame at t=0 in the DMD sampler. Untested on Mac M2 — never enabled silently.",
        },
        {
            "id": "mlx_video_wan22_ti2v_5b",
            "label": "mlx-video — Wan 2.2 TI2V-5B / FastWan2.2-TI2V-5B (MLX)",
            "supports_true_i2v": True,
            "experimental": True,
            "is_ai_video": True,
            "platforms": ["mac_apple_silicon"],
            "min_ram_gb": 24,
            "approx_download_gb": 18.0,
            "license": "MIT (Blaizzy/mlx-video) + Apache-2.0 (Wan-AI / FastWan poids)",
            "commercial_ok": True,
            "status": "installed_untested" if st_map.get("mlx_video", {}).get("installed") else "not_installed",
            "installed": bool(st_map.get("mlx_video", {}).get("installed")),
            "fits_ram": ram_gb >= 24.0 or ram_gb <= 0,
            "recommended_for_continuity": bool(is_mac and ram_gb >= 24.0),
            "note_fr": "Vrai I2V local Apple Silicon. Le modèle Wan 2.2 5B complet consomme ~23–57 Go (trop lourd/lent pour un M2 16 Go) ; la variante distillée FastWan2.2-TI2V-5B 3 étapes (Apache-2.0) est la piste la plus réaliste sur 24 Go+ (lente ou à risque de swap sur 16 Go).",
            "note_en": "True local Apple Silicon I2V. Full Wan 2.2 5B peaks ~23–57 GB (too heavy for 16 GB M2); distilled 3-step FastWan2.2-TI2V-5B (Apache-2.0) is the best candidate on 24 GB+ (slow/swap risk on 16 GB).",
        },
        {
            "id": "fastwan_cuda_ti2v_5b",
            "label": "FastVideo CUDA — Wan 2.2 TI2V-5B (NVIDIA)",
            "supports_true_i2v": True,
            "is_ai_video": True,
            "platforms": ["windows_nvidia", "linux_nvidia"],
            "min_ram_gb": 16,
            "min_vram_gb": 12,
            "approx_download_gb": 19.0,
            "license": "Apache-2.0",
            "commercial_ok": True,
            "status": str(st_map.get("fastwan", {}).get("status") or "not_installed"),
            "installed": bool(st_map.get("fastwan", {}).get("installed")),
            "recommended_for_continuity": bool(is_win_or_linux_gpu),
            "note_fr": "Chemin I2V officiel de FastVideo pour Wan 2.2 TI2V-5B (NVIDIA CUDA uniquement ; note amont : qualité I2V encore en amélioration).",
            "note_en": "Official FastVideo I2V path for Wan 2.2 TI2V-5B (NVIDIA CUDA only; upstream notes I2V quality is actively being improved).",
        },
        {
            "id": "ltx_2_5_mlx",
            "label": "LTX-2.5 MLX (q8 / int4)",
            "supports_true_i2v": True,
            "is_ai_video": True,
            "platforms": ["mac_apple_silicon"],
            "min_ram_gb": 36,
            "approx_download_gb": 45.0,
            "license": "LTX-2 Community License (gratuit < 10 M$ de CA annuel, accès gated)",
            "commercial_ok": "conditional_under_10m_arr",
            "status": "external_optional",
            "installed": False,
            "fits_ram": ram_gb >= 36.0 or ram_gb <= 0,
            "recommended_for_continuity": False,
            "note_fr": "Forte fidélité I2V + audio synchronisé, mais ~45 Go de téléchargement et ~22–40 Gio de RAM (non adapté à un Mac M2 16 Go ; licence communautaire conditionnelle < 10 M$).",
            "note_en": "Strong I2V fidelity + synced audio, but ~45 GB download and ~22–40 GiB RAM (does not fit 16 GB M2; conditional community license < $10M ARR).",
        },
        {
            "id": "wan22_i2v_a14b",
            "label": "Wan 2.2 I2V-A14B (MLX / CUDA)",
            "supports_true_i2v": True,
            "is_ai_video": True,
            "platforms": ["mac_apple_silicon", "windows_nvidia", "linux_nvidia"],
            "min_ram_gb": 64,
            "approx_download_gb": 43.0,
            "license": "Apache-2.0",
            "commercial_ok": True,
            "status": "external_optional",
            "installed": False,
            "fits_ram": ram_gb >= 64.0 or ram_gb <= 0,
            "recommended_for_continuity": False,
            "note_fr": "Excellente qualité mais ~43 Go de poids et 64–128 Go requis (impossible sur Mac M2 16 Go).",
            "note_en": "High quality but ~43 GB weights and 64–128 GB required (cannot run on 16 GB M2).",
        },
        {
            "id": "ffmpeg_motion",
            "label": "FFmpeg — Animation caméra cinématographique (PAS vidéo IA)",
            "supports_true_i2v": False,
            "is_ai_video": False,
            "platforms": ["mac_apple_silicon", "mac_intel", "windows_nvidia", "windows_amd", "windows_cpu", "linux_nvidia", "linux_cpu"],
            "min_ram_gb": 4,
            "approx_download_gb": 0.0,
            "license": "LGPL / GPL (binaire FFmpeg externe, invoqué en sous-processus)",
            "commercial_ok": True,
            "status": "available",
            "installed": True,
            "fits_ram": True,
            "recommended_for_continuity": True,
            "note_fr": "Conserve 100 % des pixels des images clés FLUX.2 Edit (zéro déformation de jantes, logo ou texte). Animation caméra (pan/zoom/drift), clairement identifiée comme NON vidéo IA générative.",
            "note_en": "Preserves 100% of FLUX.2 Edit keyframe pixels (zero rim, logo, or text distortion). Camera animation only — explicitly labeled NOT generative AI video.",
        },
    ]
    return rows


def select_best_i2v_for_continuity(*, ram_gb: float = 0.0, family: str = "", statuses: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Choose a real installed I2V engine if available, else honestly return FFmpeg camera animation."""
    rows = compare_i2v_engines(ram_gb=ram_gb, family=family, statuses=statuses)
    for r in rows:
        plat_ok = (not family) or (family in (r.get("platforms") or []))
        if r.get("supports_true_i2v") and r.get("installed") and r.get("fits_ram", True) and plat_ok and r.get("commercial_ok") is True:
            return {
                "engine": r["id"],
                "is_ai_video": True,
                "supports_true_i2v": True,
                "honest_fallback": False,
                "warning_fr": (
                    f"Moteur I2V {r['label']} détecté (statut : {r['status']}). "
                    "Vérifiez visuellement chaque raccord après génération."
                ),
                "warning_en": (
                    f"I2V engine {r['label']} detected (status: {r['status']}). "
                    "Visually inspect every cut after generation."
                ),
                "comparison": rows,
            }
    return {
        "engine": "ffmpeg_motion",
        "is_ai_video": False,
        "supports_true_i2v": False,
        "honest_fallback": True,
        "auto_download": False,
        "warning_fr": (
            "Aucun moteur vidéo IA Image-vers-Vidéo (I2V) validé n'est installé et compatible avec votre mémoire actuelle. "
            "FastMetal-QAD MLX est uniquement Texte-vers-Vidéo et ne garantit pas le maintien du même sujet entre les scènes. "
            "VYROLA propose une animation caméra cinématographique de vos images de référence FLUX.2 (clairement identifiée "
            "comme animation caméra et NON vidéo IA générative), sans aucun téléchargement automatique."
        ),
        "warning_en": (
            "No validated Image-to-Video (I2V) AI engine is installed and compatible with current memory. "
            "FastMetal-QAD MLX is Text-to-Video only and cannot guarantee the same subject across scenes. "
            "VYROLA offers cinematic camera animation of your FLUX.2 reference keyframes (explicitly labeled "
            "camera animation, NOT generative AI video), with zero automatic downloads."
        ),
        "comparison": rows,
    }


def plan_continuity_pipeline(
    home: str | Path,
    project_id: str,
    scenes: list[dict[str, Any]],
    *,
    mode: str = "auto",
    aspect: str = "16:9",
    ram_gb: float = 0.0,
    family: str = "",
    statuses: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build an actionable 8-step continuity plan grounded in real local references & engines."""
    lib = ReferenceLibrary(home)
    packet = lib.build_continuity_packet(project_id=project_id, scene={"prompt": " ".join(str(s.get("prompt") or "") for s in scenes[:3])})
    locked_refs = [r for r in lib.list(project_id=project_id) if r.get("locked")]
    flux2 = mie.find_local_flux2_model("flux2_klein_4b")
    i2v = select_best_i2v_for_continuity(ram_gb=ram_gb, family=family, statuses=statuses)

    reviews = cont_mod.load_visual_reviews(home, project_id) if hasattr(cont_mod, "load_visual_reviews") else {}
    approved = sum(1 for v in reviews.values() if v.get("verdict") == "approved")
    needs_regen = sum(1 for v in reviews.values() if v.get("verdict") == "needs_regen")

    has_master = any(r.get("image_path") for r in locked_refs)
    has_angles = bool(scenes) and all(bool(s.get("image_file") or s.get("image_id")) for s in scenes)

    step_status = {
        "master_image": "done" if has_master else "pending",
        "identity_profile": "done" if locked_refs else "pending",
        "lock_references": "done" if locked_refs else "pending",
        "generate_angles": "done" if has_angles else ("ready" if flux2["found"] else "needs_mflux_or_import"),
        "visual_inspection": "done" if (scenes and approved == len(scenes)) else "pending",
        "select_i2v_engine": "ready_ai_i2v" if i2v["supports_true_i2v"] else "ready_camera_animation_only",
        "check_cuts": "pending",
        "regenerate_scene": "action_needed" if needs_regen else "idle",
    }

    return {
        "project_id": project_id,
        "mode": mode,
        "aspect": aspect,
        "scene_count": len(scenes),
        "categories": list(REFERENCE_CATEGORIES),
        "traits": [{"id": a, "label_fr": b, "label_en": c} for a, b, c in IDENTITY_TRAITS],
        "steps": [{**st, "status": step_status[st["id"]]} for st in PIPELINE_STEPS],
        "locked_references_count": len(locked_refs),
        "locked_references": locked_refs,
        "continuity_packet": packet,
        "flux2_local": flux2,
        "i2v_selection": i2v,
        "reviews_summary": {"approved": approved, "needs_regen": needs_regen, "total": len(scenes)},
        "disclaimer_fr": (
            "Aucune identité visuelle parfaite n'est garantie sans contrôle visuel réel de chaque scène. "
            "Les métriques PSNR/SSIM sont uniquement des indicateurs auxiliaires."
        ),
        "disclaimer_en": (
            "No perfect visual identity is guaranteed without real visual inspection of every scene. "
            "PSNR/SSIM metrics are auxiliary indicators only."
        ),
    }


def check_cut_continuity(scene_images: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare adjacent keyframes and emit auxiliary cut-transition metrics + human review flag."""
    t0 = time.perf_counter()
    cuts: list[dict[str, Any]] = []
    flagged = 0
    for i in range(len(scene_images) - 1):
        a = scene_images[i]
        b = scene_images[i + 1]
        pa = str(a.get("image_path") or "")
        pb = str(b.get("image_path") or "")
        metrics = cont_mod.evaluate_visual_pair(pa, pb) if (pa and pb and Path(pa).is_file() and Path(pb).is_file()) else {"ok": False}
        luma_delta = abs(float(metrics.get("luma_delta", 0.0))) if metrics.get("ok") else None
        hist_corr = float(metrics.get("hist_corr", 1.0)) if metrics.get("ok") else None
        warn = bool((luma_delta is not None and luma_delta > 45.0) or (hist_corr is not None and hist_corr < 0.35))
        if warn:
            flagged += 1
        cuts.append({
            "from_scene": str(a.get("scene_id") or f"sc-{i + 1:03d}"),
            "to_scene": str(b.get("scene_id") or f"sc-{i + 2:03d}"),
            "metrics": metrics,
            "auxiliary_warning": warn,
            "warning_note_fr": "Écart fort de luminance ou de palette — vérifiez visuellement le raccord." if warn else "",
            "requires_human_review": True,
        })
    return {
        "cut_count": len(cuts),
        "flagged_count": flagged,
        "cuts": cuts,
        "elapsed_s": round(time.perf_counter() - t0, 4),
        "auxiliary_only": True,
    }
