"""Automatic cinematic scenario generation.

Deterministic core: turns the emotion/beat analysis (``mmv.vyrola.emotion``) into
a structured, beat-aligned scene plan — narrative arc roles, shot scales, camera
moves, per-scene prompts with a constant identity anchor, and continuity rules.

Optional local enrichment: when an Ollama server is reachable, a configured model
may rewrite the synopsis in natural language. The scenario itself never depends
on the LLM — the deterministic plan is always produced, so the pipeline works on
a fully offline machine.
"""
from __future__ import annotations

import copy
import random
import re

from .singers import SingerLibrary

_LRC_LINE = re.compile(r"^\s*\[(\d{1,2}):(\d{2})(?:[.:](\d{1,3}))?\]\s*(.*)$")


def parse_timed_lyrics(text: str) -> list[dict]:
    """Parse simple timed lyrics (LRC-style ``[mm:ss.xx] words``) or plain lines.

    Plain lines are returned with ``t = None`` (no timing claim is invented).
    """
    lines = []
    for raw in (text or "").splitlines():
        if not raw.strip():
            continue
        match = _LRC_LINE.match(raw)
        if match:
            minutes, seconds, fraction, body = match.groups()
            frac = float(f"0.{fraction}") if fraction else 0.0
            lines.append({"t": round(int(minutes) * 60 + int(seconds) + frac, 3), "text": body.strip()})
        else:
            lines.append({"t": None, "text": raw.strip()})
    return lines

SHOT_SCALES_BY_ENERGY = [
    (0.0, ["extreme wide shot", "wide shot", "aerial establishing shot"]),
    (0.35, ["medium wide shot", "medium shot", "over-the-shoulder shot"]),
    (0.65, ["medium close-up", "close-up", "low-angle medium shot"]),
    (0.85, ["close-up", "extreme close-up", "hero close-up"]),
]
CAMERA_BY_ENERGY = [
    (0.0, ["slow aerial drift", "locked-off wide frame", "gentle slider push-in"]),
    (0.35, ["steady handheld glide", "slow dolly-in", "orbiting medium move"]),
    (0.65, ["crane rise with the beat", "tracking shot on the singer", "push-in on the chorus"]),
    (0.85, ["energetic whip-pan accents", "fast dolly-in on the peak", "swirling orbit on the climax"]),
]
ARC_BY_RANK = {  # section energy rank (0 lowest .. n-1 highest) mapped through role sequence
    "opening": ("opening", "ouverture"),
    "setup": ("development", "développement"),
    "development": ("development", "développement"),
    "chorus": ("highlight", "temps fort"),
    "bridge": ("contrast", "contraste"),
    "climax": ("climax", "climax"),
    "outro": ("outro", "final"),
}
ENERGY_ACTIONS = {
    "low": ["the singer performs in a calm, intimate staging, minimal movement",
            "slow atmospheric performance, the singer holds the frame quietly"],
    "mid": ["the singer performs with measured, rhythmic movement on the beat",
            "the performance grows, gestures answering the melody"],
    "high": ["full performance energy, the singer moves with the beat, hair and fabric in motion",
             "the staging opens up, dynamic performance filling the frame"],
    "peak": ["peak performance moment, the singer delivers the emotional high of the song",
             "the visual climax: powerful stance, wind, light flares, motion on every beat"],
}
CONTINUITY_RULES = (
    "Identity, wardrobe, hairstyle and location continuity must hold across all scenes; "
    "the cut must read as one continuous shoot with the same lens language and grade."
)


def _pick(pairs, energy):
    """Return options for the highest threshold <= energy (so 0.85+ is reachable)."""
    chosen = pairs[0][1]
    for threshold, options in pairs:
        if energy >= threshold:
            chosen = options
    return chosen


def _arc_roles(sections: list[dict]) -> list[tuple[str, str]]:
    """Assign narrative roles to sections from their energy rank and position.

    A song that ends on its loudest moment closes on the climax; a calmer ending
    gets the outro role.
    """
    n = len(sections)
    if n == 0:
        return []
    order = sorted(range(n), key=lambda i: sections[i]["energy"])
    rank = {idx: r for r, idx in enumerate(order)}
    roles = []
    for i, section in enumerate(sections):
        r = rank[i]
        if n == 1:
            key = "climax"
        elif i == 0 and r < n - 1:
            key = "opening"
        elif i == n - 1:
            key = "climax" if r == n - 1 else "outro"
        elif r == n - 1:
            key = "climax"
        elif r >= n - 2 and i <= n // 2:
            key = "chorus"
        elif i == n // 2 and n >= 4:
            key = "bridge"
        elif i <= n // 3:
            key = "setup"
        else:
            key = "development"
        roles.append(ARC_BY_RANK[key])
    return roles


def _scene_prompt(scene: dict, identity_block: str, style_direction: str, title: str) -> str:
    return (
        f"MUSIC VIDEO SCENE for \"{title}\".\n"
        f"{style_direction.strip()}\n\n"
        f"{identity_block}\n\n"
        f"SCENE {scene['index'] + 1} — {scene['role_en'].upper()} ({scene['start_second']}s to {scene['end_second']}s, "
        f"section energy {scene['energy_label']}, mood: {scene['mood_en']}).\n"
        f"Characters: {scene.get('characters', 'virtual singer')}. Decor: {scene.get('decor', 'the set')}.\n"
        f"Shot: {scene['shot_scale']}. Camera: {scene['camera']}. Action: {scene['action']}.\n"
        f"Emotional target: {scene['mood_en']} (valence {scene['valence']}, arousal {scene['arousal']}).\n"
        f"{CONTINUITY_RULES}\n"
        f"All human characters are fictional adults, fully clothed. No nudity, sexual imagery, "
        f"blood, gore or real-person likenesses."
    )


def build_scenario(
    analysis: dict,
    *,
    singer: dict | None = None,
    style_direction: str = "Cinematic music-video photography, expressive lighting, rich color, rhythmic movement.",
    title: str = "Untitled song",
    seed: int = 0,
    ollama_client=None,
    ollama_model: str | None = None,
    target_scene_seconds: float = 8.0,
    decor: str = "",
) -> dict:
    """Build a full cinematic scenario from an analysis dict.

    ``ollama_client`` (optional) must expose ``generate(model, prompt, system=...)``
    returning text; when absent or failing, the deterministic synopsis is kept.
    """
    rng = random.Random(seed or 42)
    sections = analysis.get("sections") or []
    if not sections:
        raise ValueError("The analysis contains no sections")

    identity_block = (SingerLibrary.identity_prompt_block(singer) if singer
                      else "SINGER IDENTITY: virtual singer, consistent face and styling in every shot.")
    characters = singer["name"] if singer else "virtual singer"
    decor_text = decor.strip() or "cinematic music-video set matching the artistic direction"

    # Subdivide long sections so scenes stay around target_scene_seconds, aligned on section edges.
    scenes_raw = []
    for section in sections:
        length = section["end_second"] - section["start_second"]
        pieces = max(1, round(length / target_scene_seconds))
        for p in range(pieces):
            start = section["start_second"] + length * p / pieces
            end = section["start_second"] + length * (p + 1) / pieces
            scenes_raw.append({**section, "start_second": round(start, 3), "end_second": round(end, 3)})

    roles = _arc_roles(scenes_raw)
    scenes = []
    for i, (section, role) in enumerate(zip(scenes_raw, roles)):
        energy = section["energy"]
        scales = _pick(SHOT_SCALES_BY_ENERGY, energy)
        cameras = _pick(CAMERA_BY_ENERGY, energy)
        actions = ENERGY_ACTIONS[section["energy_label"]]
        scene = {
            "index": i,
            "number": i + 1,
            "start_second": section["start_second"],
            "end_second": section["end_second"],
            "start_frame": round(section["start_second"] * 24),
            "end_frame": round(section["end_second"] * 24),
            "duration": round(section["end_second"] - section["start_second"], 3),
            "energy": round(energy, 3),
            "energy_label": section["energy_label"],
            "valence": section.get("valence", 0.5),
            "arousal": section.get("arousal", 0.5),
            "mood_en": section.get("mood_en", "neutral"),
            "mood_fr": section.get("mood_fr", "neutre"),
            "emotion": {
                "en": section.get("mood_en", "neutral"),
                "fr": section.get("mood_fr", "neutre"),
                "valence": round(section.get("valence", 0.5), 3),
                "arousal": round(section.get("arousal", 0.5), 3),
            },
            "role_en": role[0],
            "role_fr": role[1],
            "characters": characters,
            "decor": decor_text,
            "shot_scale": rng.choice(scales),
            "camera": rng.choice(cameras),
            "action": rng.choice(actions),
            "lyrics_excerpt": "",
            "state": "planned",
            "generation_state": "not_generated",
        }
        scene["prompt"] = _scene_prompt(scene, identity_block, style_direction, title)
        scenes.append(scene)

    # Attach lyric excerpts to scenes by time when the analysis carries timed lyrics.
    for line in analysis.get("lyrics_timed", []):
        if line.get("t") is None:
            continue
        for scene in scenes:
            if scene["start_second"] <= line["t"] < scene["end_second"]:
                scene["lyrics_excerpt"] = (scene["lyrics_excerpt"] + " " + line.get("text", "")).strip()

    synopsis = (
        f"« {title} » — a {len(scenes)}-scene music video built on a {analysis.get('tempo_bpm', 0)} BPM score. "
        f"Global mood: {analysis.get('emotion', {}).get('mood_en', 'neutral')} "
        f"(valence {analysis.get('emotion', {}).get('valence', 0.5)}, "
        f"arousal {analysis.get('emotion', {}).get('arousal', 0.5)}). "
        f"Arc: {' → '.join(role[0] for role in roles)}. "
        f"{CONTINUITY_RULES}"
    )

    generator = "deterministic"
    if ollama_client is not None and ollama_model:
        try:
            enriched = ollama_client.generate(
                ollama_model,
                "Rewrite this music-video scenario synopsis in two vivid cinematic sentences, "
                "no lists, no markdown:\n" + synopsis,
                system="You are a film director writing a music video treatment.",
            )
            if enriched and enriched.strip():
                synopsis = enriched.strip()
                generator = f"ollama:{ollama_model}"
        except Exception:
            generator = "deterministic"  # offline fallback — never fake an LLM round-trip

    return {
        "title": title,
        "synopsis": synopsis,
        "synopsis_language": "en",
        "continuity": CONTINUITY_RULES,
        "identity_block": identity_block,
        "style_direction": style_direction,
        "music_required": True,
        "project_type": "music",
        "scenes": scenes,
        "scene_count": len(scenes),
        "generator": generator,
        "seed": seed or 42,
    }


def _non_music_prompt(scene: dict, style_direction: str, title: str, project_type: str,
                      *, description: str = "", analysis: dict | None = None) -> str:
    """Build a concise, subject-aware visual prompt (no invented humans, no verbose headers)."""
    from .prompt_optimizer import _clean_visual_core, _resolve_camera, detect_subject_and_constraints

    raw_desc = (description or scene.get("description") or "").strip()
    chars = str(scene.get("characters") or "").strip()
    info = analysis or detect_subject_and_constraints(
        f"{raw_desc} {title} {scene.get('action', '')}", characters=chars,
    )
    has_humans = bool(info.get("has_humans"))
    subject = str(info.get("subject") or "general")
    cam = _resolve_camera(str(scene.get("camera") or "slow dolly-in"), info)
    shot = str(scene.get("shot_scale") or "medium shot").strip()
    core = _clean_visual_core(raw_desc) if raw_desc else _clean_visual_core(str(scene.get("action") or title))
    decor = str(scene.get("decor") or "").strip()
    # Avoid duplicating raw brief inside style/decor
    clean_style = re.sub(r";\s*brief:.*$", "", style_direction or "", flags=re.I | re.S).strip()

    idx = int(scene.get("index", 0))
    pieces: list[str] = [f"{shot.capitalize()}, {cam}."]
    if idx == 0:
        pieces.append(core.rstrip(".") + ".")
    else:
        # Second+ shot maintains visual continuity with a fresh framing angle rather than repeating boilerplate.
        if subject == "vehicle":
            pieces.append(f"Same {core.rstrip('.')}, highlighting sculpted contours, wheels, and smooth reflections.")
        elif subject == "product":
            pieces.append(f"Same {core.rstrip('.')}, detailed angle emphasizing material texture and crisp highlights.")
        elif subject == "food":
            pieces.append(f"Same {core.rstrip('.')}, appetizing detail highlighting fresh texture and warmth.")
        elif subject in ("architecture", "landscape"):
            pieces.append(f"Same {core.rstrip('.')}, shifting perspective to reveal depth and atmosphere.")
        elif subject == "animal":
            pieces.append(f"Same {core.rstrip('.')}, intimate angle capturing natural movement and coat detail.")
        else:
            pieces.append(f"Same {core.rstrip('.')}, new camera angle continuing the moment seamlessly.")

    if decor and decor.lower() not in (raw_desc or "").lower() and decor.lower() not in core.lower():
        pieces.append(f"Setting: {_clean_visual_core(decor).rstrip('.')}.")
    if has_humans and chars and chars.lower() not in ("subject matching the brief", "sujet du brief"):
        pieces.append(f"Subject: {chars.rstrip('.')}.")
    if clean_style:
        pieces.append(clean_style.rstrip(".") + ".")

    if has_humans:
        pieces.append("Consistent appearance, lighting and lens across cuts.")
    else:
        pieces.append("Consistent subject finish, reflections, lighting and lens across cuts.")

    clean_bits: list[str] = []
    if info.get("no_people"):
        clean_bits.append("empty scene with no people")
    if info.get("no_text") and info.get("no_logo"):
        clean_bits.append("clean frame with no text or logos")
    elif info.get("no_text"):
        clean_bits.append("clean frame with no text")
    elif info.get("no_logo"):
        clean_bits.append("clean unbranded surfaces with no logos")
    if clean_bits:
        pieces.append(", ".join(clean_bits).capitalize() + ".")

    return " ".join(pieces)[:600].strip()


def regenerate_scene(scenario: dict, index: int, *, seed: int | None = None,
                     singer: dict | None = None, style_direction: str | None = None) -> dict:
    """Regenerate one scene's staging and prompt in place (individual scene re-roll)."""
    if not 0 <= index < len(scenario.get("scenes", [])):
        raise ValueError("Unknown scene index")
    if scenario["scenes"][index].get("locked"):
        raise ValueError("This scene is locked — unlock it first")
    scene = scenario["scenes"][index]
    rng = random.Random((seed if seed is not None else scenario.get("seed", 42)) + index * 7 + 1)
    scales = _pick(SHOT_SCALES_BY_ENERGY, scene["energy"])
    cameras = _pick(CAMERA_BY_ENERGY, scene["energy"])
    scene["shot_scale"] = rng.choice(scales)
    scene["camera"] = rng.choice(cameras)
    resolved_style = style_direction or scenario.get("style_direction") or "Cinematic photography."
    if scenario.get("music_required", True):
        actions = ENERGY_ACTIONS[scene["energy_label"]]
        scene["action"] = rng.choice(actions)
        identity_block = (SingerLibrary.identity_prompt_block(singer) if singer else scenario.get("identity_block", ""))
        scene["prompt"] = _scene_prompt(scene, identity_block, resolved_style, scenario.get("title", "Untitled song"))
    else:
        ptype = scenario.get("project_type", "short_film")
        scene["prompt"] = _non_music_prompt(
            scene, resolved_style, scenario.get("title", "Untitled video"), ptype,
            description=str(scenario.get("description") or ""),
            analysis=scenario.get("subject_analysis"),
        )
    scene["regenerated"] = True
    scene["state"] = "regenerated"
    return scenario


def edit_scene(scenario: dict, index: int, *, prompt: str | None = None,
               action: str | None = None, camera: str | None = None,
               shot_scale: str | None = None, decor: str | None = None,
               characters: str | None = None, narration: str | None = None,
               singer: dict | None = None, style_direction: str | None = None,
               image_id: str | None = None, motion: str | None = None,
               duration: float | None = None) -> dict:
    """Manual scene editing: override staging fields and/or the prompt text.

    A free-text prompt edit is kept verbatim (the creator's words win). Editing
    only image_id, motion or narration preserves the existing prompt untouched;
    editing staging fields rebuilds the prompt using the stored style_direction.
    """
    if not 0 <= index < len(scenario.get("scenes", [])):
        raise ValueError("Unknown scene index")
    if scenario["scenes"][index].get("locked"):
        raise ValueError("This scene is locked — unlock it first")
    scene = scenario["scenes"][index]
    if prompt is not None:
        text = prompt.strip()
        if not text:
            raise ValueError("Scene prompt cannot be empty")
        scene["prompt"] = text
        scene["prompt_edited"] = True
    staging_changed = False
    for key, value in (("action", action), ("camera", camera), ("shot_scale", shot_scale),
                       ("decor", decor), ("characters", characters)):
        if value is not None and str(value).strip():
            scene[key] = str(value).strip()
            staging_changed = True
    if narration is not None:
        scene["narration"] = str(narration).strip()
    if image_id is not None:
        scene["image_id"] = str(image_id).strip()
        scene["image_source"] = "personal" if str(image_id).strip() else ""
    if motion is not None:
        scene["motion"] = str(motion).strip()
    if duration is not None:
        dur = float(duration)
        if not 0.5 <= dur <= 30.0:
            raise ValueError("Scene duration must be between 0.5 and 30 seconds")
        scene["duration"] = round(dur, 3)
        cursor = 0.0
        for item in scenario.get("scenes", []):
            span = float(item.get("duration") or max(0.5, (item.get("end_second", 0) - item.get("start_second", 0)) or 4.0))
            _set_span(item, cursor, cursor + span)
            cursor += span
        if "duration_seconds" in scenario:
            scenario["duration_seconds"] = round(cursor, 3)
    if prompt is None and (staging_changed or singer is not None or style_direction is not None):
        resolved_style = style_direction or scenario.get("style_direction") or "Cinematic photography."
        if scenario.get("music_required", True):
            identity_block = (SingerLibrary.identity_prompt_block(singer) if singer
                              else scenario.get("identity_block", ""))
            scene["prompt"] = _scene_prompt(scene, identity_block, resolved_style,
                                            scenario.get("title", "Untitled song"))
        else:
            scene["prompt"] = _non_music_prompt(
                scene, resolved_style,
                scenario.get("title", "Untitled video"),
                scenario.get("project_type", "short_film"),
                description=str(scenario.get("description") or ""),
                analysis=scenario.get("subject_analysis"),
            )
    scene["state"] = "edited"
    return scenario


def swap_scene_staging(scenario: dict, index: int, offset: int) -> dict:
    """Move a scene's staging (including image, motion & narration) to another time slot."""
    scenes = scenario.get("scenes", [])
    target = index + offset
    if not (0 <= index < len(scenes) and 0 <= target < len(scenes)):
        raise ValueError("Cannot move the scene there")
    if scenes[index].get("locked") or scenes[target].get("locked"):
        raise ValueError("A locked scene cannot move — unlock it first")
    staging_keys = ("shot_scale", "camera", "action", "decor", "characters", "prompt",
                    "prompt_edited", "lyrics_excerpt", "image_id", "image_source",
                    "motion", "generation_state", "narration", "dialogue")
    for key in staging_keys:
        left = scenes[index].pop(key, None)
        right = scenes[target].pop(key, None)
        if left is not None:
            scenes[target][key] = left
        if right is not None:
            scenes[index][key] = right
    for scene in (scenes[index], scenes[target]):
        scene["state"] = "edited"
    return scenario


# ---------------------------------------------------------------------------
# Storyboard scene operations (Phase 3 — Magic Storyboard)
# ---------------------------------------------------------------------------
def _reindex(scenario: dict) -> None:
    import uuid
    scenes = scenario.get("scenes", [])
    seen_ids: set[str] = set()
    for i, scene in enumerate(scenes):
        scene["index"] = i
        scene["number"] = i + 1
        sid = str(scene.get("scene_id") or "").strip()
        if not sid or sid in seen_ids:
            sid = f"sc-{uuid.uuid4().hex[:10]}"
            scene["scene_id"] = sid
        seen_ids.add(sid)
    scenario["scene_count"] = len(scenes)


def _set_span(scene: dict, start: float, end: float) -> None:
    scene["start_second"] = round(start, 3)
    scene["end_second"] = round(end, 3)
    scene["start_frame"] = round(start * 24)
    scene["end_frame"] = round(end * 24)
    scene["duration"] = round(end - start, 3)


def lock_scene(scenario: dict, index: int, locked: bool = True) -> dict:
    """Lock/unlock a scene: locked scenes resist edits, moves and regenerations."""
    scenes = scenario.get("scenes", [])
    if not 0 <= index < len(scenes):
        raise ValueError("Unknown scene index")
    scenes[index]["locked"] = bool(locked)
    return scenario


def duplicate_scene(scenario: dict, index: int) -> dict:
    """Duplicate a scene into the second half of its time slot (beat-lock kept).

    The slot is split at its midpoint: outer cut points stay on the musical
    grid, the new internal cut is the slot midpoint (documented honestly)."""
    scenes = scenario.get("scenes", [])
    if not 0 <= index < len(scenes):
        raise ValueError("Unknown scene index")
    if scenes[index].get("locked"):
        raise ValueError("This scene is locked — unlock it first")
    scene = scenes[index]
    if scene["end_second"] - scene["start_second"] < 2.0:
        raise ValueError("This scene is too short to duplicate")
    mid = (scene["start_second"] + scene["end_second"]) / 2
    original_end = scene["end_second"]
    _set_span(scene, scene["start_second"], mid)
    clone = copy.deepcopy(scene)
    _set_span(clone, mid, original_end)
    clone["state"] = "duplicated"
    clone["generation_state"] = "not_generated"
    scenes.insert(index + 1, clone)
    _reindex(scenario)
    return scenario


def add_scene(scenario: dict, index: int, *, seed: int | None = None,
              singer: dict | None = None, style_direction: str | None = None) -> dict:
    """Add a new scene by splitting the selected slot; fresh staging is rolled."""
    scenes = scenario.get("scenes", [])
    if not 0 <= index < len(scenes):
        raise ValueError("Unknown scene index")
    if scenes[index].get("locked"):
        raise ValueError("This scene is locked — unlock it first")
    scene = scenes[index]
    if scene["end_second"] - scene["start_second"] < 2.0:
        raise ValueError("This scene is too short to split")
    mid = (scene["start_second"] + scene["end_second"]) / 2
    end = scene["end_second"]
    _set_span(scene, scene["start_second"], mid)
    clone = copy.deepcopy(scene)
    _set_span(clone, mid, end)
    clone["state"] = "added"
    clone["generation_state"] = "not_generated"
    clone.pop("prompt_edited", None)
    scenes.insert(index + 1, clone)
    _reindex(scenario)
    regenerate_scene(scenario, index + 1, seed=seed, singer=singer, style_direction=style_direction)
    scenes[index + 1]["state"] = "added"
    return scenario


def delete_scene(scenario: dict, index: int) -> dict:
    """Delete a scene and merge its span back into the neighbour (coverage kept)."""
    scenes = scenario.get("scenes", [])
    if not 0 <= index < len(scenes):
        raise ValueError("Unknown scene index")
    if scenes[index].get("locked"):
        raise ValueError("This scene is locked — unlock it first")
    if len(scenes) < 2:
        raise ValueError("A scenario keeps at least one scene")
    scene = scenes.pop(index)
    neighbor_index = index - 1 if index > 0 else 0
    neighbor = scenes[neighbor_index]
    if index > 0:
        _set_span(neighbor, neighbor["start_second"], scene["end_second"])
    else:
        _set_span(neighbor, scene["start_second"], neighbor["end_second"])
    neighbor["state"] = "edited"
    _reindex(scenario)
    return scenario


# ---------------------------------------------------------------------------
# Non-musical scenario builder (replaces music-video fallback for simple/general videos)
# ---------------------------------------------------------------------------
_SIMPLE_BEATS = {
    "cuisine": [
        ("hook", "accroche", "Appetizing hero reveal of the finished dish in warm natural light", "close-up", "slow slider push-in"),
        ("ingredients", "ingrédients", "Overhead view of fresh ingredients neatly arranged on the counter", "medium wide shot", "gentle top-down drift"),
        ("preparation", "préparation", "Hands preparing and mixing the key ingredients step by step", "medium close-up", "steady handheld glide"),
        ("cooking", "cuisson", "Cooking action with rising steam and golden textures", "close-up", "slow dolly-in"),
        ("plating", "dressage", "Plating and garnishing the dish cleanly for serving", "medium close-up", "gentle pan right"),
        ("outro", "final", "Final tasting presentation with crisp table framing and title space", "medium shot", "locked-off frame"),
    ],
    "pub": [
        ("hook", "accroche", "Bold opening frame establishing the visual hook and mood", "close-up", "fast dolly-in"),
        ("problem", "situation", "Everyday moment highlighting the need or desire", "medium shot", "steady handheld glide"),
        ("reveal", "révélation", "Hero reveal of the product or offer with crisp rim lighting", "medium close-up", "slow orbiting move"),
        ("benefit", "bénéfice", "Dynamic lifestyle showcase of the product in action", "wide shot", "tracking shot"),
        ("outro", "appel à l'action", "Clean packshot on a dark high-contrast backdrop with room for tagline", "medium close-up", "gentle zoom out"),
    ],
    "doc": [
        ("opening", "ouverture", "Sweeping establishing shot immersing the viewer in the location", "extreme wide shot", "slow aerial drift"),
        ("context", "contexte", "Observational scene introducing the subject and environment", "wide shot", "gentle slider push-in"),
        ("detail", "détail", "Intimate telephoto detail capturing texture and atmosphere", "close-up", "locked-off frame"),
        ("development", "développement", "Quiet progression showing movement and interaction in context", "medium wide shot", "slow pan right"),
        ("insight", "révélation", "Striking golden-hour moment underlining the central theme", "medium close-up", "slow dolly-in"),
        ("outro", "conclusion", "Reflective closing panorama lingering on the landscape", "extreme wide shot", "slow zoom out"),
    ],
    "humour": [
        ("setup", "mise en place", "Ordinary, deadpan everyday situation set up clearly", "medium wide shot", "locked-off frame"),
        ("build", "montée", "A subtle detail hints something is about to go wrong", "medium shot", "slow dolly-in"),
        ("twist", "rebondissement", "Comedic surprise with exaggerated reaction timing", "close-up", "energetic whip-pan"),
        ("punchline", "chute", "Visual punchline held on a deadpan beat for comedic effect", "medium close-up", "locked-off frame"),
    ],
    "travel": [
        ("opening", "départ", "Scenic sunrise establishing shot of the destination", "extreme wide shot", "slow aerial drift"),
        ("explore", "exploration", "Walking perspective through local streets, trails or markets", "wide shot", "steady handheld glide"),
        ("detail", "saveurs", "Close-up of local architecture, craft or cuisine", "close-up", "gentle pan right"),
        ("highlight", "temps fort", "Golden-hour panorama of the iconic landmark", "wide shot", "crane rise"),
        ("outro", "final", "Twilight closing vista inviting the viewer to explore", "medium wide shot", "slow zoom out"),
    ],
    "default": [
        ("opening", "ouverture", "Establishing frame introducing the subject, tone and setting", "wide shot", "slow slider push-in"),
        ("setup", "contexte", "Key visual element of the story presented clearly", "medium shot", "steady handheld glide"),
        ("development", "développement", "Main action unfolds with focused framing and clear motion", "medium close-up", "slow dolly-in"),
        ("climax", "point fort", "Most striking visual moment carrying the core message", "close-up", "slow orbiting move"),
        ("outro", "final", "Clean closing frame leaving room for title and credits", "medium wide shot", "gentle zoom out"),
    ],
}

_SIMPLE_TYPE_ALIASES = {
    "ad": "pub",
    "advertisement": "pub",
    "humoristic": "humour",
    "comedy": "humour",
    "documentary": "doc",
    "short_film": "default",
    "cinema": "default",
    "voyage": "travel",
    "cooking": "cuisine",
}

_SIMPLE_CAM_FR = {
    "slow slider push-in": "travelling avant lent",
    "gentle top-down drift": "léger mouvement zénithal",
    "steady handheld glide": "mouvement fluide",
    "slow dolly-in": "zoom avant doux",
    "gentle pan right": "panoramique vers la droite",
    "locked-off frame": "plan fixe",
    "fast dolly-in": "zoom avant dynamique",
    "slow orbiting move": "mouvement orbital lent",
    "tracking shot": "travelling latéral",
    "gentle zoom out": "zoom arrière lent",
    "slow aerial drift": "dérive aérienne lente",
    "slow pan right": "panoramique lent à droite",
    "slow zoom out": "zoom arrière lent",
    "energetic whip-pan": "panoramique vif",
    "crane rise": "mouvement ascendant",
}


def build_simple_scenario(
    *,
    title: str = "Magic Create",
    description: str = "",
    project_type: str = "short_film",
    style_direction: str = "cinematic photography, rich contrast, clean lighting",
    duration_seconds: float = 30.0,
    scene_seconds: float = 6.0,
    decor: str = "",
    characters: str = "",
    language: str = "fr",
    seed: int = 42,
    ollama_client=None,
    ollama_model: str | None = None,
) -> dict:
    """Build a non-musical video scenario with NO music-video or singer phrasing."""
    import uuid
    from .prompt_optimizer import _resolve_camera, detect_subject_and_constraints

    if not 3 <= duration_seconds <= 3600:
        raise ValueError("Duration must be between 3 and 3600 seconds")
    norm = _SIMPLE_TYPE_ALIASES.get((project_type or "").lower(), (project_type or "default").lower())
    template = _SIMPLE_BEATS.get(norm, _SIMPLE_BEATS["default"])
    count = max(1, round(float(duration_seconds) / max(1.5, float(scene_seconds or 2.5))))
    rng = random.Random(seed or 42)
    desc = (description or "").strip()
    analysis = detect_subject_and_constraints(f"{desc} {title}", characters=characters)
    decor_text = (decor or "").strip() or desc or f"{project_type} location"
    if (characters or "").strip():
        char_text = characters.strip()
    elif analysis["has_humans"]:
        char_text = "presenters / hands on subject" if norm == "cuisine" else "subject matching the brief"
    else:
        char_text = (
            "vehicle (no people)" if analysis["subject"] == "vehicle"
            else "product (no people)" if analysis["subject"] == "product"
            else "dish / food (no people)" if analysis["subject"] == "food"
            else "animal / wildlife" if analysis["subject"] == "animal"
            else "architecture / interior" if analysis["subject"] == "architecture"
            else "landscape / nature" if analysis["subject"] == "landscape"
            else "subject matching the brief (no people)"
        )
    resolved_style = f"{style_direction.strip()}" + (f"; brief: {desc}" if desc and desc not in style_direction else "")

    # Try optional Ollama scene breakdown (strict JSON or numbered lines); never fabricate on failure.
    ollama_actions: list[str] = []
    generator = "deterministic"
    if ollama_client is not None and ollama_model and desc:
        try:
            lang_name = "French" if language == "fr" else "English"
            raw = ollama_client.generate(
                ollama_model,
                f"Write exactly {count} concise visual scene descriptions (1 sentence each, numbered 1..{count}) "
                f"in {lang_name} for a {project_type} video ({int(duration_seconds)}s total) about: {desc}. "
                f"Do NOT mention a singer, stage or music video unless requested. Plain text only.",
                system="You are a concise film director writing a visual shot list.",
            )
            lines = [re.sub(r"^\s*\d+[).:\-]\s*", "", ln).strip() for ln in (raw or "").splitlines() if ln.strip()]
            if len(lines) >= count:
                ollama_actions = lines[:count]
                generator = f"ollama:{ollama_model}"
        except Exception:
            generator = "deterministic"

    # Distribute beats evenly across requested scene count.
    scenes = []
    for i in range(count):
        beat_idx = min(len(template) - 1, int(i * len(template) / count))
        role_en, role_fr, base_action, shot_scale, raw_camera = template[beat_idx]
        camera = _resolve_camera(raw_camera, analysis)
        start = round(duration_seconds * i / count, 3)
        end = round(duration_seconds * (i + 1) / count, 3)
        energy = round(min(0.95, 0.30 + 0.55 * (i / max(1, count - 1))), 3) if count > 1 else 0.5
        if i == count - 1 and count > 2:
            energy = 0.40
        energy_label = "low" if energy < 0.4 else ("mid" if energy < 0.65 else ("high" if energy < 0.85 else "peak"))
        if i < len(ollama_actions):
            action = ollama_actions[i]
            try:
                from .brand_text import enforce_exact_terms, extract_protected_terms
                protected = extract_protected_terms(f"{title} {desc}")
                if protected:
                    action = enforce_exact_terms(action, protected)
            except Exception:                                 # noqa: BLE001
                pass
        elif desc and language == "fr":
            action = (f"{role_fr.capitalize()} — {desc}" if i == 0
                      else f"{role_fr.capitalize()} ({i + 1}/{count}) : angle complémentaire, {desc}.")
        elif desc and i == 0:
            action = f"{base_action} — {desc}."
        else:
            action = f"{base_action}."
        if analysis["no_narration"]:
            narration = ""
        else:
            narration = (
                f"{action.rstrip('.')}" if i < len(ollama_actions)
                else (f"{desc}" if i == 0 and desc else f"{action.rstrip('.')}.")
            )
        scene = {
            "scene_id": f"sc-{uuid.uuid4().hex[:10]}",
            "index": i,
            "number": i + 1,
            "start_second": start,
            "end_second": end,
            "start_frame": round(start * 24),
            "end_frame": round(end * 24),
            "duration": round(end - start, 3),
            "energy": energy,
            "energy_label": energy_label,
            "valence": 0.6,
            "arousal": energy,
            "mood_en": "neutral",
            "mood_fr": "neutre",
            "emotion": {"en": "neutral", "fr": "neutre", "valence": 0.6, "arousal": energy},
            "role_en": role_en,
            "role_fr": role_fr,
            "characters": char_text,
            "decor": decor_text,
            "shot_scale": shot_scale,
            "camera": camera,
            "camera_fr": _SIMPLE_CAM_FR.get(camera, camera),
            "action": action,
            "narration": narration,
            "lyrics_excerpt": "",
            "state": "planned",
            "generation_state": "not_generated",
        }
        scene["prompt"] = _non_music_prompt(
            scene, resolved_style, title, project_type,
            description=desc, analysis=analysis,
        )
        scenes.append(scene)

    arc = " → ".join(s["role_fr" if language == "fr" else "role_en"] for s in scenes)
    dur_str = f"{duration_seconds:g}"
    synopsis = (
        f"« {title} » — vidéo {project_type} de {dur_str} s en {count} scènes. "
        f"{(desc + ' ') if desc else ''}Progression : {arc}."
        if language == "fr"
        else f"\"{title}\" — a {dur_str}s {project_type} video in {count} scenes. "
        f"{(desc + ' ') if desc else ''}Arc: {arc}."
    )
    continuity_text = (
        CONTINUITY_RULES if analysis["has_humans"]
        else "Subject finish, lighting, reflections, decor and lens language must stay consistent across all scenes."
    )
    return {
        "title": title,
        "synopsis": synopsis,
        "synopsis_language": language,
        "continuity": continuity_text,
        "identity_block": f"SUBJECTS: {char_text}" if analysis["has_humans"] else f"SUBJECT: {char_text}",
        "subject_analysis": analysis,
        "style_direction": resolved_style,
        "music_required": False,
        "project_type": project_type,
        "description": desc,
        "scenes": scenes,
        "scene_count": len(scenes),
        "generator": generator,
        "seed": seed or rng.randint(1, 9999),
    }
