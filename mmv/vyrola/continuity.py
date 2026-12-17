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
