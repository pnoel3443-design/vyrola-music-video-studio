"""Magic Prompt Optimizer (§10) — turns a simple user brief into an engine-ready prompt.

Covers framing, camera movement, lighting, atmosphere, motion, decor, characters,
style, continuity, and negative prompts (only when the target engine supports them).
Uses local Ollama automatically when available; falls back cleanly to deterministic
structuring offline. All outputs are vetted by Magic Safety before returning.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import ollama as ollama_mod
from . import safety as safety_mod

DEFAULT_NEGATIVE = (
    "blurry, distorted anatomy, extra limbs, flickering text, watermark, logo, "
    "low resolution, overexposed highlights, jittery camera"
)

ENGINE_PROFILES = {
    "fastmetal": {
        "supports_negative": True,
        "max_chars": 800,
        "guidance": "Single clear cinematic paragraph for Wan/FastMetal MLX T2V. Emphasize subject motion, lighting and camera move. Avoid markdown.",
        "negative_supported_note": "Passed when --negative-prompt is accepted by the selected FastMetal script.",
    },
    "fastwan": {
        "supports_negative": True,
        "max_chars": 900,
        "guidance": "Single vivid paragraph for Wan2.1/2.2 FastWan-QAD. Describe continuous temporal motion, physical lighting, lens and framing. Avoid markdown.",
    },
    "phosphene": {
        "supports_negative": True,
        "max_chars": 1000,
        "guidance": "Natural cinematic prose for LTX/Phosphene on Apple Silicon. Describe scene, camera movement, lighting and ambient sound cues.",
    },
    "wangp": {
        "supports_negative": True,
        "max_chars": 900,
        "guidance": "Concise visual prompt for WanGP image-to-video / text-to-video. Focus on action, camera trajectory and texture.",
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

    fields = {
        "framing": (framing or "medium shot").strip(),
        "camera": (camera or "slow dolly-in").strip(),
        "lighting": lit,
        "mood": (mood or "cinematic").strip(),
        "motion": (motion or "smooth natural movement").strip(),
        "decor": (decor or "matching authentic setting").strip(),
        "characters": (characters or "subject as described, fictional adult if human").strip(),
        "style": style_desc,
        "continuity": (continuity or "consistent wardrobe, lighting and lens across adjacent shots").strip(),
    }

    if engine == "ffmpeg_motion":
        assembled = f"{raw}. Camera move: {fields['camera']} ({fields['motion']})."
    else:
        pieces = [
            f"{fields['framing'].capitalize()}, {fields['camera']}.",
            raw.rstrip(".") + ".",
            f"Motion: {fields['motion']}.",
            f"Setting: {fields['decor']}.",
        ]
        if characters and characters.strip():
            pieces.append(f"Characters: {fields['characters']}.")
        pieces.extend([
            f"Lighting: {fields['lighting']}.",
            f"Atmosphere: {fields['mood']}.",
            f"Visual style: {fields['style']}.",
        ])
        if continuity and continuity.strip():
            pieces.append(f"Continuity: {fields['continuity']}.")
        assembled = " ".join(pieces)

    generator = "deterministic"
    if use_ollama and engine != "ffmpeg_motion":
        try:
            model = ollama_model or ollama_mod.detect().get("suggested_model")
            if model:
                brand_hint = ""
                try:
                    from .brand_text import extract_protected_terms
                    terms = extract_protected_terms(f"{subject} {action} {assembled}")
                    if terms:
                        brand_hint = f" Preserve exact spelling of brand/proper names: {', '.join(terms)}. "
                except Exception:                             # noqa: BLE001
                    terms = []
                rewritten = ollama_mod.generate(
                    model,
                    f"{profile['guidance']}\nMaximum {profile['max_chars']} characters.{brand_hint}"
                    f"Output only the prompt text in English.\nSource brief:\n{assembled}",
                    system="You are an expert director of photography writing prompts for AI video generation.",
                    timeout=45.0,
                )
                if rewritten and rewritten.strip():
                    out_check = safety_mod.check_text(rewritten, stage="prompt")
                    if out_check.allowed:
                        candidate = rewritten.strip().replace("\n", " ")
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
        neg = (negative_prompt if negative_prompt is not None else DEFAULT_NEGATIVE).strip()

    return OptimizedPrompt(
        prompt=assembled,
        negative_prompt=neg,
        supports_negative=bool(profile["supports_negative"]),
        engine=engine,
        generator=generator,
        fields=fields,
    ).as_dict()
