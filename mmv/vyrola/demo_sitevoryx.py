"""Complete SITEVORYX commercial demo project generator.

Does NOT touch the external SITEVORYX project itself; writes only inside
VYROLA's data directory (``<home>/vyrola/``).
Guarantees exact brand spelling (``SITEVORYX``, never ``VORYX``) and exact
official slogan: ``SITEVORYX — Votre site professionnel, votre liberté.``
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from . import brand_text, projects, render_queue
from .video_engines.ffmpeg_motion import FFmpegMotionEngine

BRAND = "SITEVORYX"
SLOGAN = "SITEVORYX — Votre site professionnel, votre liberté."
FORMATS = {
    "9:16": {"width": 1080, "height": 1920, "label": "TikTok / Reels / Shorts (9:16)"},
    "16:9": {"width": 1920, "height": 1080, "label": "YouTube (16:9)"},
    "1:1":  {"width": 1080, "height": 1080, "label": "Instagram / LinkedIn Carré (1:1)"},
    "4:5":  {"width": 1080, "height": 1350, "label": "Instagram Feed Portrait (4:5)"},
}

DESCRIPTION_FR = (
    "Créez un site web professionnel qui vous appartient vraiment avec SITEVORYX. "
    "Fini les abonnements obligatoires à vie : achat unique, hébergement libre, "
    "design moderne et performance immédiate.\n\n"
    f"{SLOGAN}"
)
HASHTAGS = [
    "#SITEVORYX", "#SiteWebProfessionnel", "#Entrepreneurs", "#AchatUnique",
    "#SansAbonnement", "#CréationDeSite", "#LibertéNumérique", "#Indépendants",
]

SCENES_SPEC: list[dict[str, Any]] = [
    {
        "index": 0, "number": 1, "role_fr": "Accroche", "duration": 4.0, "motion": "zoom_in",
        "title": "Stop aux abonnements sans fin",
        "action": "Un entrepreneur indépendant regarde des factures récurrentes sur un bureau épuré baigné de lumière naturelle.",
        "narration": "Vous en avez assez de payer chaque mois juste pour garder votre site web en ligne ?",
        "video_prompt": "Sleek minimalist wooden desk with warm daylight, entrepreneur closing a notebook calmly, subtle camera push-in",
        "overlay": {"brand": BRAND, "title": "Stop aux abonnements à vie", "subtitle": "Votre site mérite mieux qu'une location mensuelle."},
    },
    {
        "index": 1, "number": 2, "role_fr": "Révélation", "duration": 5.0, "motion": "pan_right",
        "title": "Découvrez SITEVORYX",
        "action": "Présentation d'un ordinateur portable moderne affichant l'interface claire de SITEVORYX dans un studio sombre élégant.",
        "narration": "Découvrez SITEVORYX : la solution locale pour créer votre site professionnel en toute autonomie.",
        "video_prompt": "Modern dark aluminum studio desk with subtle warm red rim lighting, clean laptop silhouette",
        "use_mockup": "laptop",
        "overlay": {"brand": BRAND, "title": "Créez. Publiez. Possédez.", "subtitle": "Design professionnel et code qui vous appartient."},
    },
    {
        "index": 2, "number": 3, "role_fr": "Bénéfice clé", "duration": 5.0, "motion": "drift",
        "title": "Achat unique, zéro verrouillage",
        "action": "Gros plan lumineux sur un créateur qui ajuste une mise en page sur smartphone avec fluidité.",
        "narration": "Un seul achat, aucun abonnement obligatoire, aucune commission cachée. Vous hébergez où vous voulez.",
        "video_prompt": "Close-up of designer hands working calmly in a bright modern creative office, shallow depth of field",
        "use_mockup": "phone",
        "overlay": {"brand": BRAND, "price": "Achat unique", "title": "0 € d'abonnement obligatoire", "subtitle": "Hébergement libre · Propriété totale"},
    },
    {
        "index": 3, "number": 4, "role_fr": "Résultat", "duration": 4.0, "motion": "zoom_out",
        "title": "Rapide, élégant, prêt pour vos clients",
        "action": "Artisans et indépendants souriants accueillant leurs clients dans un atelier contemporain.",
        "narration": "Un site rapide, moderne et adapté mobile, prêt à convaincre vos clients dès aujourd'hui.",
        "video_prompt": "Warm contemporary design studio and boutique workshop, natural golden hour light, gentle camera pull-back",
        "overlay": {"brand": BRAND, "title": "Prêt sur mobile & ordinateur", "subtitle": "Performance immédiate · Image haut de gamme"},
    },
    {
        "index": 4, "number": 5, "role_fr": "Appel à l'action", "duration": 4.0, "motion": "zoom_in",
        "title": "Votre liberté numérique",
        "action": "Plan final minimaliste noir profond avec halo rouge subtil et slogan officiel SITEVORYX.",
        "narration": SLOGAN,
        "video_prompt": "Minimalist deep matte black studio backdrop with soft subtle crimson rim glow, refined metallic sheen",
        "overlay": {"brand": BRAND, "title": "Votre site professionnel, votre liberté.", "subtitle": SLOGAN, "cta": "Découvrir SITEVORYX"},
    },
]


def _render_sample_sitevoryx_screenshot(path: Path) -> Path:
    """Create a crisp representative website mockup (never touches external repos)."""
    w, h = 1280, 800
    img = Image.new("RGB", (w, h), (15, 17, 23))
    d = ImageDraw.Draw(img)
    f_logo = brand_text._load_font(26)
    f_h1 = brand_text._load_font(54)
    f_body = brand_text._load_font(24)
    f_sm = brand_text._load_font(20)

    # Top browser bar
    d.rectangle([0, 0, w, 58], fill=(24, 27, 36))
    for i, col in enumerate(((239, 68, 68), (245, 158, 11), (34, 197, 94))):
        d.ellipse([24 + i * 24, 21, 38 + i * 24, 35], fill=col)
    d.rounded_rectangle([140, 12, 680, 46], radius=16, fill=(14, 16, 22))
    d.text((164, 18), "https://votre-entreprise.fr", font=f_sm, fill=(165, 174, 190))

    # Header
    d.text((84, 96), BRAND, font=f_logo, fill=(239, 26, 45))
    d.rounded_rectangle([1010, 88, 1196, 134], radius=10, fill=(239, 26, 45))
    d.text((1044, 100), "Achat unique", font=f_sm, fill=(255, 255, 255))

    # Hero
    d.text((84, 200), "Votre site professionnel,", font=f_h1, fill=(255, 255, 255))
    d.text((84, 268), "votre liberté.", font=f_h1, fill=(239, 26, 45))
    d.text((84, 360), "Sans abonnement obligatoire. Design sur-mesure. 100 % à vous.", font=f_body, fill=(210, 216, 226))
    d.rounded_rectangle([84, 428, 360, 488], radius=12, fill=(239, 26, 45))
    d.text((126, 446), "Créer mon site", font=f_body, fill=(255, 255, 255))

    # 3 feature cards
    cards = [
        ("Achat unique", "Zéro loyer mensuel imposé."),
        ("Ultra rapide", "Optimisé mobile & bureau."),
        ("Libre", "Export et hébergement libres."),
    ]
    for idx, (ct, cd) in enumerate(cards):
        x0 = 84 + idx * 380
        d.rounded_rectangle([x0, 550, x0 + 350, 720], radius=16, fill=(25, 29, 39), outline=(68, 76, 94), width=2)
        d.text((x0 + 26, 586), ct, font=f_logo, fill=(255, 255, 255))
        d.text((x0 + 26, 636), cd, font=f_sm, fill=(185, 193, 208))

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG")
    return path


def _build_srt(scenes: list[dict[str, Any]]) -> str:
    def _ts(sec: float) -> str:
        ms = int(round(sec * 1000))
        hh, rem = divmod(ms, 3_600_000)
        mm, rem = divmod(rem, 60_000)
        ss, ms = divmod(rem, 1000)
        return f"{hh:02d}:{mm:02d}:{ss:02d},{ms:03d}"

    blocks = []
    t = 0.0
    for sc in scenes:
        dur = float(sc["duration"])
        blocks.append(f"{sc['number']}\n{_ts(t)} --> {_ts(t + dur)}\n{sc['narration']}\n")
        t += dur
    return "\n".join(blocks)


def build_sitevoryx_demo(
    home: str | Path,
    *,
    aspect: str = "9:16",
    render_clips: bool = False,
    screenshots: list[str | Path] | None = None,
    duration_target: int = 30,
) -> dict[str, Any]:
    """Create (or refresh) the SITEVORYX demo project & assets inside ``home``.

    Accepts real user-supplied ``screenshots`` (preferred — marked ``user_provided``).
    When omitted, generates a clean clearly labeled wireframe placeholder
    (``placeholder_wireframe``) and NEVER presents it as a real production capture.
    """
    home_p = Path(home)
    fmt = FORMATS.get(aspect, FORMATS["9:16"])
    demo_dir = home_p / "vyrola" / "demos" / "sitevoryx"
    demo_dir.mkdir(parents=True, exist_ok=True)
    user_shots = [Path(s).expanduser() for s in (screenshots or []) if s and Path(s).expanduser().is_file()]
    if user_shots:
        asset_source = "user_provided"
        shot_paths = user_shots
        shot_path = user_shots[0]
        asset_warning_fr = f"{len(user_shots)} capture(s) réelle(s) fournie(s) par l'utilisateur."
    else:
        asset_source = "placeholder_wireframe"
        shot_path = _render_sample_sitevoryx_screenshot(demo_dir / "sitevoryx-screen.png")
        shot_paths = [shot_path]
        asset_warning_fr = (
            "MAQUETTE PROVISOIRE : aucune capture réelle fournie. Importez vos vraies captures "
            "SITEVORYX avant publication pour éviter de présenter un visuel générique."
        )

    scenes: list[dict[str, Any]] = []
    queue_items: list[dict[str, Any]] = []
    t = 0.0
    for spec in SCENES_SPEC:
        dur = float(spec["duration"])
        sanitized = brand_text.sanitize_video_prompt_for_clean_text(spec["video_prompt"])
        ov_spec = dict(spec["overlay"])
        # Verify brand spelling strictly on every overlay & narration field.
        narration = brand_text.enforce_exact_terms(spec["narration"], [BRAND])
        ov_path = demo_dir / f"overlay-{aspect.replace(':', 'x')}-s{spec['number']}.png"
        brand_text.render_text_overlay(
            ov_path, min(fmt["width"], 720), min(fmt["height"], 1280) if aspect == "9:16" else (
                min(fmt["height"], 720) if aspect == "1:1" else min(fmt["height"], 900) if aspect == "4:5" else 405
            ),
            brand=ov_spec.get("brand", ""),
            title=ov_spec.get("title", ""),
            subtitle=ov_spec.get("subtitle", ""),
            price=ov_spec.get("price", ""),
            cta=ov_spec.get("cta", ""),
        )
        mockup_path: Path | None = None
        if spec.get("use_mockup"):
            picked_shot = shot_paths[spec["index"] % len(shot_paths)]
            mockup_path = demo_dir / f"mockup-{aspect.replace(':', 'x')}-s{spec['number']}.png"
            brand_text.render_screen_mockup(
                picked_shot, mockup_path,
                width=fmt["width"] // 2, height=fmt["height"] // 2,
                device=spec["use_mockup"],
            )
        sc = {
            "index": spec["index"],
            "number": spec["number"],
            "role_fr": spec["role_fr"],
            "start_second": t,
            "end_second": t + dur,
            "duration": dur,
            "title": spec["title"],
            "action": spec["action"],
            "narration": narration,
            "motion": spec["motion"],
            "prompt": sanitized["video_prompt"],
            "overlay_spec": ov_spec,
            "overlay_png": str(ov_path),
            "mockup_png": str(mockup_path) if mockup_path else "",
            "device_mockup": spec.get("use_mockup", ""),
            "state": "planned",
        }
        scenes.append(sc)
        queue_items.append({
            "index": spec["index"],
            "scene_number": spec["number"],
            "payload": {
                "title": spec["title"],
                "prompt": sanitized["video_prompt"],
                "motion": spec["motion"],
                "seconds": dur,
                "width": fmt["width"],
                "height": fmt["height"],
                "aspect": aspect,
                "mode": "turbo",
                "engine": "auto",
            },
        })
        t += dur

    srt_text = _build_srt(scenes)
    srt_path = demo_dir / "sitevoryx-fr.srt"
    srt_path.write_text(srt_text, encoding="utf-8")

    # Verify strict spelling across the entire SRT + description.
    check_res = brand_text.check_brand_accuracy(f"{DESCRIPTION_FR}\n{srt_text}", [BRAND, SLOGAN])
    if not check_res["ok"]:
        raise AssertionError(f"SITEVORYX brand guard failed: {check_res['missing']}")

    proj = projects.ProjectStore(home_p).upsert({
        "id": "demo-sitevoryx",
        "title": "SITEVORYX — Campagne officielle (Démo)",
        "mode": "turbo",
        "step": "storyboard",
        "category": "pub",
        "project_type": "pub",
        "language": "fr",
        "aspect": aspect,
        "format": fmt,
        "formats_supported": FORMATS,
        "brand": BRAND,
        "slogan": SLOGAN,
        "description_fr": DESCRIPTION_FR,
        "hashtags": HASHTAGS,
        "total_duration": t,
        "scenario": {"id": "demo-sitevoryx", "title": BRAND, "scenes": scenes},
        "scenes": scenes,
        "subtitles_srt": str(srt_path),
        "protected_terms": [BRAND],
    })
    pid = proj["id"]
    render_queue.RenderQueue(home_p).sync_scenes(pid, queue_items)

    rendered: list[str] = []
    if render_clips:
        eng = FFmpegMotionEngine()
        for sc in scenes:
            src = Path(sc["mockup_png"]) if sc["mockup_png"] else shot_path
            out_mp4 = demo_dir / f"preview-{aspect.replace(':', 'x')}-s{sc['number']}.mp4"
            eng.render_clip(src, out_mp4, seconds=min(2.0, sc["duration"]),
                            motion=sc["motion"], fps=16,
                            width=360 if aspect == "9:16" else 640,
                            height=640 if aspect == "9:16" else 360)
            rendered.append(str(out_mp4))

    return {
        "ok": True,
        "project_id": pid,
        "brand": BRAND,
        "slogan": SLOGAN,
        "aspect": aspect,
        "formats_supported": FORMATS,
        "scene_count": len(scenes),
        "total_duration": t,
        "description_fr": DESCRIPTION_FR,
        "hashtags": HASHTAGS,
        "subtitles_srt": str(srt_path),
        "screenshot_png": str(shot_path),
        "screenshots_used": [str(p) for p in shot_paths],
        "asset_source": asset_source,
        "is_placeholder": asset_source != "user_provided",
        "asset_warning_fr": asset_warning_fr,
        "brand_check": check_res,
        "rendered_previews": rendered,
        "scenes": scenes,
    }
