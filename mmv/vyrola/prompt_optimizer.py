"""Magic Prompt Optimizer (§10) — turns a simple user brief into an engine-ready prompt.

Covers framing, camera movement, lighting, atmosphere, motion, decor, characters,
style, continuity, and negative prompts (only when the target engine supports them).
Uses local Ollama automatically when available; falls back cleanly to deterministic
structuring offline. All outputs are vetted by Magic Safety before returning.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re

from . import ollama as ollama_mod
from . import safety as safety_mod

DEFAULT_NEGATIVE = (
    "blurry, distorted anatomy, extra limbs, flickering text, watermark, logo, "
    "low resolution, overexposed highlights, jittery camera"
)

ENGINE_PROFILES = {
    "fastmetal": {
        "supports_negative": False,
        "max_chars": 600,
        "guidance": "Single concise cinematic paragraph for Wan/FastMetal MLX T2V (no negative prompt support — describe what IS visible cleanly). Emphasize subject, lighting, texture and camera move. Avoid markdown.",
        "negative_supported_note": "Checked-in FastMetal MLX scripts (mlx_wan22_generate.py / mlx_wan_prompt_to_video.py) do NOT accept --negative-prompt.",
    },
    "fastwan": {
        "supports_negative": True,
        "max_chars": 800,
        "guidance": "Single vivid paragraph for Wan2.1/2.2 FastWan-QAD. Describe continuous temporal motion, physical lighting, lens and framing. Avoid markdown.",
    },
    "phosphene": {
        "supports_negative": True,
        "max_chars": 900,
        "guidance": "Natural cinematic prose for LTX/Phosphene on Apple Silicon. Describe scene, camera movement, lighting and ambient sound cues.",
    },
    "wangp": {
        "supports_negative": True,
        "max_chars": 800,
        "guidance": "Concise visual prompt for WanGP image-to-video / text-to-video. Focus on action, camera trajectory and texture.",
    },
    "flux2_klein_4b": {
        "supports_negative": False,
        "max_chars": 650,
        "guidance": "Concise photographic prompt for FLUX.2-klein-4B (256-token budget, no negative prompt). Describe subject, framing, lens, light and surface textures.",
    },
    "z_image_turbo": {
        "supports_negative": False,
        "max_chars": 650,
        "guidance": "Concise visual prompt for Z-Image-Turbo (CFG-free, no negative prompt). Focus on crisp composition, natural lighting and materials.",
    },
    "local_h3": {
        "supports_negative": False,
        "max_chars": 1500,
        "guidance": "Rich single-shot cinematographic description compatible with Mondo/H3.",
    },
    "ffmpeg_motion": {
        "supports_negative": False,
        "max_chars": 400,
        "guidance": "Short camera-motion cue (zoom in/out, pan left/right, tilt up, drift, static) — FFmpeg animates a still image, not character AI motion.",
    },
}

_SUBJECT_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("person", re.compile(
        r"\b(?:person|people|man|woman|singer|actor|actress|model|chef|dancer|presenter|host|couple|family|friend|child|driver|athlete|portrait|crowd|"
        r"personne|gens|homme|femme|chanteur|chanteuse|acteur|actrice|mannequin|danseur|présentateur|hôte|couple|famille|ami|conducteur|pilote|athlète|foule|visage|humain|humains|mains)\b",
        re.I,
    )),
    ("vehicle", re.compile(
        r"\b(?:car|cars|sports car|supercar|coupe|sedan|suv|truck|motorcycle|motorbike|bike|bicycle|yacht|boat|jet|airplane|aircraft|train|ferrari|porsche|lamborghini|bugatti|tesla|vehicle|"
        r"voiture|voitures|automobile|coupé|berline|camion|moto|vélo|bateau|avion|véhicule|bolide|carrosserie|jantes|showroom)\b",
        re.I,
    )),
    ("food", re.compile(
        r"\b(?:dish|meal|food|pasta|pizza|burger|cake|dessert|coffee|espresso|tea|wine|cocktail|recipe|chocolate|bread|croissant|kitchen|cooking|bakery|restaurant|sushi|salad|steak|"
        r"plat|repas|cuisine|recette|pâtes|gâteau|café|thé|vin|chocolat|pain|boulangerie|salade|pâtisserie|ingrédients)\b",
        re.I,
    )),
    ("animal", re.compile(
        r"\b(?:dog|cat|lion|tiger|wolf|horse|bird|eagle|whale|dolphin|wildlife|bear|fox|deer|elephant|fish|puppy|kitten|animal|"
        r"chien|chat|lionne|tigre|loup|cheval|oiseau|aigle|baleine|dauphin|ours|renard|cerf|éléphant|poisson|faune|animaux)\b",
        re.I,
    )),
    ("product", re.compile(
        r"\b(?:product|bottle|perfume|watch|sneaker|shoe|phone|smartphone|laptop|headphones|camera|bag|handbag|jewelry|ring|cosmetic|cream|serum|packaging|gadget|speaker|furniture|chair|lamp|packshot|"
        r"produit|bouteille|flacon|parfum|montre|chaussure|basket|téléphone|ordinateur|casque|appareil photo|sac|bijou|bague|cosmétique|crème|sérum|emballage|enceinte|meuble|chaise|lampe)\b",
        re.I,
    )),
    ("architecture", re.compile(
        r"\b(?:building|skyscraper|house|villa|apartment|interior|exterior|bridge|cathedral|museum|hotel|office|lobby|architecture|room|marble|facade|loft|"
        r"bâtiment|immeuble|gratte-ciel|maison|appartement|intérieur|extérieur|pont|cathédrale|musée|hôtel|bureau|hall|pièce|marbre|façade)\b",
        re.I,
    )),
    ("landscape", re.compile(
        r"\b(?:mountain|mountains|ocean|sea|beach|forest|desert|waterfall|lake|river|sunset|sunrise|sky|clouds|valley|canyon|island|snow|glacier|nature|landscape|coast|"
        r"montagne|montagnes|océan|mer|plage|forêt|désert|cascade|lac|rivière|coucher de soleil|lever de soleil|ciel|nuages|vallée|île|neige|paysage|côte)\b",
        re.I,
    )),
]

_NO_PEOPLE_RE = re.compile(r"\b(?:sans\s+(?:personne|personnages?|humains?|gens|visages?|conducteur|public|foule)|no\s+(?:people|humans?|person|persons|crowd|faces?|driver|characters?)|empty\s+(?:room|showroom|street)|vide\s+de\s+monde)\b", re.I)
_NO_TEXT_RE = re.compile(r"\b(?:sans\s+(?:texte|textes|sous-titres|titres|écriture|lettres|plaque|immatriculation)|no\s+(?:text|titles?|captions?|subtitles?|words?|letters?|license\s+plates?)|textless)\b", re.I)
_NO_LOGO_RE = re.compile(r"\b(?:sans\s+(?:logo|logos|marque|marques|emblème|embleme|badge|sigle|filigrane|watermark)|no\s+(?:logo|logos|brand|branding|emblem|badge|hood\s+ornament|watermark)|unbranded)\b", re.I)
_NO_NARRATION_RE = re.compile(r"\b(?:sans\s+(?:narration|voix(?:\s*off)?|dialogue|paroles|commentaire)|no\s+(?:narration|voice(?:\s*over)?|dialogue|speech)|silent|muet)\b", re.I)
_SLOW_CAM_RE = re.compile(r"\b(?:caméra\s+lente?|mouvements?\s+(?:de\s+caméra\s+)?(?:très\s+)?lents?|plans?\s+lents?|travelling\s+lent|lentement|doucement|au\s+ralenti|slow\s+(?:camera|motion|dolly|pan|orbit|move|movement|tracking|glide|push|pull)|gentle\s+(?:camera|motion|move|movement|drift)|smooth\s+slow|very\s+slow)\b", re.I)
_FAST_CAM_RE = re.compile(r"\b(?:rapide|dynamique|nerveux|frénétique|fast\s+(?:camera|dolly|cuts?|pace)|whip[\s-]pan|energetic)\b", re.I)
_STATIC_CAM_RE = re.compile(r"\b(?:plan\s+fixe|caméra\s+fixe|statique|locked[\s-]off|static\s+camera|tripod)\b", re.I)
_INDOOR_RE = re.compile(r"\b(?:showroom|studio|intérieur|interieur|indoor|galerie|gallery|musée|musee|salon|bureau|office|appartement|cuisine|kitchen|boutique|magasin|garage|atelier|entrepôt|warehouse|hall|lobby)\b", re.I)
_OUTDOOR_WATER_RE = re.compile(r"\b(?:lac|lacs|lake|lakes|rivière|river|océan|ocean|mer|sea|plage|beach|étang|pond|cascade|waterfall)\b", re.I)

# Simple FR→EN visual glossary for concise deterministic T2V fallback prompts when Ollama is off.
_FR_TO_EN_VISUAL = [
    (r"\bune vidéo publicitaire photoréaliste d['’]?", ""),
    (r"\bvidéo publicitaire\b", "commercial film"),
    (r"\bphotoréaliste\b", "photorealistic"),
    (r"\bvoiture de sport argentée\b", "silver sports car"),
    (r"\bvoiture de sport\b", "sports car"),
    (r"\bvoiture\b", "car"),
    (r"\bshowroom en marbre de luxe\b", "luxury marble showroom"),
    (r"\bshowroom en marbre\b", "marble showroom"),
    (r"\bmarbre de luxe\b", "luxury marble"),
    (r"\breflets naturels\b", "natural reflections"),
    (r"\breflets\b", "reflections"),
    (r"\bmouvement(?: de)? caméra lent\b", ""),
    (r"\bcaméra lente?\b", ""),
    (r"\bsans texte\b", ""),
    (r"\bsans logos?\b", ""),
    (r"\bsans narration\b", ""),
    (r"\bsans voix(?: off)?\b", ""),
    (r"\bsans filigrane\b", ""),
    (r"\bsans personne\b", ""),
    (r"\bsans humains?\b", ""),
    (r"\bflacon de parfum\b", "perfume bottle"),
    (r"\bmontre de luxe\b", "luxury watch"),
    (r"\bcoucher de soleil\b", "sunset"),
    (r"\blever de soleil\b", "sunrise"),
    (r"\blumières? naturelles?\b", "natural lighting"),
    (r"\béclairage doux\b", "soft lighting"),
    (r"\bplage tropicale\b", "tropical beach"),
    (r"\bforêt dense\b", "dense forest"),
    (r"\bmontagnes enneigées\b", "snow-capped mountains"),
    (r"\bdans un\b", "in a"),
    (r"\bdans une\b", "in a"),
    (r"\bsur un\b", "on a"),
    (r"\bsur une\b", "on a"),
    (r"\bd['’]une\b", "of a"),
    (r"\bd['’]un\b", "of a"),
    (r"\bavec\b", "with"),
]


def detect_subject_and_constraints(text: str, *, characters: str = "") -> dict:
    """Classify the primary visual subject and extract explicit user constraints."""
    combined = f"{text or ''} {characters or ''}".strip()
    no_people = bool(_NO_PEOPLE_RE.search(combined))
    no_text = bool(_NO_TEXT_RE.search(combined))
    no_logo = bool(_NO_LOGO_RE.search(combined))
    no_narration = bool(_NO_NARRATION_RE.search(combined))
    slow_camera = bool(_SLOW_CAM_RE.search(combined))
    fast_camera = bool(_FAST_CAM_RE.search(combined)) and not slow_camera
    static_camera = bool(_STATIC_CAM_RE.search(combined))
    is_indoor = bool(_INDOOR_RE.search(combined)) and not bool(_OUTDOOR_WATER_RE.search(combined))

    # Strip negated clauses before detecting subject so "sans personne" does not trigger "person".
    stripped = _NO_PEOPLE_RE.sub(" ", combined)
    subject = "general"
    for label, pat in _SUBJECT_PATTERNS:
        if pat.search(stripped):
            subject = label
            break
    # Treat generic placeholder strings as no human explicitly requested.
    char_clean = (characters or "").strip().lower()
    explicit_human_char = bool(
        char_clean and char_clean not in ("subject matching the brief", "sujet du brief", "wildlife / landscape")
        and _SUBJECT_PATTERNS[0][1].search(_NO_PEOPLE_RE.sub(" ", char_clean))
    )
    has_humans = (subject == "person" or explicit_human_char) and not no_people
    if subject == "person" and no_people:
        # Re-scan without person pattern
        for label, pat in _SUBJECT_PATTERNS[1:]:
            if pat.search(stripped):
                subject = label
                break
        else:
            subject = "general"

    constraints: list[str] = []
    if no_people:
        constraints.append("no_people")
    if no_text:
        constraints.append("no_text")
    if no_logo:
        constraints.append("no_logo")
    if no_narration:
        constraints.append("no_narration")
    if slow_camera:
        constraints.append("slow_camera")
    elif static_camera:
        constraints.append("static_camera")
    elif fast_camera:
        constraints.append("fast_camera")

    if is_indoor:
        constraints.append("indoor_setting")

    return {
        "subject": subject,
        "has_humans": has_humans,
        "no_people": no_people,
        "no_text": no_text,
        "no_logo": no_logo,
        "no_narration": no_narration,
        "slow_camera": slow_camera,
        "fast_camera": fast_camera,
        "static_camera": static_camera,
        "is_indoor": is_indoor,
        "constraints": constraints,
    }


def _clean_visual_core(raw: str) -> str:
    """Turn a FR/EN brief into a clean visual phrase without directive boilerplate."""
    s = (raw or "").strip()
    for pat, repl in _FR_TO_EN_VISUAL:
        s = re.sub(pat, repl, s, flags=re.I)
    s = re.sub(r"\s*,\s*,+", ", ", s)
    s = re.sub(r"^[\s,.;:\-–]+|[\s,.;:\-–]+$", "", s)
    s = re.sub(r"\s{2,}", " ", s)
    return s or (raw or "").strip()


def _resolve_camera(camera: str, analysis: dict) -> str:
    cam = (camera or "slow dolly-in").strip()
    if analysis.get("static_camera"):
        return "locked-off static frame"
    if analysis.get("slow_camera"):
        # Eliminate contradictions like "fast dolly-in" or "whip-pan" when user asked slow camera.
        if re.search(r"\b(?:fast|whip|energetic|rapid|quick|handheld)\b", cam, re.I):
            return "slow smooth dolly-in"
        if "slow" not in cam.lower() and "gentle" not in cam.lower():
            return f"slow {cam.lower()}"
    return cam

STYLE_HINTS = {
    "cinematic": ("35mm anamorphic film look, shallow depth of field, rich shadow contrast", "dramatic motivated key light, subtle rim light"),
    "photorealistic": ("naturalistic documentary photography, crisp micro-texture, true-to-life color", "soft natural daylight with gentle bounce"),
    "cuisine": ("appetizing commercial food cinematography, tactile surface detail, warm grade", "warm bright side lighting highlighting steam and gloss"),
    "pub": ("high-end commercial product film, sleek reflections, crisp color separation", "controlled studio softbox with crisp specular highlights"),
    "doc": ("natural-history telephoto cinema, authentic textures, restrained color grading", "natural golden-hour ambient light"),
    "humour": ("bright crisp comedy cinematography, sharp facial readability, clean staging", "even warm practical lighting"),
    "3d": ("stylized feature-quality 3D render, smooth subsurface scattering, vibrant palette", "sculpted three-point cinematic lighting"),
    "cartoon": ("clean hand-drawn 2D animation aesthetic, expressive silhouettes, bold cel shading", "clear flat-key stylized lighting"),
    "vintage": ("16mm vintage film stock, gentle organic grain, warm nostalgic highlights", "soft tungsten practical lighting"),
    "fantasy": ("mythical cinematic art direction, atmospheric depth haze, lush palette", "volumetric rays and glowing practical accents"),
}


@dataclass
class OptimizedPrompt:
    prompt: str
    negative_prompt: str = ""
    supports_negative: bool = False
    engine: str = "fastmetal"
    generator: str = "deterministic"
    fields: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "prompt": self.prompt,
            "negative_prompt": self.negative_prompt,
            "supports_negative": self.supports_negative,
            "engine": self.engine,
            "generator": self.generator,
            "fields": dict(self.fields),
        }


def optimize_prompt(
    description: str,
    *,
    engine: str = "fastmetal",
    style: str = "cinematic",
    framing: str = "medium shot",
    camera: str = "slow dolly-in",
    lighting: str = "",
    mood: str = "cinematic and engaging",
    motion: str = "",
    decor: str = "",
    characters: str = "",
    continuity: str = "",
    negative_prompt: str | None = None,
    use_ollama: bool = False,
    ollama_model: str | None = None,
) -> dict:
    """Build a structured, safety-checked prompt tailored to ``engine``."""
    raw = (description or "").strip()
    if not raw:
        raise ValueError("A description is required to optimize a prompt")

    check = safety_mod.check_text(
        "\n".join(x for x in (raw, decor, characters, motion, mood, continuity) if x),
        stage="prompt",
    )
    if not check.allowed:
        raise ValueError(f"{check.message_fr} / {check.message_en}")

    profile = ENGINE_PROFILES.get(engine, ENGINE_PROFILES["fastmetal"])
    style_desc, default_light = STYLE_HINTS.get((style or "cinematic").lower(), STYLE_HINTS["cinematic"])
    lit = (lighting or "").strip() or default_light
    analysis = detect_subject_and_constraints(raw, characters=characters)
    cam = _resolve_camera(camera, analysis)
    core = _clean_visual_core(raw)

    default_continuity = (
        "consistent subject, lighting and lens across adjacent shots"
        if not analysis["has_humans"]
        else "consistent appearance, lighting and lens across adjacent shots"
    )
    fields = {
        "framing": (framing or "medium shot").strip(),
        "camera": cam,
        "lighting": lit,
        "mood": (mood or "").strip(),
        "motion": (motion or "").strip(),
        "decor": (decor or "").strip(),
        "characters": (characters or "").strip() if analysis["has_humans"] else "",
        "style": style_desc,
        "continuity": (continuity or default_continuity).strip(),
        "subject": analysis["subject"],
        "has_humans": analysis["has_humans"],
        "constraints": list(analysis["constraints"]),
    }

    if engine == "ffmpeg_motion":
        assembled = f"{core}. Camera move: {cam}."
    else:
        pieces = [f"{fields['framing'].capitalize()}, {cam}.", core.rstrip(".") + "."]
        if fields["decor"] and fields["decor"].lower() not in core.lower():
            pieces.append(f"Setting: {fields['decor'].rstrip('.')}.")
        if fields["characters"]:
            pieces.append(f"Subject: {fields['characters'].rstrip('.')}.")
        if fields["motion"]:
            pieces.append(f"{fields['motion'].rstrip('.')}.")
        elif analysis["subject"] == "vehicle":
            pieces.append("Subtle light reflections gliding smoothly across polished surfaces.")
        elif analysis["subject"] == "product":
            pieces.append("Crisp specular highlights shifting gently across surface materials.")
        pieces.append(f"{lit.rstrip('.')}, {style_desc.rstrip('.')}.")
        if continuity and continuity.strip():
            pieces.append(f"{continuity.strip().rstrip('.')}.")
        # Positive-framing constraint cues (critical when engine lacks --negative-prompt).
        clean_bits: list[str] = []
        if analysis["no_people"]:
            clean_bits.append("empty scene with no people, no driver, no bystanders")
        if analysis["subject"] == "vehicle" and (analysis["no_logo"] or analysis["no_text"]):
            clean_bits.append("completely unbranded smooth hood and grille with no emblem, no crest, no wings, no star, no rings, no badge, no hood ornament, no license plate, clean empty bumper")
        elif analysis["no_text"] and analysis["no_logo"]:
            clean_bits.append("clean surfaces with no visible text, emblems, badges, or logos")
        elif analysis["no_text"]:
            clean_bits.append("clean frame with no visible text")
        elif analysis["no_logo"]:
            clean_bits.append("clean unbranded surfaces with no logos, emblems, or badges")
        if analysis.get("is_indoor"):
            clean_bits.append("strictly enclosed indoor architecture with clean ceiling and wall reflections, no outdoor lakes or water")
        if clean_bits:
            pieces.append(", ".join(clean_bits).capitalize() + ".")
        assembled = " ".join(pieces)

    generator = "deterministic"
    if use_ollama and engine != "ffmpeg_motion":
        try:
            model = ollama_model or ollama_mod.detect().get("suggested_model")
            if model:
                brand_hint = ""
                try:
                    from .brand_text import extract_protected_terms
                    terms = extract_protected_terms(f"{raw} {assembled}")
                    if terms:
                        brand_hint = f" Preserve exact spelling of brand/proper names: {', '.join(terms)}. "
                except Exception:                             # noqa: BLE001
                    terms = []
                constraint_hint = ""
                if not analysis["has_humans"]:
                    constraint_hint += " Do NOT introduce any people, humans, drivers, or clothing — the brief has no human subject."
                if analysis["no_text"]:
                    constraint_hint += " Keep the frame free of text, captions, or subtitles."
                if analysis["no_logo"]:
                    constraint_hint += " Keep the frame free of logos or watermarks."
                if analysis["slow_camera"]:
                    constraint_hint += " Keep the camera movement slow and smooth."
                rewritten = ollama_mod.generate(
                    model,
                    f"{profile['guidance']}\nMaximum {profile['max_chars']} characters.{brand_hint}{constraint_hint}\n"
                    f"Output only the concise visual prompt in English (no quotes, no headers).\nSource brief:\n{raw}\nDraft:\n{assembled}",
                    system="You are an expert director of photography writing concise prompts for AI video generation.",
                    timeout=45.0,
                )
                if rewritten and rewritten.strip():
                    out_check = safety_mod.check_text(rewritten, stage="prompt")
                    if out_check.allowed:
                        candidate = rewritten.strip().strip('"').replace("\n", " ")
                        if terms:
                            try:
                                from .brand_text import enforce_exact_terms
                                candidate = enforce_exact_terms(candidate, terms)
                            except Exception:                 # noqa: BLE001
                                pass
                        assembled = candidate
                        generator = f"ollama:{model}"
        except Exception:
            generator = "deterministic"

    assembled = assembled[: profile["max_chars"]].strip()
    neg = ""
    if profile["supports_negative"]:
        base_neg = negative_prompt if negative_prompt is not None else DEFAULT_NEGATIVE
        if not analysis["has_humans"]:
            base_neg = re.sub(r",?\s*(?:distorted anatomy|extra limbs)", "", base_neg).strip(", ")
        extra_neg: list[str] = []
        if analysis["no_logo"]:
            extra_neg += ["logo", "emblem", "badge", "brand mark", "hood ornament", "watermark"]
        if analysis["no_text"]:
            extra_neg += ["text", "letters", "numbers", "caption", "subtitle", "distorted text"]
        if analysis["subject"] == "vehicle" and (analysis["no_logo"] or analysis["no_text"]):
            extra_neg += ["license plate", "number plate", "car badge", "deformed grille"]
        if analysis["no_people"]:
            extra_neg += ["person", "people", "human", "driver", "face", "hand"]
        if analysis.get("is_indoor"):
            extra_neg += ["lake", "river", "ocean", "outdoor trees", "rain", "sky"]
        if extra_neg:
            base_neg = f"{base_neg}, {', '.join(extra_neg)}".strip(", ")
        neg = base_neg.strip()

    out = OptimizedPrompt(
        prompt=assembled,
        negative_prompt=neg,
        supports_negative=bool(profile["supports_negative"]),
        engine=engine,
        generator=generator,
        fields=fields,
    ).as_dict()
    out["subject"] = analysis["subject"]
    out["has_humans"] = analysis["has_humans"]
    out["constraints"] = list(analysis["constraints"])
    out["negative_note"] = profile.get("negative_supported_note", "")
    return out
