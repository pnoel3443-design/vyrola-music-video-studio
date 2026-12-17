"""MAGIC SMART IMAGE-TO-VIDEO — honest 7-strategy hybrid video chain planner.

Chooses the best truthful pipeline for each scene based on real installed
engines, available RAM/VRAM, and user-provided assets:
1. ``existing_clip`` — reuse an already-valid user video clip.
2. ``imported_image_i2v`` — animate a user image with a real I2V engine
   (Phosphene, WanGP, or FastWan TI2V). **Never** routes an image to T2V-only
   FastMetal pretending it animated the image!
3. ``t2i_to_i2v`` — generate a clean keyframe locally (``mflux``) then animate
   with a real I2V engine.
4. ``t2v`` — direct local text-to-video (FastMetal, FastWan, Phosphene, WanGP).
5. ``v2v`` — video-to-video transformation (only if an engine declares support).
6. ``cinematic_image_animation`` — animate a real image (or clean storyboard/
   device mockup) with FFmpeg camera motion. Always tagged ``is_ai_video=False``.
7. ``hybrid_montage`` — project-level assembly mixing heterogeneous scenes plus
   exact Pillow RGBA brand/text overlays & narration.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

STRATEGIES = (
    "existing_clip",
    "imported_image_i2v",
    "t2i_to_i2v",
    "t2v",
    "v2v",
    "cinematic_image_animation",
    "hybrid_montage",
)


def _find_ready(statuses: list[dict], *, require_i2v: bool = False,
                prefer: list[str] | None = None) -> dict | None:
    by_name = {s["name"]: s for s in statuses}
    order = prefer or ["fastmetal", "fastwan", "phosphene", "wangp"]
    for name in order:
        st = by_name.get(name)
        if not st or not st.get("installed") or name == "ffmpeg_motion":
            continue
        models = st.get("models") or []
        if name in ("fastmetal", "fastwan", "wangp") and not models:
            continue
        if require_i2v:
            if name == "fastmetal":
                continue
            if name == "fastwan" and not any("ti2v" in m.lower() or "i2v" in m.lower() for m in models):
                continue
        return st
    return None


def plan_scene_strategy(
    scene: dict[str, Any],
    *,
    video_statuses: list[dict] | None = None,
    image_status: dict | None = None,
    mode: str = "auto",
) -> dict[str, Any]:
    """Return the honest execution plan for a single scene."""
    if video_statuses is None:
        from .video_engines import detect_all
        video_statuses = detect_all()
    if image_status is None:
        from .image_gen import detect_image_engines
        image_status = detect_image_engines()

    m = (mode or "auto").strip().lower()
    clip_path = str(scene.get("video_clip") or scene.get("existing_clip") or "").strip()
    img_path = str(scene.get("image_file") or scene.get("image") or "").strip()
    has_screenshot = bool(scene.get("screenshot_file") or scene.get("device_mockup"))
    has_t2i = bool(image_status.get("available"))
    want_style = str(scene.get("preferred_strategy") or "").strip().lower()

    if clip_path and (Path(clip_path).is_file() or want_style == "existing_clip"):
        return {
            "strategy": "existing_clip",
            "engine": "ffmpeg_motion",
            "is_ai_video": False,
            "steps": ["trim_and_normalize_clip", "apply_overlays"],
            "fallback_used": False,
            "label_fr": "Clip vidéo existant réutilisé",
            "label_en": "Existing video clip reused",
            "reason_fr": "Clip vidéo fourni par l'utilisateur — aucune régénération inutile.",
            "reason_en": "User-supplied video clip — no unnecessary regeneration.",
        }

    # Real website screenshots / UI mockups must stay pixel-sharp (never warped by diffusion I2V).
    if has_screenshot:
        return {
            "strategy": "cinematic_image_animation",
            "engine": "ffmpeg_motion",
            "is_ai_video": False,
            "steps": ["render_device_mockup", "ffmpeg_camera_motion", "apply_overlays"],
            "fallback_used": False,
            "label_fr": "Capture écran réelle + mouvement caméra (pas IA)",
            "label_en": "Real screenshot + camera motion (not AI)",
            "reason_fr": "Les interfaces et textes réels restent nets grâce au montage FFmpeg/perspective (l'IA vidéo déforme les textes).",
            "reason_en": "Real UI & text stay sharp via FFmpeg/perspective compositing (video AI distorts text).",
        }

    # EXPRESS mode prefers instant camera motion unless user explicitly requested T2V.
    if m == "express":
        return {
            "strategy": "cinematic_image_animation",
            "engine": "ffmpeg_motion",
            "is_ai_video": False,
            "steps": ["prepare_image_or_card", "ffmpeg_camera_motion", "apply_overlays"],
            "fallback_used": False,
            "label_fr": "MAGIC EXPRESS — Animation caméra (pas vidéo IA)",
            "label_en": "MAGIC EXPRESS — Camera animation (not AI video)",
            "reason_fr": "Aperçu rapide sans diffusion lourde (étiqueté honnêtement : animation caméra, pas vidéo IA).",
            "reason_en": "Fast preview without heavy diffusion (honestly labelled: camera animation, not AI video).",
        }

    i2v_eng = _find_ready(video_statuses, require_i2v=True, prefer=["phosphene", "wangp", "fastwan"])
    t2v_eng = _find_ready(video_statuses, require_i2v=False, prefer=["fastmetal", "fastwan", "phosphene", "wangp"])

    if img_path:
        if i2v_eng:
            return {
                "strategy": "imported_image_i2v",
                "engine": i2v_eng["name"],
                "is_ai_video": True,
                "steps": ["load_user_image", f"i2v:{i2v_eng['name']}", "apply_overlays"],
                "fallback_used": False,
                "label_fr": f"Image importée → Vidéo IA ({i2v_eng['name']})",
                "label_en": f"Imported image → AI video ({i2v_eng['name']})",
                "reason_fr": "Moteur I2V compatible détecté et prêt.",
                "reason_en": "Compatible I2V engine detected and ready.",
            }
        # Never silently route an imported image to T2V-only FastMetal!
        note_fm = " FastMetal MLX est T2V uniquement et ne peut pas animer une image de référence." if (
            t2v_eng and t2v_eng["name"] == "fastmetal"
        ) else ""
        return {
            "strategy": "cinematic_image_animation",
            "engine": "ffmpeg_motion",
            "is_ai_video": False,
            "steps": ["load_user_image", "ffmpeg_camera_motion", "apply_overlays"],
            "fallback_used": True,
            "label_fr": "Image importée → Animation caméra FFmpeg (pas vidéo IA)",
            "label_en": "Imported image → FFmpeg camera animation (not AI video)",
            "reason_fr": f"Aucun moteur I2V IA prêt localement.{note_fm} Repli honnête sur l'animation caméra FFmpeg.",
            "reason_en": f"No local AI I2V engine ready.{note_fm} Honest fallback to FFmpeg camera motion.",
        }

    if want_style == "t2i_to_i2v":
        if has_t2i and i2v_eng:
            return {
                "strategy": "t2i_to_i2v",
                "engine": i2v_eng["name"],
                "image_engine": "mflux",
                "is_ai_video": True,
                "steps": ["t2i:mflux", f"i2v:{i2v_eng['name']}", "apply_overlays"],
                "fallback_used": False,
                "label_fr": f"Image IA → Vidéo IA ({i2v_eng['name']})",
                "label_en": f"AI image → AI video ({i2v_eng['name']})",
                "reason_fr": "Chaîne T2I → I2V disponible pour un contrôle visuel maximal.",
                "reason_en": "T2I → I2V chain available for maximum visual fidelity.",
            }
        # Never silently send an Image First request to T2V-only FastMetal pretending it animates the image!
        return {
            "strategy": "cinematic_image_animation",
            "engine": "ffmpeg_motion",
            "image_engine": "mflux" if has_t2i else "",
            "is_ai_video": False,
            "steps": (["t2i:mflux"] if has_t2i else ["render_storyboard_card"]) + ["ffmpeg_camera_motion", "apply_overlays"],
            "fallback_used": True,
            "label_fr": "Image d'abord → Animation caméra FFmpeg (pas d'I2V IA prêt)",
            "label_en": "Image first → FFmpeg camera animation (no AI I2V ready)",
            "reason_fr": "FastMetal MLX est T2V uniquement et aucun moteur I2V IA (Phosphene/WanGP/FastWan TI2V) n'est prêt. L'image validée sera animée proprement par FFmpeg.",
            "reason_en": "FastMetal MLX is T2V-only and no AI I2V engine (Phosphene/WanGP/FastWan TI2V) is ready. Your approved image will be animated cleanly via FFmpeg.",
        }

    if t2v_eng:
        return {
            "strategy": "t2v",
            "engine": t2v_eng["name"],
            "is_ai_video": True,
            "steps": ["sanitize_prompt", f"t2v:{t2v_eng['name']}", "apply_overlays"],
            "fallback_used": False,
            "label_fr": f"Vidéo IA directe ({t2v_eng['name']})",
            "label_en": f"Direct AI video ({t2v_eng['name']})",
            "reason_fr": "Moteur T2V local prêt et vérifié (les textes/marques seront incrustés proprement après rendu).",
            "reason_en": "Local T2V engine ready and verified (brand text will be composited crisply after render).",
        }

    if has_t2i:
        return {
            "strategy": "cinematic_image_animation",
            "engine": "ffmpeg_motion",
            "image_engine": "mflux",
            "is_ai_video": False,
            "steps": ["t2i:mflux", "ffmpeg_camera_motion", "apply_overlays"],
            "fallback_used": True,
            "label_fr": "Image IA + Animation caméra FFmpeg (pas vidéo IA)",
            "label_en": "AI image + FFmpeg camera animation (not AI video)",
            "reason_fr": "Générateur d'images local prêt, mais aucun moteur vidéo IA prêt.",
            "reason_en": "Local image generator ready, but no local AI video engine is ready.",
        }

    return {
        "strategy": "cinematic_image_animation",
        "engine": "ffmpeg_motion",
        "is_ai_video": False,
        "steps": ["render_storyboard_card", "ffmpeg_camera_motion", "apply_overlays"],
        "fallback_used": True,
        "label_fr": "Carte storyboard + Animation caméra FFmpeg (pas vidéo IA)",
        "label_en": "Storyboard card + FFmpeg camera animation (not AI video)",
        "reason_fr": "Aucun moteur vidéo/image IA local installé avec poids vérifiés. Rendu animatique FFmpeg honnête.",
        "reason_en": "No local AI video/image engine installed with verified weights. Honest FFmpeg animatic render.",
    }


def plan_project_chain(scenes: list[dict[str, Any]], *, mode: str = "auto",
                       video_statuses: list[dict] | None = None,
                       image_status: dict | None = None) -> dict[str, Any]:
    """Plan every scene and return a ``hybrid_montage`` project summary."""
    if video_statuses is None:
        from .video_engines import detect_all
        video_statuses = detect_all()
    if image_status is None:
        from .image_gen import detect_image_engines
        image_status = detect_image_engines()

    planned = []
    ai_count = 0
    for idx, sc in enumerate(scenes or []):
        p = plan_scene_strategy(sc, video_statuses=video_statuses, image_status=image_status, mode=mode)
        p["scene_index"] = int(sc.get("index", idx))
        if p["is_ai_video"]:
            ai_count += 1
        planned.append(p)
    strategies_used = sorted({p["strategy"] for p in planned})
    return {
        "project_strategy": "hybrid_montage" if len(strategies_used) > 1 else (strategies_used[0] if strategies_used else "cinematic_image_animation"),
        "mode": mode,
        "scene_count": len(planned),
        "ai_video_scenes": ai_count,
        "non_ai_scenes": len(planned) - ai_count,
        "strategies_used": strategies_used,
        "scenes": planned,
    }
