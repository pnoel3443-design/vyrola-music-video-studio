"""Magic Continuity — continuity control layer over a storyboard (Phase 3 §5).

Checks identity, face, hair, wardrobe, accessories, decor, lighting, character
positions, action coherence and scene joins across every scene.

Honesty rule (brief §5): this is a **textual consistency analysis** of the
scene briefs and prompts. It is NEVER presented as a real visual analysis of
generated images — the report says so in both languages.
"""
from __future__ import annotations

import re

DISCLAIMER = {
    "en": ("Textual continuity check of the scene briefs — NOT a visual analysis "
           "of generated images. Visual consistency can only be confirmed after "
           "the scenes are rendered."),
    "fr": ("Contrôle de continuité textuel des briefs de scènes — ce n'est PAS une "
           "analyse visuelle des images générées. La cohérence visuelle ne peut être "
           "confirmée qu'après le rendu des scènes."),
}

ASPECTS = {
    "identity": {"en": "Subject / character identity", "fr": "Identité du sujet / personnage"},
    "face": {"en": "Face", "fr": "Visage"},
    "hair": {"en": "Hair", "fr": "Coiffure"},
    "clothes": {"en": "Wardrobe", "fr": "Vêtements"},
    "accessories": {"en": "Accessories", "fr": "Accessoires"},
    "subject": {"en": "Main subject", "fr": "Sujet principal"},
    "finish": {"en": "Color / material / finish", "fr": "Couleur / matière / finition"},
    "decor": {"en": "Decor / set", "fr": "Décor"},
    "lighting": {"en": "Lighting & reflections", "fr": "Éclairage et reflets"},
    "position": {"en": "Framing / position", "fr": "Cadrage / position"},
    "actions": {"en": "Motion / action coherence", "fr": "Cohérence du mouvement"},
    "camera": {"en": "Camera & lens consistency", "fr": "Cohérence caméra / optique"},
    "joins": {"en": "Scene joins", "fr": "Raccords entre scènes"},
}

_FINISH = re.compile(r"\b(?:silver|matte|gloss|glossy|metallic|chrome|black|white|red|gold|golden|glass|marble|wood|leather|carbon|steel|brushed|polished|"
                     r"argenté|argentée|mat|brillant|métallisé|noir|blanc|rouge|doré|verre|marbre|bois|cuir|carbone|acier|poli|reflets|reflections)\b", re.I)
_SUBJECT = re.compile(r"\b(?:car|sports car|vehicle|bottle|perfume|watch|product|phone|laptop|shoe|dish|meal|building|villa|mountain|ocean|beach|forest|dog|cat|animal|"
                      r"voiture|véhicule|flacon|parfum|montre|produit|téléphone|ordinateur|plat|bâtiment|montagne|océan|plage|forêt|chien|chat)\b", re.I)
_CAMERA = re.compile(r"\b(?:slow|gentle|dolly|orbit|pan|tilt|tracking|static|locked|35mm|50mm|85mm|wide|close-up|medium|lens|anamorphic|"
                     r"lent|travelling|orbital|panoramique|fixe|plan large|gros plan|optique)\b", re.I)

_HAIR = re.compile(r"\b(?:hair|blonde|brunette|redhead|ponytail|braid|curly|straight|"
                   r"long dark|short|cheveux|blonde|brune|rousse|chignon|tressé)\b", re.I)
_FACE = re.compile(r"\b(?:eyes|face|scar|smile|freckles|cheekbones|beard|moustache|"
                   r"yeux|visage|cicatrice|sourire|taches de rousseur|barbe)\b", re.I)
_CLOTHES = re.compile(r"\b(?:dress|gown|jacket|suit|coat|hoodie|boots|stage (?:outfit|wear)|"
                      r"robe|veste|costume|manteau|bottes|tenue)\b", re.I)
_ACCESSORY = re.compile(r"\b(?:necklace|earrings|ring|glasses|hat|watch|crown|tiara|"
                        r"collier|boucles|bague|lunettes|chapeau|montre|couronne)\b", re.I)
_DECOR = re.compile(r"\b(?:stage|theatre|theater|rooftop|forest|city|beach|room|hall|club|studio|"
                    r"scène|théâtre|toit|forêt|ville|plage|salle|club|studio|décor|decor)\b", re.I)
_LIGHT = re.compile(r"\b(?:light|lighting|lit|glow|golden|neon|moonlight|sunset|spotlight|warm|cool|"
                    r"lumière|éclairage|éclairé|lueur|doré|néon|clair de lune|coucher|projecteur|chaud|froid)\b", re.I)
_POSITION = re.compile(r"\b(?:center|left|right|foreground|background|behind|front|standing|seated|kneeling|"
                       r"centre|gauche|droite|premier plan|arrière-plan|derrière|devant|debout|assis|agenouillé)\b", re.I)
_ACTION = re.compile(r"\b(?:sings|perform|dances|walks|runs|looks|turns|holds|plays|moves|"
                     r"chante|interprète|danse|marche|court|regarde|tourne|tient|joue|bouge)\b", re.I)


def _tokens(pattern: re.Pattern, text: str) -> set[str]:
    return {m.group(0).lower() for m in pattern.finditer(text or "")}


def _aspect_check(name: str, per_scene_tokens: list[set[str]], prompts: list[str]) -> dict:
    non_empty = [tokens for tokens in per_scene_tokens if tokens]
    shared = set.intersection(*non_empty) if len(non_empty) > 1 else (non_empty[0] if non_empty else set())
    missing = [i for i, tokens in enumerate(per_scene_tokens) if not tokens]
    divergent = [i for i, tokens in enumerate(per_scene_tokens)
                 if tokens and non_empty and tokens != non_empty[0]]
    status = "ok"
    details_en = []
    details_fr = []
    if missing:
        status = "warning"
        nums = [i + 1 for i in missing]
        details_en.append(f"not mentioned in scene(s) {nums}")
        details_fr.append(f"non mentionné dans la/les scène(s) {nums}")
    if len(divergent) > max(1, len(prompts) // 2):
        status = "warning"
        details_en.append("large variation between scenes — check before rendering")
        details_fr.append("forte variation entre les scènes — à vérifier avant le rendu")
    return {
        "aspect": name,
        "label_en": ASPECTS[name]["en"],
        "label_fr": ASPECTS[name]["fr"],
        "status": status,
        "shared_tokens": sorted(shared)[:8],
        "detail_en": "; ".join(details_en) or "consistent across scenes",
        "detail_fr": "; ".join(details_fr) or "cohérent entre les scènes",
    }


def check_continuity(scenario: dict) -> dict:
    """Run subject-aware continuity checks over the scenario's scenes."""
    from .prompt_optimizer import detect_subject_and_constraints

    scenes = scenario.get("scenes", [])
    prompts = [f"{s.get('prompt', '')} | {s.get('decor', '')} | {s.get('characters', '')} "
               f"| {s.get('action', '')}" for s in scenes]
    combined = " ".join([
        str(scenario.get("description") or ""),
        str(scenario.get("title") or ""),
        str(scenario.get("identity_block") or ""),
    ] + prompts[:2])
    analysis = detect_subject_and_constraints(combined)
    has_humans = bool(scenario.get("music_required", False)) or bool(analysis["has_humans"])
    subject = "person" if scenario.get("music_required", False) else analysis["subject"]

    checks = []
    if has_humans:
        identity_block = scenario.get("identity_block", "") or ""
        missing_identity = [i for i, prompt in enumerate(prompts)
                            if identity_block and identity_block.split(".")[0][:40] not in prompt]
        checks.append({
            "aspect": "identity",
            "label_en": ASPECTS["identity"]["en"], "label_fr": ASPECTS["identity"]["fr"],
            "status": "warning" if missing_identity else "ok",
            "shared_tokens": [],
            "detail_en": ("identity block missing in scene(s) "
                          f"{[i + 1 for i in missing_identity]}") if missing_identity else "identity block present in every scene",
            "detail_fr": ("bloc identité absent des scènes "
                          f"{[i + 1 for i in missing_identity]}") if missing_identity else "bloc identité présent dans chaque scène",
        })
        aspect_pairs = (
            ("face", _FACE), ("hair", _HAIR), ("clothes", _CLOTHES),
            ("accessories", _ACCESSORY), ("decor", _DECOR),
            ("lighting", _LIGHT), ("position", _POSITION), ("actions", _ACTION),
        )
    else:
        aspect_pairs = (
            ("subject", _SUBJECT), ("finish", _FINISH), ("decor", _DECOR),
            ("lighting", _LIGHT), ("camera", _CAMERA),
        )

    for name, pattern in aspect_pairs:
        checks.append(_aspect_check(name, [_tokens(pattern, p) for p in prompts], prompts))

    # Scene joins: consecutive scenes must share subject/characters and decor.
    join_issues = []
    for i in range(len(scenes) - 1):
        a, b = scenes[i], scenes[i + 1]
        if (a.get("characters", "") != b.get("characters", "")
                or a.get("decor", "") != b.get("decor", "")):
            join_issues.append(i + 1)
    noun_en = "characters/decor" if has_humans else "subject/decor"
    noun_fr = "personnages/décor" if has_humans else "sujet/décor"
    checks.append({
        "aspect": "joins",
        "label_en": ASPECTS["joins"]["en"], "label_fr": ASPECTS["joins"]["fr"],
        "status": "warning" if join_issues else "ok",
        "shared_tokens": [],
        "detail_en": (f"{noun_en} change between scenes {join_issues}"
                      if join_issues else f"{noun_en} continuous across cuts"),
        "detail_fr": (f"{noun_fr} changent entre les scènes {join_issues}"
                      if join_issues else f"{noun_fr} continus entre les plans"),
    })

    warnings = sum(1 for c in checks if c["status"] == "warning")
    score = round(1.0 - warnings / max(1, len(checks)), 2)
    return {
        "kind": "textual",
        "check_type": "textual_only",
        "visual_checked": False,
        "subject": subject,
        "has_humans": has_humans,
        "disclaimer_en": DISCLAIMER["en"],
        "disclaimer_fr": DISCLAIMER["fr"],
        "honesty_note_fr": ("Sans modèle vision local (VLM), l'identité visuelle exacte entre deux clips T2V indépendants "
                            "(ex. FastMetal) n'est pas garantie à 100 %. Pour un objet/visage fixe, utilisez Image First + I2V ou le même clip."),
        "honesty_note_en": ("Without a local vision model (VLM), exact visual identity across independent T2V clips "
                            "(e.g. FastMetal) is not 100% guaranteed. For a locked object/face, use Image First + I2V or reuse one clip."),
        "checks": checks,
        "warnings": warnings,
        "score": score,
    }


# ---------------------------------------------------------------------------
# Phase 4 — MAGIC CONTINUITY ULTRA: technical metrics + visual inspection pack
# ---------------------------------------------------------------------------

def evaluate_visual_pair(image_a: str | Path, image_b: str | Path, *, max_side: int = 512) -> dict:
    """Compute auxiliary pixel metrics (PSNR, SSIM-like, RGB histogram corr, luma delta).

    **Important:** These metrics are auxiliary indicators only — they CANNOT
    confirm face, vehicle, product, logo, or decor identity by themselves.
    Always inspect generated images visually via ``build_visual_inspection_pack``.
    """
    from pathlib import Path as _Path
    import math
    import numpy as np
    from PIL import Image, ImageFilter

    pa, pb = _Path(image_a), _Path(image_b)
    if not pa.is_file() or not pb.is_file():
        return {"ok": False, "error": "missing_image"}
    with Image.open(pa) as ia, Image.open(pb) as ib:
        ra = ia.convert("RGB")
        rb = ib.convert("RGB")
        ra.thumbnail((max_side, max_side))
        rb = rb.resize(ra.size, Image.Resampling.LANCZOS)
        a = np.asarray(ra, dtype=np.float32)
        b = np.asarray(rb, dtype=np.float32)
        mse = float(np.mean((a - b) ** 2))
        psnr = 99.0 if mse < 1e-9 else round(20.0 * math.log10(255.0 / math.sqrt(mse)), 2)
        ga = 0.299 * a[:, :, 0] + 0.587 * a[:, :, 1] + 0.114 * a[:, :, 2]
        gb = 0.299 * b[:, :, 0] + 0.587 * b[:, :, 1] + 0.114 * b[:, :, 2]
        mu_a, mu_b = float(ga.mean()), float(gb.mean())
        va, vb = float(ga.var()), float(gb.var())
        cov = float(((ga - mu_a) * (gb - mu_b)).mean())
        c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
        ssim = round(((2 * mu_a * mu_b + c1) * (2 * cov + c2)) / ((mu_a**2 + mu_b**2 + c1) * (va + vb + c2)), 4)

        corrs = []
        for ch in range(3):
            ha, _ = np.histogram(a[:, :, ch], bins=32, range=(0, 256))
            hb, _ = np.histogram(b[:, :, ch], bins=32, range=(0, 256))
            if ha.std() > 1e-6 and hb.std() > 1e-6:
                corrs.append(float(np.corrcoef(ha, hb)[0, 1]))
        hist_corr = round(sum(corrs) / len(corrs), 4) if corrs else 1.0

        sharp_a = round(float(np.asarray(ra.convert("L").filter(ImageFilter.FIND_EDGES), dtype=np.float32).var()), 1)
        sharp_b = round(float(np.asarray(rb.convert("L").filter(ImageFilter.FIND_EDGES), dtype=np.float32).var()), 1)
        return {
            "ok": True,
            "size": f"{ra.width}x{ra.height}",
            "psnr_db": psnr,
            "ssim": ssim,
            "hist_corr": hist_corr,
            "luma_delta": round(mu_b - mu_a, 2),
            "sharpness_ref": sharp_a,
            "sharpness_gen": sharp_b,
            "auxiliary_only": True,
        }


def build_visual_inspection_pack(
    project_id: str,
    items: list[dict],
    out_dir: str | Path,
    *,
    title: str = "",
    tile_width: int = 384,
    tile_height: int = 216,
) -> dict:
    """Generate a PNG contact sheet + self-contained HTML human visual inspection report.

    Each entry in ``items`` may contain:
    ``{"scene_id": "sc-001", "category": "character|vehicle|product|decor|scene",
       "label": "...", "reference_image": "/path/ref.png", "generated_image": "/path/gen.png",
       "prompt": "...", "verdict": "pending|approved|needs_regen", "metrics": {...}}``.
    """
    import base64
    import html
    import io
    from pathlib import Path as _Path
    from PIL import Image, ImageDraw, ImageOps

    out = _Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    safe_pid = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(project_id or "project"))[:64]
    sheet_path = out / f"inspection-{safe_pid}.png"
    html_path = out / f"inspection-{safe_pid}.html"

    rows = list(items or [])
    pad = 16
    header_h = 44
    row_h = tile_height + 44
    canvas_w = pad * 3 + tile_width * 2
    canvas_h = header_h + max(1, len(rows)) * (row_h + pad) + pad
    sheet = Image.new("RGB", (canvas_w, canvas_h), (12, 16, 26))
    draw = ImageDraw.Draw(sheet)
    heading = title or f"VYROLA Visual Continuity Inspection — {safe_pid}"
    draw.text((pad, 14), heading[:96], fill=(94, 234, 212))

    def _fit_tile(path_str: str, placeholder: str) -> Image.Image:
        p = _Path(path_str) if path_str else None
        if p and p.is_file():
            try:
                with Image.open(p) as im:
                    return ImageOps.pad(im.convert("RGB"), (tile_width, tile_height), color=(18, 24, 38))
            except Exception:                                 # noqa: BLE001
                pass
        blank = Image.new("RGB", (tile_width, tile_height), (24, 31, 48))
        d = ImageDraw.Draw(blank)
        d.text((16, tile_height // 2 - 8), placeholder, fill=(148, 163, 184))
        return blank

    def _to_data_uri(im: Image.Image) -> str:
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=84)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    html_cards: list[str] = []
    for idx, item in enumerate(rows):
        y = header_h + idx * (row_h + pad)
        sid = str(item.get("scene_id") or f"item-{idx + 1}")
        cat = str(item.get("category") or "scene")
        label = str(item.get("label") or sid)
        ref_p = str(item.get("reference_image") or "")
        gen_p = str(item.get("generated_image") or "")
        metrics = item.get("metrics") or (evaluate_visual_pair(ref_p, gen_p) if ref_p and gen_p else {})
        verdict = str(item.get("verdict") or "pending")

        ref_tile = _fit_tile(ref_p, "No reference image")
        gen_tile = _fit_tile(gen_p, "Not yet generated")
        sheet.paste(ref_tile, (pad, y + 24))
        sheet.paste(gen_tile, (pad * 2 + tile_width, y + 24))
        draw.rectangle([pad - 1, y + 23, pad + tile_width, y + 24 + tile_height], outline=(56, 189, 248))
        draw.rectangle([pad * 2 + tile_width - 1, y + 23, pad * 2 + tile_width * 2, y + 24 + tile_height], outline=(168, 85, 247))
        m_txt = (f"PSNR {metrics['psnr_db']} dB · SSIM {metrics['ssim']} · Hist {metrics['hist_corr']}"
                 if metrics.get("ok") else "Visual check only")
        draw.text((pad, y + 4), f"[{cat.upper()}] {label[:48]}  |  {m_txt}  |  {verdict.upper()}", fill=(226, 232, 240))

        html_cards.append(
            f"<section class='card' data-sid='{html.escape(sid)}'>"
            f"<div class='meta'><span class='badge'>{html.escape(cat)}</span>"
            f"<strong>{html.escape(label)}</strong>"
            f"<span class='m'>{html.escape(m_txt)}</span>"
            f"<label class='chk'><input type='checkbox' {'checked' if verdict == 'approved' else ''}> OK visuel</label></div>"
            f"<div class='pair'><figure><img src='{_to_data_uri(ref_tile)}' alt='ref'><figcaption>Référence</figcaption></figure>"
            f"<figure><img src='{_to_data_uri(gen_tile)}' alt='gen'><figcaption>Généré ({html.escape(sid)})</figcaption></figure></div>"
            f"<p class='prompt'>{html.escape(str(item.get('prompt') or '')[:260])}</p></section>"
        )

    sheet.save(sheet_path, format="PNG")
    doc = (
        "<!doctype html><html lang='fr'><head><meta charset='utf-8'>"
        f"<title>{html.escape(heading)}</title>"
        "<style>body{background:#090d16;color:#e2e8f0;font-family:system-ui,sans-serif;margin:24px}"
        "h1{color:#2dd4bf;font-size:20px}p.note{color:#94a3b8;font-size:13px;max-width:860px}"
        ".card{background:#111827;border:1px solid #1f2937;border-radius:12px;padding:14px;margin:16px 0}"
        ".meta{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:10px}"
        ".badge{background:#7c3aed;color:#fff;padding:2px 8px;border-radius:999px;font-size:11px;text-transform:uppercase}"
        ".m{color:#38bdf8;font-size:12px;margin-left:auto}.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px}"
        "figure{margin:0}img{width:100%;border-radius:8px;border:1px solid #334155}"
        "figcaption{font-size:12px;color:#94a3b8;margin-top:4px}.prompt{font-size:12px;color:#cbd5e1;margin:8px 0 0}</style>"
        f"</head><body><h1>{html.escape(heading)}</h1>"
        "<p class='note'>Inspection visuelle obligatoire : les scores PSNR, SSIM et histogrammes sont des "
        "indicateurs auxiliaires uniquement. Vérifiez visuellement les visages/coiffures/vêtements, véhicules "
        "(jantes, phares, calandre, carrosserie), produits, logos/textes et décors avant validation finale.</p>"
        "<div class='note' style='border-left:3px solid #f59e0b;margin-bottom:14px'>"
        "<b>Liste de contrôle visuelle :</b>"
        " <label><input type='checkbox'> Même sujet / personnage / véhicule (jantes, phares, calandre)</label> ·"
        " <label><input type='checkbox'> Aucun logo / emblème parasite (si « sans logo »)</label> ·"
        " <label><input type='checkbox'> Aucune plaque d'immatriculation déformée</label> ·"
        " <label><input type='checkbox'> Orthographe exacte des marques (ex. SITEVORYX)</label> ·"
        " <label><input type='checkbox'> Décor, architecture, lumière et couleurs cohérents</label>"
        "</div>"
        + "".join(html_cards)
        + "</body></html>"
    )
    html_path.write_text(doc, encoding="utf-8")
    return {
        "ok": True,
        "project_id": safe_pid,
        "count": len(rows),
        "sheet_path": str(sheet_path),
        "html_path": str(html_path),
    }


def check_continuity_ultra(
    scenario: dict,
    *,
    reference_entries: list[dict] | None = None,
    scene_images: dict[str, str] | None = None,
) -> dict:
    """Enriched continuity check combining textual rules, reference library & auxiliary pixel QA."""
    base = check_continuity(scenario)
    refs = list(reference_entries or [])
    imgs = dict(scene_images or {})
    scenes = list(scenario.get("scenes") or [])

    categories_present = sorted({str(r.get("category") or "") for r in refs if r.get("category")})
    primary_ref_img = next((r.get("image_path") for r in refs if r.get("image_path") and r.get("locked")), "")
    visual_pairs = []
    for i, sc in enumerate(scenes):
        sid = str(sc.get("scene_id") or f"sc-{i + 1:03d}")
        gen = imgs.get(sid) or str(sc.get("image_path") or "")
        ref = str(sc.get("reference_image") or primary_ref_img or "")
        if gen and ref and gen != ref:
            m = evaluate_visual_pair(ref, gen)
            visual_pairs.append({"scene_id": sid, "reference": ref, "generated": gen, "metrics": m})

    extra_note_fr = (
        "Validation visuelle humaine requise pour personnages, véhicules, produits et décors — "
        "PSNR/SSIM/histogrammes restent des indicateurs auxiliaires."
    )
    extra_note_en = (
        "Human visual inspection is required for characters, vehicles, products and decors — "
        "PSNR/SSIM/histograms are auxiliary indicators only."
    )
    base["kind"] = "ultra_textual_plus_auxiliary_visual" if visual_pairs else "textual_plus_references"
    base["check_type"] = "requires_human_visual_inspection"
    base["reference_count"] = len(refs)
    base["reference_categories"] = categories_present
    base["visual_pairs"] = visual_pairs
    base["visual_checked"] = bool(visual_pairs)
    base["human_inspection_required"] = True
    base["inspection_note_fr"] = extra_note_fr
    base["inspection_note_en"] = extra_note_en
    return base


def record_visual_review(home: str | Path, project_id: str, scene_id: str, *, verdict: str, notes: str = "") -> dict:
    """Persist a user's human visual inspection verdict (approved / needs_regen / pending)."""
    from pathlib import Path as _Path
    import time
    from mmv.storage import identifier, read_json, write_json

    v = (verdict or "pending").strip().lower()
    if v not in ("pending", "approved", "needs_regen"):
        raise ValueError("verdict must be 'pending', 'approved', or 'needs_regen'")
    pid = identifier(str(project_id).strip())
    path = _Path(home) / "vyrola" / "continuity" / f"{pid}-reviews.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    data = read_json(path)
    if not isinstance(data, dict):
        data = {}
    data[str(scene_id)] = {"scene_id": str(scene_id), "verdict": v, "notes": (notes or "").strip(), "updated_at": time.time()}
    write_json(path, data)
    return data


def load_visual_reviews(home: str | Path, project_id: str) -> dict:
    """Return persisted human visual inspection verdicts for ``project_id``."""
    from pathlib import Path as _Path
    from mmv.storage import identifier, read_json

    pid = identifier(str(project_id).strip())
    path = _Path(home) / "vyrola" / "continuity" / f"{pid}-reviews.json"
    data = read_json(path)
    return data if isinstance(data, dict) else {}

