"""Viral Video Structural Analyzer & Legal Original Recreation (§23).

Analyzes a **locally provided** reference video using FFmpeg + Pillow to extract
**purely structural pacing & visual craft cues**:
- duration, resolution, aspect ratio, fps, audio presence
- scene cut timestamps (FFmpeg ``select='gt(scene,threshold)'``)
- shot rhythm (average shot length, hook length, pacing label)
- audio presence / silence segments (FFmpeg ``silencedetect``)
- representative keyframes saved under the workspace cache
- dominant luminance & palette summary (Pillow)

Legal & ethical rules (strictly enforced):
- Never downloads videos from third-party URLs (no scraping/DRM bypass).
- Never copies, clones, or re-uses copyrighted footage, audio, scripts, or
  person likenesses.
- ``build_recreation_storyboard()`` **requires** ``rights_attested=True`` and
  generates a **100% original** storyboard inspired only by the pacing/rhythm.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image


def _aspect_label(w: int, h: int) -> str:
    if not w or not h:
        return "16:9"
    r = w / h
    if abs(r - 9 / 16) < 0.08:
        return "9:16"
    if abs(r - 1.0) < 0.08:
        return "1:1"
    if abs(r - 4 / 5) < 0.08:
        return "4:5"
    return "16:9"


def _dominant_palette(img_path: Path, count: int = 3) -> tuple[list[str], float]:
    with Image.open(img_path) as im:
        small = im.convert("RGB").resize((96, 96))
        gray = small.convert("L")
        pixels = list(gray.getdata())
        mean_luma = round(sum(pixels) / max(1, len(pixels)), 1)
        quant = small.quantize(colors=max(2, count), method=Image.Quantize.MEDIANCUT).convert("RGB")
        colors = sorted(quant.getcolors(maxcolors=256) or [], reverse=True)[:count]
        hexes = [f"#{r:02x}{g:02x}{b:02x}" for _, (r, g, b) in colors]
        return hexes, mean_luma


def analyze_reference_video(
    video_path: str | Path,
    *,
    keyframes_dir: str | Path | None = None,
    scene_threshold: float = 0.30,
    max_keyframes: int = 8,
    ffmpeg: str = "ffmpeg",
) -> dict[str, Any]:
    """Extract structural pacing, cut timestamps, silences, and keyframes via FFmpeg."""
    from .export import probe_media, resolve_ffmpeg

    src = Path(video_path)
    if not src.is_file() or src.stat().st_size == 0:
        raise ValueError("Reference video file not found or empty.")
    exe = resolve_ffmpeg(ffmpeg)
    meta = probe_media(src, exe)
    duration = float(meta.get("duration") or 0.0)
    if duration <= 0.1:
        raise ValueError("Could not read a valid duration from the reference video.")
    w = int(meta.get("width") or 1280)
    h = int(meta.get("height") or 720)
    fps = float(meta.get("fps") or 24.0)

    # 1. Scene cut detection via FFmpeg select + showinfo
    thresh = max(0.10, min(0.85, float(scene_threshold)))
    cut_proc = subprocess.run(
        [exe, "-nostdin", "-i", str(src),
         "-vf", f"select='gt(scene,{thresh})',showinfo", "-f", "null", "-"],
        capture_output=True, text=True, timeout=180,
    )
    cuts: list[float] = []
    for m in re.finditer(r"pts_time:\s*([\d.]+)", cut_proc.stderr or ""):
        t = round(float(m.group(1)), 2)
        if 0.35 < t < duration - 0.25 and (not cuts or t - cuts[-1] >= 0.45):
            cuts.append(t)

    # Build shot spans
    boundaries = [0.0] + cuts + [round(duration, 2)]
    shots: list[dict[str, Any]] = []
    for i in range(len(boundaries) - 1):
        st, en = boundaries[i], boundaries[i + 1]
        shots.append({
            "index": i,
            "number": i + 1,
            "start": round(st, 2),
            "end": round(en, 2),
            "duration": round(max(0.2, en - st), 2),
            "role": "hook" if i == 0 else ("outro" if i == len(boundaries) - 2 and len(boundaries) > 2 else "beat"),
        })
    avg_shot = round(duration / max(1, len(shots)), 2)
    hook_len = shots[0]["duration"] if shots else round(duration, 2)
    pacing = "fast" if avg_shot < 2.2 else ("medium" if avg_shot < 4.5 else "calm")
    pacing_fr = {"fast": "rapide / dynamique", "medium": "équilibré", "calm": "posé / cinématographique"}[pacing]

    # 2. Audio silence detection (when audio stream exists)
    silences: list[dict[str, float]] = []
    if meta.get("has_audio"):
        s_proc = subprocess.run(
            [exe, "-nostdin", "-i", str(src),
             "-af", "silencedetect=noise=-35dB:d=0.4", "-f", "null", "-"],
            capture_output=True, text=True, timeout=120,
        )
        cur_start: float | None = None
        for line in (s_proc.stderr or "").splitlines():
            ms = re.search(r"silence_start:\s*([\d.]+)", line)
            me = re.search(r"silence_end:\s*([\d.]+)", line)
            if ms:
                cur_start = round(float(ms.group(1)), 2)
            elif me and cur_start is not None:
                silences.append({"start": cur_start, "end": round(float(me.group(1)), 2)})
                cur_start = None

    # 3. Extract representative keyframes at shot midpoints
    keyframes: list[dict[str, Any]] = []
    if keyframes_dir is not None:
        kdir = Path(keyframes_dir)
        kdir.mkdir(parents=True, exist_ok=True)
        step = max(1, len(shots) // max(1, int(max_keyframes)))
        picked = shots[::step][:max_keyframes]
        for sh in picked:
            mid = round((sh["start"] + sh["end"]) / 2.0, 2)
            kfile = kdir / f"kf-{sh['index']:02d}.jpg"
            subprocess.run(
                [exe, "-nostdin", "-y", "-v", "error", "-ss", f"{mid:.2f}",
                 "-i", str(src), "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "4", str(kfile)],
                capture_output=True, text=True, timeout=60,
            )
            if kfile.is_file() and kfile.stat().st_size > 0:
                palette, luma = _dominant_palette(kfile)
                keyframes.append({
                    "shot_index": sh["index"],
                    "time": mid,
                    "file": kfile.name,
                    "palette": palette,
                    "mean_luma": luma,
                })

    return {
        "file": src.name,
        "duration": round(duration, 2),
        "width": w,
        "height": h,
        "aspect": _aspect_label(w, h),
        "fps": round(fps, 2),
        "has_audio": bool(meta.get("has_audio")),
        "cut_timestamps": cuts,
        "shot_count": len(shots),
        "shots": shots,
        "avg_shot_seconds": avg_shot,
        "hook_seconds": hook_len,
        "pacing": pacing,
        "pacing_fr": pacing_fr,
        "silences": silences,
        "keyframes": keyframes,
        "analysis_scope": "structural_only",
        "legal_note_fr": ("Analyse strictement structurelle (rythme, coupes, silences, palette). "
                          "Aucune copie de vidéo, audio, texte ou personne protégée."),
        "legal_note_en": ("Strictly structural analysis (pacing, cuts, silences, palette). "
                          "No copying of protected footage, audio, scripts, or likenesses."),
    }


def build_recreation_storyboard(
    analysis: dict[str, Any],
    *,
    original_topic: str,
    title: str = "",
    language: str = "fr",
    project_type: str = "short_film",
    style_direction: str = "cinematic photography, clean natural lighting",
    rights_attested: bool = False,
) -> dict[str, Any]:
    """Draft a 100% original storyboard matching only the structural pacing of ``analysis``."""
    from . import safety as safety_mod
    from . import scenario as scenario_mod

    if not rights_attested:
        raise ValueError(
            "Confirmez que vous créez une œuvre 100 % originale sans copier ni violer de droits tiers "
            "(rights_attested=True). / Confirm you are creating a 100% original work without copying "
            "protected content (rights_attested=True)."
        )
    topic = (original_topic or "").strip()
    if len(topic) < 4:
        raise ValueError("Décrivez votre propre sujet original (au moins 4 caractères).")
    check = safety_mod.check_text(f"{title} {topic}", stage="viral_recreate")
    if not check.allowed:
        raise ValueError(f"{check.message_fr} / {check.message_en}")

    shots = list(analysis.get("shots") or [])
    total_dur = max(3.0, min(300.0, float(analysis.get("duration") or 10.0)))
    target_count = max(1, min(12, len(shots) or max(2, round(total_dur / 3.0))))
    avg_sec = round(total_dur / target_count, 2)

    scn = scenario_mod.build_simple_scenario(
        title=(title or topic[:48]).strip(),
        description=topic,
        project_type=project_type,
        style_direction=style_direction,
        duration_seconds=total_dur,
        scene_seconds=avg_sec,
        language="en" if str(language).lower().startswith("en") else "fr",
    )
    # Match original shot boundary durations when shot count aligns.
    if len(shots) == len(scn.get("scenes", [])):
        for sc, sh in zip(scn["scenes"], shots):
            scenario_mod._set_span(sc, float(sh["start"]), float(sh["end"]))
            sc["pacing_role"] = sh.get("role", "beat")

    return {
        "scenario": scn,
        "aspect": analysis.get("aspect", "16:9"),
        "inspired_by_pacing": {
            "shot_count": len(scn.get("scenes", [])),
            "duration": total_dur,
            "pacing": analysis.get("pacing", "medium"),
            "hook_seconds": analysis.get("hook_seconds", avg_sec),
        },
        "rights_attested": True,
        "original_work": True,
    }
