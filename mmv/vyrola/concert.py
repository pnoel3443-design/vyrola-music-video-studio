"""Magic Concert — cinematic concert preparation mode.

Builds a full concert scenario (singer + symphony orchestra + audience + stage
design) on the same beat-locked scene skeleton as the music-video planner.
Artistic preparation is fully usable and reviewable **without any video
engine** — it is planning, not rendering.

The staging alternates, by design:
singer close-ups · wide stage shots · orchestra shots · instrument close-ups ·
audience shots · cinematic travelling moves.
"""
from __future__ import annotations

from .scenario import (
    ARC_BY_RANK, CONTINUITY_RULES, _arc_roles, _scene_prompt,
)
from .singers import SingerLibrary

# The six camera families a concert film alternates between.
SHOT_SINGER_CLOSE = [
    "close-up of the lead singer at the microphone",
    "extreme close-up of the singer's face, eyes lit by the stage",
    "medium close-up of the singer, hands open to the hall",
]
SHOT_STAGE_WIDE = [
    "wide establishing shot of the full stage",
    "symmetrical wide shot of the theatre stage and its proscenium",
    "high wide shot over the audience towards the illuminated stage",
]
SHOT_ORCHESTRA = [
    "wide shot of the symphony orchestra around the singer",
    "sweeping shot across the violin section",
    "medium shot of the cellists in a row, bows moving together",
]
SHOT_INSTRUMENT = [
    "close-up of violin strings under the bow",
    "close-up of fingers on the grand piano keys",
    "close-up of a cello scroll and tuning pegs in warm light",
]
SHOT_AUDIENCE = [
    "audience in the stalls, faces lit by the stage glow",
    "rows of the audience applauding in the warm half-light",
    "over-the-shoulder shot from the audience towards the stage",
]
SHOT_TRAVELLING = [
    "slow cinematic dolly along the orchestra towards the singer",
    "crane rise revealing the whole theatre in one move",
    "gliding tracking shot from the wings onto the stage",
]

FAMILIES = {
    "singer": SHOT_SINGER_CLOSE,
    "stage": SHOT_STAGE_WIDE,
    "orchestra": SHOT_ORCHESTRA,
    "instrument": SHOT_INSTRUMENT,
    "audience": SHOT_AUDIENCE,
    "travelling": SHOT_TRAVELLING,
}

CAMERAS = {
    "singer": ["slow push-in on the singer", "static intimate frame", "gentle handheld drift"],
    "stage": ["locked-off wide frame", "slow crane rise", "symmetrical slow zoom-out"],
    "orchestra": ["lateral tracking along the strings", "slow pan across the orchestra"],
    "instrument": ["macro push-in on the instrument", "shallow-focus static macro"],
    "audience": ["slow pull-back over the audience", "soft-focus audience pan"],
    "travelling": ["continuous dolly move", "crane travelling move", "steadicam glide"],
}

# Which camera family each narrative moment prefers (first match wins).
FAMILY_BY_ROLE = {
    "opening": ["stage", "travelling", "orchestra"],
    "setup": ["singer", "orchestra", "stage"],
    "development": ["singer", "instrument", "orchestra", "audience"],
    "highlight": ["singer", "stage", "travelling", "audience"],
    "contrast": ["instrument", "orchestra", "audience"],
    "climax": ["singer", "stage", "travelling"],
    "outro": ["stage", "audience", "travelling"],
}

DEFAULT_CHRISTMAS_CONCERT = {
    "venue": "a magnificent theatre",
    "decor": ("red velvet and emerald green curtains, golden arches, illuminated fir trees, "
              "candle-style chandeliers"),
    "lighting": "warm golden light with soft emerald accents",
    "costumes": ("elegant evening wear: the singer in a flowing gown, the musicians in classic "
                 "black concert dress"),
    "orchestra": {"symphony": True, "violins": 12, "cellos": 6, "pianists": 1, "choir": 8},
    "audience": True,
    "audience_note": "a full, elegantly dressed audience",
}


def _orchestra_line(orchestra: dict) -> str:
    parts = []
    if orchestra.get("symphony"):
        parts.append("a full symphony orchestra")
    if orchestra.get("violins"):
        parts.append(f"{orchestra['violins']} violinists")
    if orchestra.get("cellos"):
        parts.append(f"{orchestra['cellos']} cellists")
    if orchestra.get("pianists"):
        parts.append(f"{orchestra['pianists']} pianist(s) at the grand piano")
    if orchestra.get("choir"):
        parts.append(f"{orchestra['choir']} choir singers")
    return ", ".join(parts) if parts else "a small ensemble"


def build_concert_scenario(
    analysis: dict,
    *,
    singer: dict | None = None,
    concert: dict | None = None,
    title: str = "Christmas Concert",
    seed: int = 42,
    ollama_client=None,
    ollama_model: str | None = None,
    target_scene_seconds: float = 8.0,
) -> dict:
    """Build a cinematic concert scenario — planning only, no rendering involved."""
    import random

    setup = {**DEFAULT_CHRISTMAS_CONCERT, **(concert or {})}
    orchestra = {**DEFAULT_CHRISTMAS_CONCERT["orchestra"], **(setup.get("orchestra") or {})}
    rng = random.Random(seed or 42)

    sections = analysis.get("sections") or []
    if not sections:
        raise ValueError("The analysis contains no sections")

    identity_block = (SingerLibrary.identity_prompt_block(singer) if singer
                      else "SINGER IDENTITY: virtual singer, consistent face and styling in every shot.")
    singer_name = singer["name"] if singer else "the lead singer"
    orchestra_line = _orchestra_line(orchestra)
    decor_text = f"{setup['venue']} — {setup['decor']}; {setup['lighting']}; costumes: {setup['costumes']}"
    characters = f"{singer_name} (lead singer), {orchestra_line}"
    if setup.get("audience"):
        characters += f", {setup.get('audience_note', 'the audience')}"

    style_direction = (
        "Cinematic concert photography: photorealistic stage lighting, warm practical light, "
        "elegant compositions, filmic depth and colour, rhythmic camera movement in time with the music."
    )

    # Scene skeleton: subdivide sections into time slots like the music-video planner.
    slots = []
    for section in sections:
        length = section["end_second"] - section["start_second"]
        pieces = max(1, round(length / target_scene_seconds))
        for p in range(pieces):
            start = section["start_second"] + length * p / pieces
            end = section["start_second"] + length * (p + 1) / pieces
            slots.append({**section, "start_second": round(start, 3), "end_second": round(end, 3)})

    roles = _arc_roles(slots)
    scenes = []
    for i, (slot, role) in enumerate(zip(slots, roles)):
        preferences = FAMILY_BY_ROLE.get(role[0], ["singer", "stage"])
        # Alternate strictly through the families the moment allows, deterministically.
        family = preferences[i % len(preferences)]
        shots = FAMILIES[family]
        scene = {
            "index": i,
            "number": i + 1,
            "start_second": slot["start_second"],
            "end_second": slot["end_second"],
            "start_frame": round(slot["start_second"] * 24),
            "end_frame": round(slot["end_second"] * 24),
            "duration": round(slot["end_second"] - slot["start_second"], 3),
            "energy": round(slot["energy"], 3),
            "energy_label": slot["energy_label"],
            "valence": slot.get("valence", 0.5),
            "arousal": slot.get("arousal", 0.5),
            "mood_en": slot.get("mood_en", "neutral"),
            "mood_fr": slot.get("mood_fr", "neutre"),
            "emotion": {
                "en": slot.get("mood_en", "neutral"),
                "fr": slot.get("mood_fr", "neutre"),
                "valence": round(slot.get("valence", 0.5), 3),
                "arousal": round(slot.get("arousal", 0.5), 3),
            },
            "role_en": role[0],
            "role_fr": role[1],
            "camera_family": family,
            "characters": characters,
            "decor": decor_text,
            "shot_scale": rng.choice(shots),
            "camera": rng.choice(CAMERAS[family]),
            "action": (f"{singer_name} performs with the {orchestra_line} in concert; "
                       "every musician plays in time with the music"),
            "lyrics_excerpt": "",
            "state": "planned",
            "generation_state": "not_generated",
        }
        scene["prompt"] = _scene_prompt(scene, identity_block, style_direction, title)
        scenes.append(scene)

    for line in analysis.get("lyrics_timed", []):
        if line.get("t") is None:
            continue
        for scene in scenes:
            if scene["start_second"] <= line["t"] < scene["end_second"]:
                scene["lyrics_excerpt"] = (scene["lyrics_excerpt"] + " " + line.get("text", "")).strip()

    used_families = list(dict.fromkeys(scene["camera_family"] for scene in scenes))
    synopsis = (
        f"« {title} » — a {len(scenes)}-scene cinematic concert film in {setup['venue']}. "
        f"Starring {singer_name} with {orchestra_line}. "
        f"Art direction: {setup['decor']}; {setup['lighting']}. "
        f"The camera alternates between {', '.join(used_families)} shots, "
        f"cut to the {analysis.get('tempo_bpm', 0)} BPM score. {CONTINUITY_RULES}"
    )

    generator = "deterministic"
    if ollama_client is not None and ollama_model:
        try:
            enriched = ollama_client.generate(
                ollama_model,
                "Rewrite this concert treatment in two vivid cinematic sentences, no lists:\n" + synopsis,
                system="You are a concert film director writing a treatment.",
            )
            if enriched and enriched.strip():
                synopsis = enriched.strip()
                generator = f"ollama:{ollama_model}"
        except Exception:
            generator = "deterministic"  # offline fallback — never fake an LLM round-trip

    return {
        "mode": "concert",
        "title": title,
        "synopsis": synopsis,
        "continuity": CONTINUITY_RULES,
        "identity_block": identity_block,
        "concert_setup": {**setup, "orchestra": orchestra},
        "scenes": scenes,
        "scene_count": len(scenes),
        "camera_families_used": used_families,
        "generator": generator,
        "seed": seed or 42,
        "render_required": False,
        "note": "Artistic preparation only — no video engine is required to review this plan.",
    }
