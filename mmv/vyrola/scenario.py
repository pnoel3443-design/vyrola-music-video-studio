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
    for threshold, options in pairs:
        if energy <= threshold + 0.35:
            return options
    return pairs[-1][1]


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
        "scenes": scenes,
        "scene_count": len(scenes),
        "generator": generator,
        "seed": seed or 42,
    }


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
    actions = ENERGY_ACTIONS[scene["energy_label"]]
    scene["shot_scale"] = rng.choice(scales)
    scene["camera"] = rng.choice(cameras)
    scene["action"] = rng.choice(actions)
    identity_block = (SingerLibrary.identity_prompt_block(singer) if singer else scenario.get("identity_block", ""))
    scene["prompt"] = _scene_prompt(scene, identity_block, style_direction or "Cinematic photography.", scenario.get("title", "Untitled song"))
    scene["regenerated"] = True
    scene["state"] = "regenerated"
    return scenario


def edit_scene(scenario: dict, index: int, *, prompt: str | None = None,
               action: str | None = None, camera: str | None = None,
               shot_scale: str | None = None, decor: str | None = None,
               characters: str | None = None,
               singer: dict | None = None, style_direction: str | None = None,
               image_id: str | None = None, motion: str | None = None) -> dict:
    """Manual scene editing: override staging fields and/or the prompt text.

    A free-text prompt edit is kept verbatim (the creator's words win); a field
    edit rebuilds the prompt deterministically so continuity rules stay inside.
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
    for key, value in (("action", action), ("camera", camera), ("shot_scale", shot_scale),
                       ("decor", decor), ("characters", characters)):
        if value is not None and str(value).strip():
            scene[key] = str(value).strip()
    # Phase 4 — Magic Image Direct + Magic Motion: the assigned personal image
    # and its motion description travel with the scene, never force regeneration.
    if image_id is not None:
        scene["image_id"] = str(image_id).strip()
        scene["image_source"] = "personal" if str(image_id).strip() else ""
    if motion is not None:
        scene["motion"] = str(motion).strip()
    if prompt is None:
        identity_block = (SingerLibrary.identity_prompt_block(singer) if singer
                          else scenario.get("identity_block", ""))
        scene["prompt"] = _scene_prompt(scene, identity_block,
                                        style_direction or "Cinematic photography.",
                                        scenario.get("title", "Untitled song"))
    scene["state"] = "edited"
    return scenario


def swap_scene_staging(scenario: dict, index: int, offset: int) -> dict:
    """Move a scene's staging to another time slot (montage edit before rendering).

    Time slots stay anchored to the music (start/end, energy and emotion belong
    to the slot); only the staging (shot, camera, action, decor, characters,
    prompt) travels. This keeps every cut beat-locked whatever the order chosen.
    """
    scenes = scenario.get("scenes", [])
    target = index + offset
    if not (0 <= index < len(scenes) and 0 <= target < len(scenes)):
        raise ValueError("Cannot move the scene there")
    if scenes[index].get("locked") or scenes[target].get("locked"):
        raise ValueError("A locked scene cannot move — unlock it first")
    staging_keys = ("shot_scale", "camera", "action", "decor", "characters", "prompt",
                    "prompt_edited", "lyrics_excerpt")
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
    scenes = scenario.get("scenes", [])
    for i, scene in enumerate(scenes):
        scene["index"] = i
        scene["number"] = i + 1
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
