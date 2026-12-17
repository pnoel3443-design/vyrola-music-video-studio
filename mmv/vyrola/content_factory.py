"""Magic Content Factory (§15) — one-shot creative package from a single brief.

Covers TikTok, YouTube, Shorts, Instagram, Facebook, ads, cooking, travel,
documentaries, humor, music videos, short films & cinema. Produces scenario,
storyboard, engine-tailored prompts, narration, SRT-ready subtitles, montage
plan, social description & hashtags, reusing :class:`MagicCache` and respecting
all 5 creation modes (EXPRESS, TURBO, PREMIUM, CINEMA, AUTO).
"""
from __future__ import annotations

import re
from pathlib import Path

from . import prompt_optimizer, safety, scenario as vy_scenario
from .cache import MagicCache
from .video_engines import CREATION_MODES

PRESETS = {
    "tiktok": {"label_fr": "TikTok (9:16)", "label_en": "TikTok (9:16)", "aspect": "9:16",
               "duration": 30, "scene_seconds": 5, "project_type": "social", "style": "cinematic",
               "tags_fr": ["#tiktok", "#decouverte", "#video"], "tags_en": ["#tiktok", "#discover", "#video"]},
    "shorts": {"label_fr": "YouTube Shorts (9:16)", "label_en": "YouTube Shorts (9:16)", "aspect": "9:16",
               "duration": 30, "scene_seconds": 5, "project_type": "social", "style": "photorealistic",
               "tags_fr": ["#shorts", "#youtube", "#creation"], "tags_en": ["#shorts", "#youtube", "#creator"]},
    "youtube": {"label_fr": "YouTube (16:9)", "label_en": "YouTube (16:9)", "aspect": "16:9",
                "duration": 60, "scene_seconds": 6, "project_type": "short_film", "style": "cinematic",
                "tags_fr": ["#youtube", "#video", "#studio"], "tags_en": ["#youtube", "#video", "#studio"]},
    "instagram_reel": {"label_fr": "Instagram Reel (9:16)", "label_en": "Instagram Reel (9:16)", "aspect": "9:16",
                       "duration": 30, "scene_seconds": 5, "project_type": "social", "style": "cinematic",
                       "tags_fr": ["#reels", "#instagram", "#createur"], "tags_en": ["#reels", "#instagram", "#creator"]},
    "instagram_post": {"label_fr": "Instagram Post (4:5)", "label_en": "Instagram Post (4:5)", "aspect": "4:5",
                       "duration": 20, "scene_seconds": 5, "project_type": "social", "style": "photorealistic",
                       "tags_fr": ["#instagram", "#video"], "tags_en": ["#instagram", "#video"]},
    "facebook": {"label_fr": "Facebook (1:1)", "label_en": "Facebook (1:1)", "aspect": "1:1",
                 "duration": 30, "scene_seconds": 6, "project_type": "social", "style": "photorealistic",
                 "tags_fr": ["#facebook", "#video"], "tags_en": ["#facebook", "#video"]},
    "pub": {"label_fr": "Publicité / Produit", "label_en": "Ad / Product", "aspect": "9:16",
            "duration": 15, "scene_seconds": 3, "project_type": "pub", "style": "pub",
            "tags_fr": ["#pub", "#produit", "#nouveaute"], "tags_en": ["#ad", "#product", "#launch"]},
    "cuisine": {"label_fr": "Cuisine / Recette", "label_en": "Cooking / Recipe", "aspect": "9:16",
                "duration": 30, "scene_seconds": 5, "project_type": "cuisine", "style": "cuisine",
                "tags_fr": ["#cuisine", "#recette", "#food"], "tags_en": ["#cooking", "#recipe", "#food"]},
    "travel": {"label_fr": "Voyage / Vlog", "label_en": "Travel / Vlog", "aspect": "16:9",
               "duration": 45, "scene_seconds": 5, "project_type": "travel", "style": "cinematic",
               "tags_fr": ["#voyage", "#travel", "#decouverte"], "tags_en": ["#travel", "#vlog", "#explore"]},
    "doc": {"label_fr": "Documentaire", "label_en": "Documentary", "aspect": "16:9",
            "duration": 60, "scene_seconds": 6, "project_type": "doc", "style": "doc",
            "tags_fr": ["#documentaire", "#culture", "#savoir"], "tags_en": ["#documentary", "#history", "#learn"]},
    "humour": {"label_fr": "Humour / Sketch", "label_en": "Humor / Sketch", "aspect": "9:16",
               "duration": 20, "scene_seconds": 4, "project_type": "humour", "style": "humour",
               "tags_fr": ["#humour", "#sketch", "#drole"], "tags_en": ["#comedy", "#sketch", "#funny"]},
    "clip": {"label_fr": "Clip musical", "label_en": "Music Video", "aspect": "16:9",
             "duration": 60, "scene_seconds": 6, "project_type": "clip", "style": "cinematic",
             "tags_fr": ["#clip", "#musique", "#musicvideo"], "tags_en": ["#musicvideo", "#music", "#clip"]},
    "short_film": {"label_fr": "Court-métrage", "label_en": "Short Film", "aspect": "16:9",
                   "duration": 120, "scene_seconds": 6, "project_type": "short_film", "style": "cinematic",
                   "tags_fr": ["#courtmetrage", "#cinema", "#film"], "tags_en": ["#shortfilm", "#cinema", "#film"]},
    "cinema": {"label_fr": "Film / Long format", "label_en": "Feature Film", "aspect": "16:9",
               "duration": 300, "scene_seconds": 6, "project_type": "short_film", "style": "cinematic",
               "tags_fr": ["#cinema", "#film", "#realisation"], "tags_en": ["#cinema", "#film", "#filmmaking"]},
}


def _extract_topic_tags(title: str, description: str, limit: int = 4) -> list[str]:
    stop = {"avec", "dans", "pour", "sans", "plus", "très", "cette", "vous", "nous", "mais", "une",
            "des", "les", "the", "and", "for", "with", "that", "this", "from", "video", "vidéo"}
    words = re.findall(r"[a-zA-ZÀ-ÿ]{4,}", f"{title} {description}".lower())
    tags: list[str] = []
    for w in words:
        if w not in stop:
            tag = f"#{w}"
            if tag not in tags:
                tags.append(tag)
        if len(tags) >= limit:
            break
    return tags


def create_content_package(
    home: str | Path,
    *,
    title: str,
    description: str,
    preset: str = "tiktok",
    mode: str = "auto",
    engine: str = "fastmetal",
    language: str = "fr",
    duration_seconds: float | None = None,
    scene_seconds: float | None = None,
    style: str = "",
    characters: str = "",
    decor: str = "",
    use_cache: bool = True,
) -> dict:
    """Build a complete content-factory package (cached, safety-vetted)."""
    check = safety.check_text("\n".join(x for x in (title, description, characters, decor) if x),
                              stage="request")
    if not check.allowed:
        raise ValueError(f"{check.message_fr} / {check.message_en}")

    p = PRESETS.get((preset or "tiktok").lower(), PRESETS["tiktok"])
    m_key = (mode or "auto").lower()
    mode_cfg = CREATION_MODES.get(m_key, CREATION_MODES["auto"])
    lang = "en" if str(language).lower().startswith("en") else "fr"
    dur = float(duration_seconds or p["duration"])
    sec = float(scene_seconds or p["scene_seconds"])
    chosen_style = (style or p["style"]).strip()

    cache = MagicCache(home)
    scn_key = {
        "title": title, "description": description, "project_type": p["project_type"],
        "style": chosen_style, "duration": dur, "scene_seconds": sec,
        "characters": characters, "decor": decor, "language": lang,
    }
    scenario = cache.get("scenario", scn_key) if use_cache else None
    from_cache = scenario is not None
    if scenario is None:
        scenario = vy_scenario.build_simple_scenario(
            title=title or "VYROLA",
            description=description,
            project_type=p["project_type"],
            style_direction=chosen_style,
            duration_seconds=dur,
            scene_seconds=sec,
            decor=decor or p["project_type"],
            characters=characters,
            language=lang,
        )
        if use_cache:
            cache.put("scenario", scn_key, scenario)

    storyboard: list[dict] = []
    subtitles: list[dict] = []
    narration_parts: list[str] = []
    prompts: list[dict] = []

    for sc in scenario.get("scenes", []):
        pk = {"desc": sc.get("prompt", ""), "engine": engine, "style": chosen_style,
              "camera": sc.get("camera", ""), "framing": sc.get("shot_scale", "")}
        opt = cache.get("prompt", pk) if use_cache else None
        if opt is None:
            opt = prompt_optimizer.optimize_prompt(
                sc.get("prompt", description or title),
                engine=engine, style=chosen_style,
                framing=sc.get("shot_scale", "medium shot"),
                camera=sc.get("camera", "slow dolly-in"),
                decor=sc.get("decor", ""), characters=sc.get("characters", ""),
            )
            if use_cache:
                cache.put("prompt", pk, opt)
        prompts.append({"scene_index": sc["index"], **opt})
        storyboard.append({
            "index": sc["index"], "number": sc["number"],
            "start_second": sc["start_second"], "end_second": sc["end_second"],
            "duration": round(sc["end_second"] - sc["start_second"], 2),
            "shot_scale": sc.get("shot_scale", ""), "camera": sc.get("camera", ""),
            "action": sc.get("action", ""), "narration": sc.get("narration", ""),
            "prompt": opt["prompt"], "negative_prompt": opt["negative_prompt"],
        })
        narr = (sc.get("narration") or "").strip()
        if narr:
            narration_parts.append(narr)
            subtitles.append({"start": sc["start_second"], "end": sc["end_second"], "text": narr})

    from . import publish_copy
    plat_map = {
        "tiktok": "tiktok", "shorts": "youtube", "youtube": "youtube",
        "instagram_reel": "instagram", "instagram_post": "instagram",
        "facebook": "instagram", "pub": "instagram",
    }
    copy_pkg = publish_copy.generate_publish_copy(
        brief=description, title=title,
        platform=plat_map.get(preset.lower(), "youtube"),
        language=lang, use_ollama=False,
    )
    hashtags = copy_pkg["hashtags"]
    post_desc = f"{copy_pkg['description']}\n\n{copy_pkg['hashtags_text']}".strip()

    return {
        "preset": preset,
        "preset_info": p,
        "mode": m_key,
        "mode_info": mode_cfg,
        "aspect": p["aspect"],
        "language": lang,
        "from_cache": from_cache,
        "scenario": scenario,
        "storyboard": storyboard,
        "prompts": prompts,
        "narration_script": " ".join(narration_parts),
        "subtitles": subtitles,
        "description": post_desc,
        "hashtags": hashtags,
        "montage_plan": {
            "aspect": p["aspect"],
            "transition_seconds": 0.25 if len(storyboard) > 1 else 0.0,
            "credits_text": f"{title}\nVYROLA Studio",
            "subtitles": subtitles,
        },
        "limitation_note_fr": mode_cfg["note_fr"],
        "limitation_note_en": mode_cfg["note_en"],
    }
