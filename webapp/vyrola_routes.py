"""Vyrola API routes — installed into the studio app alongside the Mondo routes.

All endpoints are additive (``/api/vyrola/...``). They never spend money:
analysis, scenario, estimation and export run locally; external engines are
only reached through the existing, approval-gated Mondo flows.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from mmv.storage import Storage, identifier, inside, read_json, write_json
from mmv.vyrola import benchmark as vy_benchmark
from mmv.vyrola import engine_matrix
from mmv.vyrola import image_direct, models_registry, render_queue
from mmv.vyrola import montage as vy_montage
from mmv.vyrola import safety as safety_mod
from mmv.vyrola.video_engines import detect_all as detect_video_engines
from mmv.vyrola.video_engines import machine_profile, select_video_engine
from mmv.vyrola.video_engines.ffmpeg_motion import FFmpegMotionEngine, motion_from_description
from mmv.vyrola.continuity import check_continuity
from mmv.vyrola.diagnostics import run_diagnostics
from mmv.vyrola.emotion import analyze_song
from mmv.vyrola.estimates import estimate
from mmv.vyrola.export import ASPECTS, QUALITIES, export_clip
from mmv.vyrola.i18n import get_language, languages
from mmv.vyrola.ollama import detect as detect_ollama, generate as ollama_generate
from mmv.vyrola.concert import DEFAULT_CHRISTMAS_CONCERT, build_concert_scenario
from mmv.vyrola.projects import ProjectStore
from mmv.vyrola.scenario import (add_scene, build_scenario, build_simple_scenario,
                                 delete_scene, edit_scene, duplicate_scene, lock_scene,
                                 parse_timed_lyrics, regenerate_scene, swap_scene_staging)
from mmv.vyrola import prompt_optimizer as vy_prompts
from mmv.vyrola.singers import GENDERS, SingerLibrary


def _vyrola_dir(store: Storage) -> Path:
    directory = store.home / "vyrola"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _safety_guard(*texts: str, stage: str = "request") -> None:
    """Magic Safety: essential text control — always on, never disableable.

    Raises a bilingual, explanatory error (without repeating the offending
    content) when a prohibited category is detected.
    """
    combined = "\n".join(text for text in texts if text)
    report = safety_mod.check_text(combined, stage=stage)
    if not report.allowed:
        raise ValueError(f"{report.message_fr} / {report.message_en}")


def _ffmpeg_exe() -> str:
    import shutil as _shutil

    found = _shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:                              # pragma: no cover
        raise ValueError("FFmpeg is required for this action — install it first.") from exc


class SingerBody(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_\-]{0,63}$")
    name: str = ""
    gender: str = "neutral"
    voice: dict = Field(default_factory=dict)
    appearance: str = ""
    identity_notes: str = ""
    style_affinity: str = ""


class SingerPatch(BaseModel):
    name: str | None = None
    gender: str | None = None
    voice: dict | None = None
    appearance: str | None = None
    identity_notes: str | None = None
    style_affinity: str | None = None


class AnalyzeBody(BaseModel):
    song: str
    lyrics: str = ""
    beats_per_bar: int = 4


class ScenarioBody(BaseModel):
    analysis_id: str = ""
    song: str = ""
    lyrics: str = ""
    title: str = "Untitled song"
    singer_id: str = ""
    style_direction: str = ("Cinematic music-video photography, expressive lighting, "
                            "rich color, rhythmic movement.")
    decor: str = ""
    seed: int = 42
    use_ollama: bool = False
    ollama_model: str = ""
    target_scene_seconds: float = Field(default=8.0, ge=3.0, le=30.0)


class ConcertBody(BaseModel):
    analysis_id: str = ""
    title: str = "Christmas Concert"
    singer_id: str = ""
    seed: int = 42
    use_ollama: bool = False
    ollama_model: str = ""
    target_scene_seconds: float = Field(default=8.0, ge=3.0, le=30.0)
    concert: dict = Field(default_factory=dict)


class SceneEditBody(BaseModel):
    scenario_id: str
    index: int
    prompt: str | None = None
    action: str | None = None
    camera: str | None = None
    shot_scale: str | None = None
    decor: str | None = None
    characters: str | None = None
    narration: str | None = None
    singer_id: str = ""
    style_direction: str = ""
    image_id: str | None = None
    motion: str | None = None
    duration: float | None = None


class SceneMoveBody(BaseModel):
    scenario_id: str
    index: int
    offset: int = Field(ge=-50, le=50)


class SceneRegenBody(BaseModel):
    scenario_id: str
    index: int
    seed: int | None = None
    singer_id: str = ""
    style_direction: str = ""


class EstimateBody(BaseModel):
    duration_seconds: float = Field(gt=0, le=3600)
    backend: str = "local_h3"
    resolution: str = "768p"
    aspect: str = "16:9"
    quality: str = "full_hd"
    writer_calls: int = Field(default=1, ge=0, le=500)
    vision_calls: int = Field(default=0, ge=0, le=500)
    lipsync: bool = False
    upscales: int = Field(default=0, ge=0, le=50)


class ExportBody(BaseModel):
    source: str
    aspect: str = "16:9"
    quality: str = "full_hd"
    fit: str = "pad"
    fps: int = 24
    dry_run: bool = False
    ai_generated: bool = True
    attested: bool = False
    allow_partial: bool = False
    expected_scenes: int | None = None
    rendered_scenes: int | None = None
    watermark: dict | None = None


def install_vyrola_routes(app: FastAPI, store: Storage) -> None:
    singers = SingerLibrary(store.home)
    web_root = Path(__file__).parent

    @app.get("/vyrola.css")
    def vyrola_css():
        return FileResponse(web_root / "vyrola.css", media_type="text/css")

    # -- interface language -------------------------------------------------
    @app.get("/api/vyrola/i18n")
    def vyrola_i18n(lang: str = "en"):
        from mmv.vyrola.multilingual import load_locale_bundle
        return load_locale_bundle(lang)

    # -- summary -------------------------------------------------------------
    @app.get("/api/vyrola/status")
    def vyrola_status():
        return {
            "version": "1.0.0",
            "ollama": detect_ollama(),
            "singers": len(singers.list()),
            "engine_matrix": engine_matrix.matrix(),
            "aspects": list(ASPECTS),
            "qualities": list(QUALITIES),
        }

    # -- engine matrix --------------------------------------------------------
    @app.get("/api/vyrola/engine-matrix")
    def vyrola_matrix(platform: str = "mac"):
        return {"platform": platform, "engines": engine_matrix.for_platform(platform)}

    # -- virtual singers ------------------------------------------------------
    @app.get("/api/vyrola/singers")
    def vyrola_singers():
        return {"singers": singers.list()}

    @app.post("/api/vyrola/singers")
    def vyrola_singer_create(value: SingerBody):
        data = value.model_dump()
        _safety_guard(data.get("name", ""), data.get("appearance", ""),
                      data.get("identity_notes", ""), stage="request")
        if data.get("gender") not in GENDERS:
            raise ValueError("Unknown gender")
        if not data.get("appearance"):
            raise ValueError("Visual appearance is required")
        return singers.create(data)

    @app.get("/api/vyrola/singers/{singer_id}")
    def vyrola_singer_get(singer_id: str):
        return singers.get(singer_id)

    @app.put("/api/vyrola/singers/{singer_id}")
    def vyrola_singer_update(singer_id: str, value: SingerPatch):
        data = {k: v for k, v in value.model_dump().items() if v is not None}
        _safety_guard(data.get("name", ""), data.get("appearance", ""),
                      data.get("identity_notes", ""), stage="request")
        return singers.update(singer_id, data)

    @app.delete("/api/vyrola/singers/{singer_id}")
    def vyrola_singer_delete(singer_id: str):
        singers.delete(singer_id)
        return {"deleted": singer_id}

    @app.post("/api/vyrola/singers/{singer_id}/references")
    def vyrola_singer_reference(singer_id: str, file: UploadFile = File(...)):
        return singers.add_reference_image(singer_id, file.filename or "ref.png", file.file.read())

    @app.delete("/api/vyrola/singers/{singer_id}/references/{filename}")
    def vyrola_singer_reference_delete(singer_id: str, filename: str):
        return singers.remove_reference_image(singer_id, filename)

    @app.get("/api/vyrola/singers/{singer_id}/references/{filename}")
    def vyrola_singer_reference_get(singer_id: str, filename: str):
        return FileResponse(singers.reference_path(singer_id, filename))

    # -- Magic Singer: bridge into the Mondo cast system ------------------------
    @app.post("/api/vyrola/singers/{singer_id}/cast")
    def vyrola_singer_cast(singer_id: str):
        """Sync a virtual singer into the Mondo actor cast (no duplicates).

        The singer's first reference image becomes the actor reference; name and
        visual description are kept in sync. The actor then appears in the
        Music Video cast list and receives all standard Mondo casting features.
        """
        from mmv import actors as mondo_actors

        record = singers.get(singer_id)
        references = record.get("references") or []
        if not references:
            raise ValueError(
                "Ajoutez une image de référence à cette chanteuse pour la distribuer dans le clip "
                "(Add a reference image to this singer before casting her)")
        portrait = singers.reference_path(singer_id, references[0])
        description = record["appearance"]
        if record.get("identity_notes"):
            description += f"\nIdentity anchors: {record['identity_notes']}"
        voice = record.get("voice", {})
        voice_bits = " · ".join(v for v in (voice.get("timbre"), voice.get("range")) if v)
        if voice_bits:
            description += f"\nVoice profile: {voice_bits}"
        description += "\nWardrobe, hairstyle, face and age stay identical in every scene."

        actor_id = identifier(singer_id)
        actor_path = store.home / "actors" / actor_id / "actor.json"
        if actor_path.exists():
            actor = read_json(actor_path) or {}
            actor["name"] = record["name"]
            actor["description"] = description
            write_json(actor_path, actor)
            action = "updated"
        else:
            actor = mondo_actors.create_actor(store, actor_id, record["name"], description,
                                              portrait.read_bytes())
            action = "created"
        return {"actor": actor, "action": action,
                "portrait": f"/api/vyrola/singers/{identifier(singer_id)}/references/{references[0]}",
                "selected_in": "video-form"}

    @app.delete("/api/vyrola/singers/{singer_id}/cast")
    def vyrola_singer_uncast(singer_id: str):
        """Remove the singer's cast actor from the next clip (explicit user action)."""
        import shutil

        actor_id = identifier(singer_id)
        actor_dir = store.home / "actors" / actor_id
        if not actor_dir.is_dir():
            raise ValueError("This singer is not cast in the video.")
        shutil.rmtree(actor_dir)
        return {"removed": True, "actor_id": actor_id}

    # -- analysis -------------------------------------------------------------
    @app.post("/api/vyrola/analyze")
    def vyrola_analyze(value: AnalyzeBody):
        song = inside(store.home / "uploads", value.song)
        if not song.is_file():
            raise ValueError("Song not found — upload it first")
        lyrics = value.lyrics.strip()
        _safety_guard(lyrics, stage="request")
        digest = hashlib.sha256(song.read_bytes()).hexdigest()
        cache = _vyrola_dir(store) / "analysis" / f"{digest}.json"
        cache.parent.mkdir(exist_ok=True)
        cached = read_json(cache)
        if cached and cached.get("beats_per_bar") == value.beats_per_bar and cached.get("lyrics_hash") == hashlib.sha256(lyrics.encode()).hexdigest():
            return {"id": digest, "analysis": cached["analysis"], "cached": True}
        analysis = analyze_song(song, lyrics=lyrics or None, beats_per_bar=value.beats_per_bar)
        if lyrics:
            analysis["lyrics_timed"] = parse_timed_lyrics(lyrics)
        write_json(cache, {"beats_per_bar": value.beats_per_bar,
                           "lyrics_hash": hashlib.sha256(lyrics.encode()).hexdigest(),
                           "analysis": analysis})
        return {"id": digest, "analysis": analysis, "cached": False}

    def _load_analysis(value: ScenarioBody) -> dict:
        if value.analysis_id:
            if not re.fullmatch(r"[0-9a-f]{8,64}", value.analysis_id):
                raise ValueError("Invalid analysis id")
            cached = read_json(_vyrola_dir(store) / "analysis" / f"{value.analysis_id}.json")
            if cached:
                return cached["analysis"]
            raise ValueError("Analysis not found — run the analysis first")
        if value.song:
            song = inside(store.home / "uploads", value.song)
            analysis = analyze_song(song, lyrics=value.lyrics or None)
            if value.lyrics:
                analysis["lyrics_timed"] = parse_timed_lyrics(value.lyrics)
            return analysis
        raise ValueError("Provide analysis_id or song")

    # -- scenario --------------------------------------------------------------
    @app.post("/api/vyrola/scenario")
    def vyrola_scenario(value: ScenarioBody):
        _safety_guard(value.title, value.style_direction, value.decor,
                      value.lyrics, stage="scenario")
        analysis = _load_analysis(value)
        singer = None
        if value.singer_id:
            singer = singers.get(value.singer_id)
        client = None
        model = value.ollama_model or detect_ollama().get("suggested_model")
        if value.use_ollama and model:
            client = _OllamaClient()
        scenario = build_scenario(
            analysis, singer=singer, style_direction=value.style_direction,
            title=value.title, seed=value.seed, ollama_client=client,
            ollama_model=model if value.use_ollama else None,
            target_scene_seconds=value.target_scene_seconds, decor=value.decor,
        )
        scenario_id = hashlib.sha256(
            (value.title + json.dumps(analysis.get("beat_frames", []), separators=(",", ":")) + str(value.seed)).encode()
        ).hexdigest()[:16]
        directory = _vyrola_dir(store) / "scenarios"
        directory.mkdir(exist_ok=True)
        write_json(directory / f"{scenario_id}.json", {"id": scenario_id, "created_at": time.time(), "scenario": scenario})
        return {"id": scenario_id, "scenario": scenario}

    @app.post("/api/vyrola/scenario/scene")
    def vyrola_scene_regen(value: SceneRegenBody):
        directory = _vyrola_dir(store) / "scenarios"
        cached = read_json(directory / f"{identifier(value.scenario_id)}.json")
        if not cached:
            raise ValueError("Scenario not found")
        singer = singers.get(value.singer_id) if value.singer_id else None
        scenario = regenerate_scene(cached["scenario"], value.index, seed=value.seed,
                                    singer=singer, style_direction=value.style_direction or None)
        cached["scenario"] = scenario
        write_json(directory / f"{identifier(value.scenario_id)}.json", cached)
        return {"id": value.scenario_id, "scenario": scenario}

    @app.post("/api/vyrola/scenario/scene/edit")
    def vyrola_scene_edit(value: SceneEditBody):
        _safety_guard(value.prompt, value.action, value.decor, value.characters,
                      value.narration, stage="prompt")
        directory = _vyrola_dir(store) / "scenarios"
        cached = read_json(directory / f"{identifier(value.scenario_id)}.json")
        if not cached:
            raise ValueError("Scenario not found")
        singer = singers.get(value.singer_id) if value.singer_id else None
        scenario = edit_scene(cached["scenario"], value.index, prompt=value.prompt,
                              action=value.action, camera=value.camera,
                              shot_scale=value.shot_scale, decor=value.decor,
                              characters=value.characters, narration=value.narration,
                              singer=singer, style_direction=value.style_direction or None,
                              image_id=value.image_id, motion=value.motion,
                              duration=value.duration)
        cached["scenario"] = scenario
        write_json(directory / f"{identifier(value.scenario_id)}.json", cached)
        return {"id": value.scenario_id, "scenario": scenario}

    @app.post("/api/vyrola/scenario/scene/move")
    def vyrola_scene_move(value: SceneMoveBody):
        directory = _vyrola_dir(store) / "scenarios"
        cached = read_json(directory / f"{identifier(value.scenario_id)}.json")
        if not cached:
            raise ValueError("Scenario not found")
        scenario = swap_scene_staging(cached["scenario"], value.index, value.offset)
        cached["scenario"] = scenario
        write_json(directory / f"{identifier(value.scenario_id)}.json", cached)
        return {"id": value.scenario_id, "scenario": scenario}

    # -- Magic Concert --------------------------------------------------------
    @app.get("/api/vyrola/concert/preset")
    def vyrola_concert_preset():
        return {"preset": DEFAULT_CHRISTMAS_CONCERT}

    @app.post("/api/vyrola/concert")
    def vyrola_concert(value: ConcertBody):
        _safety_guard(value.title, json.dumps(value.concert, ensure_ascii=False),
                      stage="scenario")
        analysis = _load_analysis(ScenarioBody(analysis_id=value.analysis_id, title=value.title))
        singer = singers.get(value.singer_id) if value.singer_id else None
        client = None
        model = value.ollama_model or detect_ollama().get("suggested_model")
        if value.use_ollama and model:
            client = _OllamaClient()
        scenario = build_concert_scenario(
            analysis, singer=singer, concert=value.concert, title=value.title,
            seed=value.seed, ollama_client=client,
            ollama_model=model if value.use_ollama else None,
            target_scene_seconds=value.target_scene_seconds,
        )
        scenario_id = hashlib.sha256(
            ("concert" + value.title + str(value.seed) + json.dumps(value.concert, sort_keys=True)).encode()
        ).hexdigest()[:16]
        directory = _vyrola_dir(store) / "scenarios"
        directory.mkdir(exist_ok=True)
        write_json(directory / f"{scenario_id}.json", {"id": scenario_id, "created_at": time.time(), "scenario": scenario})
        return {"id": scenario_id, "scenario": scenario}

    @app.get("/api/vyrola/scenarios")
    def vyrola_scenarios():
        directory = _vyrola_dir(store) / "scenarios"
        items = []
        for path in sorted(directory.glob("*.json")) if directory.is_dir() else []:
            cached = read_json(path)
            if cached:
                items.append({"id": cached.get("id", path.stem), "title": cached.get("scenario", {}).get("title", ""),
                              "scene_count": cached.get("scenario", {}).get("scene_count", 0),
                              "created_at": cached.get("created_at", 0)})
        return {"scenarios": sorted(items, key=lambda item: -item["created_at"])}

    @app.get("/api/vyrola/scenarios/{scenario_id}")
    def vyrola_scenario_get(scenario_id: str):
        cached = read_json(_vyrola_dir(store) / "scenarios" / f"{identifier(scenario_id)}.json")
        if not cached:
            raise ValueError("Scenario not found")
        return cached

    # -- estimates (arithmetic only) ------------------------------------------
    @app.post("/api/vyrola/estimate")
    def vyrola_estimate(value: EstimateBody):
        return estimate(
            value.duration_seconds, backend=value.backend, resolution=value.resolution,
            aspect=value.aspect, quality=value.quality, writer_calls=value.writer_calls,
            vision_calls=value.vision_calls, lipsync=value.lipsync, upscales=value.upscales,
            settings=store.settings(),
        )

    # -- diagnostics & ollama ---------------------------------------------------
    @app.get("/api/vyrola/diagnostics")
    def vyrola_diagnostics():
        return run_diagnostics(store.home, settings=store.settings())

    @app.get("/api/vyrola/engine-select")
    def vyrola_engine_select(verify: bool = False):
        """Smart engine selection from real probes (optionally with smoke tests)."""
        import os as _os

        from mmv.vyrola.engine_select import select_engines

        settings = store.settings()
        report = run_diagnostics(store.home, settings=settings)
        ollama_info = report.get("ollama") or {}

        installed = {"ollama": ollama_info.get("models", [])}
        # Real model presence in a configured ComfyUI models folder (never downloaded here).
        comfy_models_dir = ""
        if settings.get("comfy_input"):
            candidate = Path(settings["comfy_input"]).expanduser().parent / "models"
            if candidate.is_dir():
                comfy_models_dir = str(candidate)
        video_names, lipsync_names = [], []
        lipsync_tokens = ("liveportrait", "musetalk", "latentsync", "echomimic",
                          "sadtalker", "lipsync", "multitalk", "wav2lip", "hallo")
        if comfy_models_dir:
            for folder in ("diffusion_models", "unet", "checkpoints"):
                target = Path(comfy_models_dir) / folder
                if target.is_dir():
                    video_names.extend([p.name for p in sorted(target.iterdir())
                                        if p.suffix.lower() in (".safetensors", ".ckpt", ".pt", ".pth")][:20])
            for folder in ("liveportrait", "musetalk", "latentsync", "sadtalker", "loras"):
                target = Path(comfy_models_dir) / folder
                if target.is_dir():
                    for p in sorted(target.iterdir()):
                        if p.suffix.lower() in (".safetensors", ".ckpt", ".pt", ".pth", ".onnx"):
                            if folder != "loras" or any(tok in p.name.lower() for tok in lipsync_tokens):
                                lipsync_names.append(p.name)
        installed["comfy_video"] = video_names[:30]
        installed["comfy_lipsync"] = lipsync_names[:30]

        smoke: dict = {}
        if verify and ollama_info.get("available"):
            model = ollama_info.get("suggested_model")
            if model:
                try:
                    ollama_generate(model, "Reply with the single word: ready", timeout=45)
                    smoke["ollama"] = True
                except Exception:
                    smoke["ollama"] = False
        result = select_engines(report, settings, installed_models=installed, smoke_tests=smoke)
        result["comfy_models_dir"] = comfy_models_dir
        return result

    # -- Magic Safety (NEXORA shared moderation) -------------------------------
    @app.get("/api/vyrola/safety/status")
    def vyrola_safety_status():
        return {
            "engine": safety_mod.SAFETY_VERSION,
            "guards": safety_mod.moderation_guards(),
            "visual": safety_mod.check_visual_capability(False),
        }

    @app.post("/api/vyrola/safety/check")
    def vyrola_safety_check(value: dict):
        text = str(value.get("text", ""))
        stage = str(value.get("stage", "request"))
        _safety_guard(text, stage=stage)
        return safety_mod.check_text(text, stage=stage).as_dict()

    # -- Magic Project (autosave, library, undo/redo, resume) -------------------
    @app.get("/api/vyrola/projects")
    def vyrola_projects():
        return {"projects": ProjectStore(store.home).list()}

    @app.post("/api/vyrola/projects")
    def vyrola_project_upsert(value: dict):
        if value.get("id"):
            identifier(str(value["id"]).strip())
        _safety_guard(str(value.get("title", "")), stage="request")
        return ProjectStore(store.home).upsert(value)

    @app.get("/api/vyrola/projects/{project_id}")
    def vyrola_project_get(project_id: str):
        return ProjectStore(store.home).get(identifier(project_id))

    @app.delete("/api/vyrola/projects/{project_id}")
    def vyrola_project_delete(project_id: str):
        return ProjectStore(store.home).delete(identifier(project_id))

    @app.post("/api/vyrola/projects/{project_id}/undo")
    def vyrola_project_undo(project_id: str):
        return ProjectStore(store.home).undo(identifier(project_id))

    @app.post("/api/vyrola/projects/{project_id}/redo")
    def vyrola_project_redo(project_id: str):
        return ProjectStore(store.home).redo(identifier(project_id))

    @app.get("/api/vyrola/projects/{project_id}/resume")
    def vyrola_project_resume(project_id: str):
        return ProjectStore(store.home).resume(identifier(project_id))

    # -- storyboard scene operations (Magic Storyboard) -------------------------
    def _load_scenario_cached(scenario_id: str) -> tuple[dict, Path]:
        directory = _vyrola_dir(store) / "scenarios"
        path = directory / f"{identifier(scenario_id)}.json"
        cached = read_json(path)
        if not cached:
            raise ValueError("Scenario not found")
        return cached, path

    @app.post("/api/vyrola/scenario/scene/duplicate")
    def vyrola_scene_duplicate(value: SceneMoveBody):
        cached, path = _load_scenario_cached(value.scenario_id)
        scenario = duplicate_scene(cached["scenario"], value.index)
        cached["scenario"] = scenario
        write_json(path, cached)
        return {"id": value.scenario_id, "scenario": scenario}

    @app.post("/api/vyrola/scenario/scene/add")
    def vyrola_scene_add(value: SceneRegenBody):
        cached, path = _load_scenario_cached(value.scenario_id)
        singer = singers.get(value.singer_id) if value.singer_id else None
        scenario = add_scene(cached["scenario"], value.index, seed=value.seed,
                             singer=singer, style_direction=value.style_direction or None)
        cached["scenario"] = scenario
        write_json(path, cached)
        return {"id": value.scenario_id, "scenario": scenario}

    @app.post("/api/vyrola/scenario/scene/delete")
    def vyrola_scene_delete(value: SceneMoveBody):
        cached, path = _load_scenario_cached(value.scenario_id)
        scenario = delete_scene(cached["scenario"], value.index)
        cached["scenario"] = scenario
        write_json(path, cached)
        return {"id": value.scenario_id, "scenario": scenario}

    @app.post("/api/vyrola/scenario/scene/lock")
    def vyrola_scene_lock(value: dict):
        scenario_id = str(value.get("scenario_id", ""))
        index = int(value.get("index", -1))
        locked = bool(value.get("locked", True))
        cached, path = _load_scenario_cached(scenario_id)
        scenario = lock_scene(cached["scenario"], index, locked)
        cached["scenario"] = scenario
        write_json(path, cached)
        return {"id": scenario_id, "scenario": scenario}

    @app.post("/api/vyrola/scenario/continuity")
    def vyrola_continuity(value: dict):
        cached, _ = _load_scenario_cached(str(value.get("scenario_id", "")))
        return check_continuity(cached["scenario"])

    # -- Magic Video helpers (real FFmpeg trims for test extracts) ---------------
    @app.post("/api/vyrola/magic/trim")
    def vyrola_magic_trim(value: dict):
        """Trim the imported song to a span with real FFmpeg (test extracts).

        body: {song, start?, end?, seconds?} -> {song, duration}
        """
        import subprocess

        song_name = inside(store.home / "uploads", str(value.get("song", "")))
        if not song_name.is_file():
            raise ValueError("Song not found — upload it first")
        start = max(0.0, float(value.get("start") or 0.0))
        if value.get("seconds"):
            end = start + max(3.0, min(60.0, float(value["seconds"])))
        else:
            end = float(value.get("end") or (start + 10.0))
        if end <= start:
            raise ValueError("The end must be after the start")
        digest = hashlib.sha256(f"{song_name.name}-{start}-{end}".encode()).hexdigest()[:12]
        target = store.home / "uploads" / f"trim-{digest}.mp3"
        if not target.is_file():
            command = [_ffmpeg_exe(), "-y", "-ss", f"{start:.3f}", "-to", f"{end:.3f}",
                       "-i", str(song_name), "-codec:a", "libmp3lame", "-b:a", "192k", str(target)]
            result = subprocess.run(command, capture_output=True, text=True, timeout=120)
            if result.returncode != 0:
                raise ValueError("FFmpeg could not trim the song — check the FFmpeg installation.")
        return {"song": target.name, "start": start, "end": end,
                "duration": round(end - start, 3)}

    @app.get("/api/vyrola/ollama")
    def vyrola_ollama():
        return detect_ollama()

    @app.post("/api/vyrola/ollama/generate")
    def vyrola_ollama_generate(value: dict):
        prompt_text = str(value.get("prompt", ""))
        system_text = str(value.get("system", "") or "")
        _safety_guard(prompt_text, system_text, stage="prompt")
        model = value.get("model") or detect_ollama().get("suggested_model")
        if not model:
            raise ValueError("No local Ollama model available")
        generated = ollama_generate(model, prompt_text, system=system_text or None)
        _safety_guard(generated, stage="generated")
        return {"text": generated}

    @app.post("/api/vyrola/prompts/optimize")
    def vyrola_prompt_optimize(value: dict):
        return vy_prompts.optimize_prompt(
            str(value.get("description", "")),
            engine=str(value.get("engine", "fastmetal")),
            style=str(value.get("style", "cinematic")),
            framing=str(value.get("framing", "medium shot")),
            camera=str(value.get("camera", "slow dolly-in")),
            lighting=str(value.get("lighting", "")),
            mood=str(value.get("mood", "cinematic")),
            motion=str(value.get("motion", "")),
            decor=str(value.get("decor", "")),
            characters=str(value.get("characters", "")),
            continuity=str(value.get("continuity", "")),
            negative_prompt=value.get("negative_prompt"),
            use_ollama=bool(value.get("use_ollama", False)),
            ollama_model=value.get("ollama_model") or None,
        )

    # -- export presets ---------------------------------------------------------
    @app.get("/api/vyrola/exports/sources")
    def vyrola_export_sources():
        sources = []
        seen: set[str] = set()
        for folder, prefix in (
            ("vyrola/exports", "vyrola/exports/"),
            ("exports", "exports/"),
            ("runs", "runs/"),
            ("vyrola/renders", "vyrola/renders/"),
        ):
            root = store.home / folder
            for path in sorted(root.rglob("*")) if root.is_dir() else []:
                if path.suffix.lower() in (".mp4", ".mov", ".webm") and path.is_file() and not path.name.startswith("."):
                    rel = prefix + path.relative_to(root).as_posix()
                    if rel in seen:
                        continue
                    seen.add(rel)
                    sources.append({"path": rel, "name": path.stem,
                                    "folder": folder, "bytes": path.stat().st_size,
                                    "mtime": path.stat().st_mtime})
        sources.sort(key=lambda item: item.get("mtime", 0), reverse=True)
        return {"sources": sources[:200]}

    @app.post("/api/vyrola/export")
    def vyrola_export(value: ExportBody):
        from mmv.vyrola.export import FIT_MODES, normalize_quality

        _safety_guard(value.source, stage="export")
        visual = safety_mod.check_visual_capability(False)
        if not value.attested and (value.ai_generated or not value.dry_run):
            raise ValueError(
                "Confirmez avoir regardé la vidéo avant export (la modération visuelle "
                "automatique n'est pas disponible sur cette machine). / Confirm you have "
                "watched the video before export (automatic visual moderation is not "
                "available on this machine).")
        if (value.expected_scenes is not None and value.rendered_scenes is not None
                and value.rendered_scenes < value.expected_scenes and not value.allow_partial and not value.dry_run):
            raise ValueError(
                f"Export partiel bloqué : {value.rendered_scenes}/{value.expected_scenes} scène(s) rendue(s). "
                "Terminez le rendu ou cochez « Autoriser l'export partiel »."
            )
        if value.aspect not in ASPECTS:
            raise ValueError(f"Unknown aspect — choose one of {', '.join(ASPECTS)}")
        quality = normalize_quality(value.quality)
        if quality not in QUALITIES:
            raise ValueError(f"Quality must be one of {', '.join(QUALITIES)}")
        if value.fit not in FIT_MODES:
            raise ValueError(f"Fit mode must be one of {', '.join(FIT_MODES)}")
        source = inside(store.home, value.source)
        if not source.is_file():
            raise ValueError("Source video not found")
        export_dir = store.home / "vyrola" / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        wm_cfg = None
        if isinstance(value.watermark, dict) and value.watermark.get("enabled"):
            wm_cfg = dict(value.watermark)
            logo_file = str(wm_cfg.pop("logo_file", "") or "").strip()
            if logo_file:
                wm_cfg["logo_path"] = str(image_direct.resolve_image(store.home, logo_file))
            elif wm_cfg.get("logo_path"):
                wm_cfg["logo_path"] = str(inside(store.home, str(wm_cfg["logo_path"])))
            _safety_guard(str(wm_cfg.get("text") or ""), stage="export")
        target = export_dir / f"{source.stem}-{value.aspect.replace(':', 'x')}-{quality}.mp4"
        result = export_clip(source, target, value.aspect, quality,
                             fit=value.fit, fps=value.fps,
                             watermark_config=wm_cfg,
                             ffmpeg=_ffmpeg_exe(), dry_run=value.dry_run)
        result["output"] = str(Path(result["output"]).name)
        result["download_url"] = f"/api/vyrola/exports/{result['output']}?download=true"
        result["safety"] = {"text_checked": True, "visual_checked": False,
                            "attested": value.attested,
                            "visual_message_en": visual["message_en"],
                            "visual_message_fr": visual["message_fr"]}
        return result


class _OllamaClient:
    """Adapter matching the scenario generator's optional LLM interface."""

    def generate(self, model: str, prompt: str, system: str | None = None) -> str:
        return ollama_generate(model, prompt, system=system)


# ------------------------------------------------- Phase 4 — Magic Video Engine Universal

class _BenchmarkRequest(BaseModel):
    image_file: str = Field(default="", description="Image from the personal library (optional for T2V-only engines like fastmetal)")
    seconds: float = 5.0
    engine: str = "ffmpeg_motion"
    width: int = 1280
    height: int = 720
    fps: int = 24
    prompt: str = ""
    mode: str = "auto"


class _QueueSync(BaseModel):
    scenes: list[dict] = Field(default_factory=list)


class _QueueMark(BaseModel):
    scene_index: int
    state: str
    output: str = ""
    error: str = ""


class _QueuePause(BaseModel):
    paused: bool


class _SceneRender(BaseModel):
    project_id: str = Field(description="Queue/project identifier")
    scene_index: int
    image_file: str = Field(default="", description="Personal image (library file) to animate, or empty for storyboard card")
    prompt: str = ""
    title: str = ""
    motion: str = ""
    seconds: float = 5.0
    fps: int = 24
    width: int = 1280
    height: int = 720
    resolution: str = "auto"
    aspect: str = ""
    mode: str = "auto"
    quality: str = "balanced"
    seed: int = 0
    engine: str = "auto"
    engine_options: dict = Field(default_factory=dict)


class _MontageTrack(BaseModel):
    path: str = ""
    kind: str = "music"
    volume: float = 1.0
    start_seconds: float = 0.0


class _MontageRequest(BaseModel):
    project_id: str
    clips: list[str] = Field(default_factory=list)
    audio_tracks: list[_MontageTrack] = Field(default_factory=list)
    subtitles: list[dict] = Field(default_factory=list)
    credits_text: str = ""
    transition_seconds: float = 0.0
    master_volume: float = 1.0
    fade_in: float = 0.0
    fade_out: float = 1.0
    width: int = 0
    height: int = 0
    fit: str = "pad"
    overlays: list[dict] = Field(default_factory=list)
    duck_music: bool = False
    hardware: bool = True
    quality_mode: str = "balanced"
    allow_stream_copy: bool = True


class _ModelConfirm(BaseModel):
    model_id: str
    confirmed: bool


def install_phase4_routes(app: FastAPI, store: Storage) -> None:
    def render_dir() -> Path:
        directory = store.home / "vyrola" / "renders"
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    @app.get("/api/vyrola/hardware")
    def hardware_detect() -> dict:
        """Magic Hardware Detection + Magic Smart RAM recommendation."""
        return run_diagnostics(store.home, settings=store.settings())

    @app.get("/api/vyrola/engines")
    def engines_auto(mode: str = "auto", force: bool = False) -> dict:
        """MAGIC ENGINE AUTO — single unified cached registry + hardware detection."""
        report = run_diagnostics(store.home, settings=store.settings())
        profile = machine_profile(report)
        snap = detect_video_engines(force=force)
        selection = select_video_engine(profile, statuses_list=snap, mode=mode)
        selection["detect"] = {"video_engines": snap,
                               "ai_generation": engine_matrix.matrix()}
        return selection

    @app.get("/api/vyrola/engines/{engine_name}/job/{job_id}")
    def engine_job_status(engine_name: str, job_id: str) -> dict:
        from mmv.vyrola.video_engines import get_engine
        eng = get_engine(engine_name)
        if not eng:
            raise ValueError(f"Unknown engine: {engine_name}")
        return eng.progress(job_id)

    @app.post("/api/vyrola/engines/{engine_name}/stop/{job_id}")
    def engine_job_stop(engine_name: str, job_id: str) -> dict:
        from mmv.vyrola.video_engines import get_engine
        from mmv.nexora import resources as nx_res
        eng = get_engine(engine_name)
        if not eng:
            raise ValueError(f"Unknown engine: {engine_name}")
        stopped = eng.stop(job_id)
        if stopped:
            nx_res.release_heavy_engine(eng.name)
        return {"ok": stopped, "engine": eng.name, "job_id": job_id}

    @app.post("/api/vyrola/benchmark")
    def benchmark_run(value: _BenchmarkRequest) -> dict:
        """MAGIC BENCHMARK — a real render with measured numbers only."""
        image = image_direct.image_path(store.home, value.image_file) if (value.image_file or "").strip() else None
        return vy_benchmark.run_benchmark(
            store.home, image, seconds=value.seconds, engine_name=value.engine,
            width=value.width, height=value.height, fps=value.fps,
            prompt=value.prompt, mode=value.mode,
        )

    @app.get("/api/vyrola/images")
    def images_list() -> dict:
        return {"images": image_direct.list_images(store.home),
                "accepted": sorted(image_direct.ACCEPTED)}

    @app.post("/api/vyrola/images")
    async def images_add(files: list[UploadFile] = File(default=[])) -> dict:
        """Magic Image Direct — multi-import originals (never regenerated)."""
        if not files:
            raise ValueError("No image received")
        added = []
        for upload in files:
            content = await upload.read()
            _safety_guard(upload.filename or "", stage="image_import")
            added.append(image_direct.add_image(store.home, upload.filename or "image.png", content))
        return {"added": added}

    @app.get("/api/vyrola/images/file/{filename:path}")
    def images_file(filename: str):
        path = image_direct.image_path(store.home, filename)
        if not path.is_file():
            raise ValueError("Image not found")
        return FileResponse(path)

    @app.delete("/api/vyrola/images/{filename}")
    def images_delete(filename: str) -> dict:
        return image_direct.delete_image(store.home, filename)

    @app.get("/api/vyrola/queue/{project_id}")
    def queue_view(project_id: str) -> dict:
        return render_queue.RenderQueue(store.home).view(identifier(project_id))

    @app.post("/api/vyrola/queue/{project_id}/sync")
    def queue_sync(project_id: str, value: _QueueSync) -> dict:
        pid = identifier(project_id)
        queue = render_queue.RenderQueue(store.home)
        queue.sync_scenes(pid, value.scenes)
        return queue.view(pid)

    @app.post("/api/vyrola/queue/{project_id}/mark")
    def queue_mark(project_id: str, value: _QueueMark) -> dict:
        pid = identifier(project_id)
        queue = render_queue.RenderQueue(store.home)
        queue.mark(pid, value.scene_index, value.state,
                   output=value.output, error=value.error)
        return queue.view(pid)

    @app.post("/api/vyrola/queue/{project_id}/retry-failed")
    def queue_retry(project_id: str) -> dict:
        pid = identifier(project_id)
        queue = render_queue.RenderQueue(store.home)
        queue.retry_failed(pid)
        return queue.view(pid)

    @app.post("/api/vyrola/queue/{project_id}/pause")
    def queue_pause(project_id: str, value: _QueuePause) -> dict:
        pid = identifier(project_id)
        queue = render_queue.RenderQueue(store.home)
        queue.set_paused(pid, value.paused)
        return queue.view(pid)

    @app.post("/api/vyrola/queue/{project_id}/start")
    def queue_start(project_id: str, value: dict | None = None) -> dict:
        """Start the real sequential background worker for pending scenes."""
        pid = identifier(project_id)
        body = value or {}
        queue = render_queue.RenderQueue(store.home)

        def _run_job(job: dict) -> dict:
            pl = dict(job.get("payload") or {})
            req = _SceneRender(
                project_id=pid,
                scene_index=int(job["scene_index"]),
                image_file=str(pl.get("image_file", "")),
                prompt=str(pl.get("prompt", "")),
                title=str(pl.get("title", f"Scène {job.get('scene_number', 1)}")),
                motion=str(pl.get("motion", "zoom_in")),
                seconds=float(pl.get("seconds", 4.0) or 4.0),
                fps=int(pl.get("fps", 24) or 24),
                width=int(pl.get("width", 1280) or 1280),
                height=int(pl.get("height", 720) or 720),
                resolution=str(pl.get("resolution", "auto") or "auto"),
                aspect=str(pl.get("aspect", "")),
                mode=str(pl.get("mode", "auto")),
                quality=str(pl.get("quality", "balanced")),
                seed=int(pl.get("seed", 0) or 0),
                engine=str(pl.get("engine", "auto")),
                engine_options=dict(pl.get("engine_options") or {}),
            )
            return scene_render(req)

        def _before_start(pending_jobs: list[dict]) -> None:
            # Batch pre-encode FastMetal prompts ONCE before rendering when >= 2 T2V scenes target fastmetal.
            fm_prompts: list[str] = []
            mode_hint = "auto"
            for j in pending_jobs:
                pl = dict(j.get("payload") or {})
                if (pl.get("image_file") or "").strip():
                    continue
                eng_name = str(pl.get("engine") or "auto").strip().lower()
                if eng_name == "auto":
                    from mmv.nexora import engine as nx_engine
                    from mmv.vyrola.video_engines import machine_profile, resolve_engine
                    _, eng_name = resolve_engine(
                        "auto",
                        profile=machine_profile(nx_engine._cached_hardware_summary()),
                        mode=str(pl.get("mode") or "auto"),
                        require_i2v=False,
                    )
                if eng_name == "fastmetal":
                    txt = str(pl.get("prompt") or pl.get("motion") or pl.get("title") or "").strip()
                    if txt:
                        fm_prompts.append(txt)
                        mode_hint = str(pl.get("mode") or mode_hint)
            if len(set(fm_prompts)) >= 2:
                from mmv.nexora import resources as nx_res
                from mmv.vyrola.video_engines import fastmetal as _fm, fastmetal_preencode
                st = _fm.FastMetalEngine().detect()
                if st.installed:
                    mp = nx_res.memory_pressure()
                    mkey = _fm.pick_model_for_ram(
                        nx_res.total_ram_gb(), available_models=st.models,
                        mode=mode_hint, pressure_level=str(mp.get("level") or "normal"),
                    )
                    fastmetal_preencode.preencode_prompts(fm_prompts, model_key=mkey, mode=mode_hint)

        started = queue.start_worker(
            pid, _run_job, before_start=_before_start,
            title=str(body.get("title") or pid),
            mode=str(body.get("mode") or "auto"),
        )
        view = queue.view(pid)
        view["started"] = started
        return view

    @app.post("/api/vyrola/engines/fastmetal/preencode")
    def fastmetal_preencode_route(value: dict) -> dict:
        """Batch pre-encode prompts into FastVideo's persistent prompt_embeds cache (1 UMT5 load)."""
        from mmv.vyrola.profiler import StageProfiler
        from mmv.vyrola.video_engines import fastmetal_preencode
        prompts = value.get("prompts") or []
        if not isinstance(prompts, list):
            raise ValueError("prompts must be a list of strings")
        prof = StageProfiler(
            store.home,
            project_id=str(value.get("project_id") or ""),
            kind="preencode",
            model_key=str(value.get("model_key") or "fastmetal"),
            meta={"prompt_count": len(prompts), "mode": str(value.get("mode") or "auto")},
        )
        with prof.span("prompt_encode", label="fastmetal_batch_preencode"):
            res = fastmetal_preencode.preencode_prompts(
                [str(p) for p in prompts],
                model_key=str(value.get("model_key") or ""),
                device=str(value.get("device") or ""),
                mode=str(value.get("mode") or "auto"),
            )
        saved = prof.save()
        if isinstance(res, dict):
            res.setdefault("profile_run_id", saved["run_id"])
            res.setdefault("stage_summary", saved["by_stage_s"])
        return res

    @app.get("/api/vyrola/engines/active-progress")
    def engines_active_progress_route() -> dict:
        """Real-time progress snapshot of the currently running local video engine (if any)."""
        from mmv.vyrola.video_engines import active_engine_progress
        return active_engine_progress()

    @app.post("/api/vyrola/engines/fastmetal/plan")
    def fastmetal_plan_route(value: dict | None = None) -> dict:
        """Preview the adaptive FastMetal execution plan for the current hardware & memory pressure."""
        from mmv.nexora import resources as nx_res
        from mmv.vyrola.video_engines import fastmetal as _fm
        from mmv.vyrola.video_engines.base import GenerationRequest
        body = value or {}
        ram = float(body.get("ram_gb") or nx_res.total_ram_gb() or 0.0)
        mp = nx_res.memory_pressure()
        pressure = str(body.get("pressure_level") or mp.get("level") or "normal")
        req = GenerationRequest(
            prompt=str(body.get("prompt") or "preview"),
            seconds=float(body.get("seconds") or 2.5),
            aspect=str(body.get("aspect") or "16:9"),
            resolution=str(body.get("resolution") or "auto"),
            mode=str(body.get("mode") or "auto"),
            quality=str(body.get("quality") or "balanced"),
            engine_options=dict(body.get("engine_options") or {}),
        )
        return _fm.plan_fastmetal_run(
            req, ram_gb=ram, available_models=_fm.find_local_models(),
            pressure_level=pressure,
            free_ram_pct=body.get("free_ram_pct", mp.get("free_ram_pct")),
            swap_used_mb=float(body.get("swap_used_mb", mp.get("swap_used_mb") or 0.0)),
            model_key=str(body.get("model_key") or ""),
        )

    @app.get("/api/vyrola/engines/fastmetal/cache")
    def fastmetal_cache_route() -> dict:
        """Read-only stats for ~/.cache/fastvideo/prompt_embeds/."""
        from mmv.vyrola.video_engines.fastmetal_preencode import inspect_prompt_cache
        return inspect_prompt_cache()

    @app.get("/api/vyrola/performance/profile")
    def performance_profile_route() -> dict:
        """Persistent per-machine measured performance profile (never fabricated)."""
        from mmv.vyrola.perf_profile import get_profile
        return get_profile(store.home)

    @app.post("/api/vyrola/queue/{project_id}/cancel")
    def queue_cancel(project_id: str, value: dict | None = None) -> dict:
        pid = identifier(project_id)
        queue = render_queue.RenderQueue(store.home)
        idx = (value or {}).get("scene_index")
        if idx is None:
            view = queue.stop_worker(pid, cancel_pending=True)
            stopped = 0
            try:
                from mmv.vyrola.video_engines.fastmetal import stop_all_active
                stopped = stop_all_active()
            except Exception:                                 # noqa: BLE001
                pass
            if isinstance(view, dict):
                view["stopped_engine_processes"] = stopped
            return view
        queue.cancel(pid, int(idx))
        return queue.view(pid)

    @app.post("/api/vyrola/queue/{project_id}/priority")
    def queue_priority(project_id: str, value: dict) -> dict:
        pid = identifier(project_id)
        queue = render_queue.RenderQueue(store.home)
        queue.set_priority(pid, int(value["scene_index"]), int(value.get("priority", 0)))
        return queue.view(pid)

    @app.post("/api/vyrola/queue/{project_id}/recover")
    def queue_recover(project_id: str) -> dict:
        pid = identifier(project_id)
        queue = render_queue.RenderQueue(store.home)
        queue.recover_interrupted(pid)
        return queue.view(pid)

    @app.post("/api/vyrola/scene/render")
    def scene_render(value: _SceneRender) -> dict:
        """Render one scene clip from a personal image (or an honest Pillow
        storyboard caption card when image_file is empty). REAL frames, honest
        label: camera animation (FFmpeg) unless a real AI engine produced it."""
        from mmv.vyrola.video_engines.ffmpeg_motion import render_storyboard_card
        from mmv.vyrola.video_engines import get_engine
        from mmv.vyrola.video_engines.base import GenerationRequest
        from mmv.nexora import resources as nx_res

        _safety_guard(value.motion, value.prompt, value.title, stage="motion_description")
        pid = identifier(value.project_id)
        if value.seconds <= 0 or value.seconds > 30:
            raise ValueError("Scene length must be between 0 and 30 seconds")

        requested_engine = (value.engine or "auto").strip().lower()
        force_lota_subprocess = requested_engine in ("fastmetal_lota", "fastmetal_subprocess")
        if force_lota_subprocess:
            requested_engine = "fastmetal"
        has_image = bool((value.image_file or "").strip())
        if requested_engine in ("", "auto", "magic", "magic_auto", "universal", "vyrola_universal"):
            from mmv.vyrola.video_engines import resolve_engine
            from mmv.nexora import engine as nx_engine
            prof = nx_engine._cached_hardware_summary()
            from mmv.vyrola.video_engines import machine_profile
            _, requested_engine = resolve_engine(
                "auto",
                profile=machine_profile(prof),
                mode=value.mode or "auto",
                require_i2v=has_image,
            )

        if requested_engine not in ("ffmpeg_motion", "ffmpeg"):
            eng = get_engine(requested_engine)
            if not eng:
                raise ValueError(f"Unknown video engine: {requested_engine}")
            st = eng.detect()
            if not st.installed:
                raise ValueError(
                    f"Le moteur '{requested_engine}' n'est pas installé ou prêt ({st.detail_fr or st.detail_en}). "
                    f"Choisissez 'auto' ou 'ffmpeg_motion' pour une animatique rapide."
                )
            lock = nx_res.one_heavy_engine_at_a_time(eng.name)
            if not lock["ok"]:
                raise ValueError(lock["message_fr"] or lock["message_en"])
            try:
                from mmv.vyrola.magic_image_engine import release_for_heavy_video
                release_for_heavy_video()
            except Exception:                                 # noqa: BLE001
                pass
            queue = render_queue.RenderQueue(store.home)
            try:
                queue.mark(pid, value.scene_index, "running")
            except ValueError:
                queue.sync_scenes(pid, [{"index": value.scene_index}], prune=False)
                queue.mark(pid, value.scene_index, "running")
            try:
                start_img = str(image_direct.resolve_image(store.home, value.image_file)) if has_image else ""
                out_path = render_dir() / f"{pid}-scene{value.scene_index:03d}.mp4"
                # Preserve `resolution="auto"` (or tag like "720p"/"480p") so FastMetal can adapt
                # native render dimensions to RAM & memory pressure instead of forcing 1280x704.
                req_res = (value.resolution or "auto").strip()
                if not req_res:
                    req_res = "auto"
                eff_opts = dict(value.engine_options or {})
                if force_lota_subprocess:
                    eff_opts["use_worker"] = False
                req = GenerationRequest(
                    prompt=value.prompt or value.motion or value.title or "cinematic scene",
                    start_image=start_img,
                    seconds=value.seconds,
                    resolution=req_res,
                    aspect=value.aspect,
                    width=value.width,
                    height=value.height,
                    mode=value.mode or "auto",
                    quality=value.quality or "balanced",
                    fps=value.fps,
                    seed=value.seed,
                    motion=value.motion,
                    output=str(out_path),
                    engine_options=eff_opts,
                )
                res = eng.generate(req)
                out_file = Path(res.outputs[0]) if res.outputs else None
                if not res.ok or not out_file or not out_file.is_file() or out_file.stat().st_size == 0:
                    err_msg = res.message_fr or res.message_en or f"{eng.name} n'a produit aucun fichier vidéo lisible."
                    queue.mark(pid, value.scene_index, "failed", error=err_msg)
                    raise ValueError(err_msg)
                payload = res.as_dict()
                payload["is_ai_video"] = True
                fname = out_file.name
                rel_out = f"vyrola/renders/{fname}"
                queue.mark(pid, value.scene_index, "done", output=rel_out)
                payload["output"] = str(out_file)
                payload["output_bytes"] = out_file.stat().st_size
                payload["relative_output"] = rel_out
                payload["preview_url"] = f"/api/vyrola/renders/{fname}"
                payload["download_url"] = f"/api/vyrola/renders/{fname}?download=true"
                # Record real performance metrics into the persistent machine profile.
                try:
                    from mmv.vyrola.perf_profile import record_measurement
                    record_measurement(store.home, eng.name, res.measured,
                                       resolution=res.resolution, mode=value.mode)
                except Exception:                             # noqa: BLE001
                    pass
                return payload
            finally:
                nx_res.release_heavy_engine(eng.name)
        used_card = False
        card_path: Path | None = None
        if (value.image_file or "").strip():
            image = image_direct.resolve_image(store.home, value.image_file)
        else:
            card_path = render_dir() / f".{pid}-scene{value.scene_index:03d}-card.png"
            image = render_storyboard_card(
                value.title or f"Scène {value.scene_index + 1}",
                value.prompt or value.motion or "Storyboard",
                card_path, width=value.width, height=value.height,
                scene_number=value.scene_index + 1,
            )
            used_card = True
        queue = render_queue.RenderQueue(store.home)
        try:
            queue.mark(pid, value.scene_index, "running")
        except ValueError:
            queue.sync_scenes(pid, [{"index": value.scene_index}], prune=False)
            queue.mark(pid, value.scene_index, "running")
        try:
            data = FFmpegMotionEngine().render_clip(
                image, render_dir() / f"{pid}-scene{value.scene_index:03d}.mp4",
                seconds=value.seconds,
                motion=motion_from_description(value.motion),
                fps=value.fps, width=value.width, height=value.height)
        except ValueError as exc:
            queue.mark(pid, value.scene_index, "failed", error=str(exc))
            raise
        finally:
            if card_path is not None:
                card_path.unlink(missing_ok=True)
        out_file = Path(data["output"])
        if not out_file.is_file() or out_file.stat().st_size == 0:
            queue.mark(pid, value.scene_index, "failed", error="FFmpeg n'a produit aucun fichier lisible.")
            raise ValueError("FFmpeg render succeeded without producing a readable output file")
        fname = out_file.name
        rel_out = f"vyrola/renders/{fname}"
        queue.mark(pid, value.scene_index, "done", output=rel_out)
        data["engine"] = "ffmpeg_motion"
        data["output_bytes"] = out_file.stat().st_size
        data["relative_output"] = rel_out
        data["preview_url"] = f"/api/vyrola/renders/{fname}"
        data["download_url"] = f"/api/vyrola/renders/{fname}?download=true"
        data["is_ai_video"] = False
        if used_card:
            data["motion_kind"] = "storyboard_card"
            warn_en = ("Animated storyboard caption card (FFmpeg, NOT AI video). "
                       "Import a still image or install an AI video engine for generated footage.")
            warn_fr = ("Carte storyboard animée (FFmpeg, PAS une vidéo IA). "
                       "Importez une image ou installez un moteur vidéo IA pour de vraies séquences.")
        else:
            warn_en = ("Camera animation on a still image — real movement generation "
                       "(walk, gestures) requires an installed AI video engine (FastWan / FastMetal / WanGP / Phosphene).")
            warn_fr = ("Animation caméra sur une image fixe — la génération de mouvement réel "
                       "(marche, gestes) nécessite un moteur vidéo IA installé (FastWan / FastMetal / WanGP / Phosphene).")
        return {**data, "camera_animation_warning_en": warn_en,
                "camera_animation_warning_fr": warn_fr}

    app.state.vyrola_scene_render = scene_render

    @app.post("/api/vyrola/montage")
    def montage_assemble(value: _MontageRequest) -> dict:
        """Magic Montage — real FFmpeg assembly with multi-track audio mixing."""
        pid = identifier(value.project_id)
        sub_texts = [str(line.get("text", "")) for line in (value.subtitles or [])]
        _safety_guard(value.credits_text, *sub_texts, stage="export")
        clips = [inside(store.home, clip) for clip in value.clips]
        tracks = []
        for track in value.audio_tracks:
            path = track.path
            if path:
                path = str(inside(store.home, track.path))
            tracks.append({"path": path, "kind": track.kind,
                           "volume": track.volume, "start_seconds": track.start_seconds})
        subtitles = None
        if value.subtitles:
            subtitles = render_dir() / f"{pid}-subtitles.srt"
            vy_montage.write_srt(subtitles, value.subtitles)
        target = store.home / "vyrola" / "exports" / f"{pid}-montage.mp4"
        target.parent.mkdir(parents=True, exist_ok=True)
        result = vy_montage.assemble(
            [str(clip) for clip in clips], target, audio_tracks=tracks,
            subtitles=subtitles, credits_text=value.credits_text,
            transition_seconds=value.transition_seconds,
            master_volume=value.master_volume,
            fade_in=value.fade_in, fade_out=value.fade_out,
            width=value.width, height=value.height, fit=value.fit,
            allow_stream_copy=bool(value.allow_stream_copy),
            duck_music=bool(value.duck_music),
            hardware=bool(value.hardware),
            quality_mode=str(value.quality_mode or "balanced"))
        if value.overlays:
            from mmv.vyrola import brand_text as _bt
            safe_overlays = []
            for ov in value.overlays:
                raw_p = str(ov.get("path") or "").strip()
                if raw_p:
                    safe_overlays.append({
                        "path": str(inside(store.home, raw_p)),
                        "start": float(ov.get("start", 0.0) or 0.0),
                        "end": ov.get("end"),
                    })
            if safe_overlays:
                ov_out = target.with_name(f"{pid}-montage-ov.mp4")
                _bt.apply_overlays_ffmpeg(result["output"], safe_overlays, ov_out)
                ov_out.replace(Path(result["output"]))
                result["overlays_applied"] = len(safe_overlays)
        name = Path(result["output"]).name
        result["output"] = name
        result["path"] = f"vyrola/exports/{name}"
        result["download_url"] = f"/api/vyrola/exports/{name}?download=true"
        if subtitles and subtitles.is_file():
            import shutil as _shutil
            exp_srt = store.home / "vyrola" / "exports" / f"{pid}-subtitles.srt"
            _shutil.copy2(subtitles, exp_srt)
            result["subtitles_file"] = exp_srt.name
            result["subtitles_url"] = f"/api/vyrola/exports/{exp_srt.name}?download=true"
        return result

    @app.get("/api/vyrola/image-gen/status")
    def image_gen_status() -> dict:
        from mmv.vyrola import image_gen
        return image_gen.detect_image_engines()

    @app.post("/api/vyrola/image-gen/generate")
    def image_gen_run(value: dict) -> dict:
        from mmv.vyrola import image_gen, magic_image_engine
        prompt = str(value.get("prompt") or "")
        _safety_guard(prompt, stage="image_prompt")
        out_name = identifier(str(value.get("name") or f"img-{int(time.time())}")) + ".png"
        out_path = store.home / "vyrola" / "images" / out_name
        ref_file = str(value.get("reference_image") or "").strip()
        refs: list[str] = []
        if ref_file:
            refs.append(str(image_direct.resolve_image(store.home, ref_file)))
        for extra_ref in (value.get("reference_images") or []):
            er = str(extra_ref or "").strip()
            if er:
                refs.append(str(image_direct.resolve_image(store.home, er)))
        model_id = str(value.get("model_id") or "flux2_klein_4b")
        is_draft = bool(value.get("draft", False))
        mode = "express" if is_draft else str(value.get("mode") or "auto")
        use_magic = bool(value.get("use_magic_engine", True))
        if use_magic and (image_gen.find_mflux_python() or value.get("force_magic_engine")):
            opts = dict(value.get("options") or {})
            if value.get("steps"):
                opts["steps"] = int(value["steps"])
            if value.get("low_ram"):
                opts["low_ram"] = True
            res = magic_image_engine.generate_optimized(
                prompt, out_path, home=store.home, mode=mode,
                aspect=str(value.get("aspect") or "16:9"),
                width=int(value.get("width") or 1024),
                height=int(value.get("height") or 576),
                model_id=model_id, seed=int(value.get("seed") or 42),
                reference_images=refs or None,
                continuity_strength=str(value.get("continuity_strength") or "edit"),
                allow_download=bool(value.get("allow_download", False)),
                options=opts,
            )
            res["used_magic_image_engine"] = True
        else:
            res = image_gen.generate_image(
                prompt, out_path,
                model_id=model_id,
                width=int(value.get("width") or 1024),
                height=int(value.get("height") or 576),
                steps=int(value["steps"]) if value.get("steps") else None,
                seed=int(value.get("seed") or 0),
                reference_image=refs[0] if refs else None,
                low_ram=bool(value.get("low_ram", False)),
                allow_download=bool(value.get("allow_download", False)),
            )
            res["used_magic_image_engine"] = False
        res["is_draft"] = is_draft
        if res.get("ok"):
            res["file"] = out_name
            res["url"] = f"/api/vyrola/images/file/{out_name}"
        return res

    @app.post("/api/vyrola/image-gen/validate")
    def image_gen_validate(value: dict) -> dict:
        from mmv.vyrola import image_gen
        fname = str(value.get("file") or "").strip()
        if not fname:
            raise ValueError("Image filename is required")
        path = image_direct.resolve_image(store.home, fname)
        return image_gen.validate_image_composition(path)

    @app.post("/api/vyrola/hybrid/plan")
    def hybrid_plan_route(value: dict) -> dict:
        from mmv.vyrola import hybrid_video
        return hybrid_video.plan_project_chain(
            list(value.get("scenes") or []),
            mode=str(value.get("mode") or "auto"),
        )

    @app.post("/api/vyrola/brand-text/check")
    def brand_text_check_route(value: dict) -> dict:
        from mmv.vyrola import brand_text as _bt
        text = str(value.get("text") or "")
        terms = list(value.get("terms") or []) or _bt.extract_protected_terms(text)
        return _bt.check_brand_accuracy(text, [str(t) for t in terms])

    @app.post("/api/vyrola/brand-text/overlay")
    def brand_text_overlay_route(value: dict) -> dict:
        from mmv.vyrola import brand_text as _bt
        title = str(value.get("title") or "")
        subtitle = str(value.get("subtitle") or "")
        brand = str(value.get("brand") or "")
        _safety_guard(title, subtitle, brand, stage="export")
        pid = identifier(str(value.get("project_id") or "overlay"))
        idx = int(value.get("scene_index") or 0)
        out = store.home / "vyrola" / "overlays" / f"{pid}-s{idx:03d}.png"
        _bt.render_text_overlay(
            out,
            width=int(value.get("width") or 1080),
            height=int(value.get("height") or 1920),
            brand=brand, title=title, subtitle=subtitle,
            price=str(value.get("price") or ""),
            cta=str(value.get("cta") or ""),
            position=str(value.get("position") or "bottom"),
        )
        return {"ok": True, "path": f"vyrola/overlays/{out.name}", "bytes": out.stat().st_size}

    @app.post("/api/vyrola/demo/sitevoryx")
    def demo_sitevoryx_route(value: dict | None = None) -> dict:
        from mmv.vyrola.demo_sitevoryx import build_sitevoryx_demo
        body = value or {}
        return build_sitevoryx_demo(
            store.home,
            aspect=str(body.get("aspect") or "9:16"),
            render_clips=bool(body.get("render_clips", False)),
        )

    @app.get("/api/vyrola/renders/{filename}")
    def renders_file(filename: str, download: bool = False):
        if Path(filename).name != filename:
            raise ValueError("Invalid render filename")
        path = inside(render_dir(), filename)
        if not path.is_file():
            raise ValueError("Rendered clip not found")
        if download:
            return FileResponse(path, media_type="video/mp4", filename=path.name)
        return FileResponse(path, media_type="video/mp4")

    @app.get("/api/vyrola/exports/{filename}")
    def exports_file(filename: str, download: bool = False):
        if Path(filename).name != filename:
            raise ValueError("Invalid export filename")
        primary = store.home / "vyrola" / "exports"
        fallback = store.home / "exports"
        primary.mkdir(parents=True, exist_ok=True)
        path = inside(primary, filename)
        if not path.is_file() and fallback.is_dir():
            alt = inside(fallback, filename)
            if alt.is_file():
                path = alt
        if not path.is_file():
            raise ValueError("Montage not found")
        media = "application/x-subrip" if path.suffix.lower() == ".srt" else "video/mp4"
        if download:
            return FileResponse(path, media_type=media, filename=path.name)
        return FileResponse(path, media_type=media)

    @app.get("/api/vyrola/upscale/info")
    def upscale_info() -> dict:
        from mmv.vyrola import upscale
        return upscale.export_matrix()

    @app.get("/api/vyrola/export/encoders")
    def export_encoders() -> dict:
        from mmv.vyrola import export as vy_export
        return vy_export.detect_hardware_encoders()

    @app.post("/api/vyrola/export/batch")
    def export_batch(value: dict) -> dict:
        from mmv.vyrola import upscale
        source_rel = str(value.get("source", ""))
        _safety_guard(source_rel, stage="export")
        attested = bool(value.get("attested", False))
        dry_run = bool(value.get("dry_run", False))
        if not attested and not dry_run:
            raise ValueError("Confirmez avoir regardé la vidéo avant l'export groupé.")
        src = inside(store.home, source_rel)
        wm_cfg = None
        if isinstance(value.get("watermark"), dict) and value["watermark"].get("enabled"):
            wm_cfg = dict(value["watermark"])
            lf = str(wm_cfg.pop("logo_file", "") or "").strip()
            if lf:
                wm_cfg["logo_path"] = str(image_direct.resolve_image(store.home, lf))
            elif wm_cfg.get("logo_path"):
                wm_cfg["logo_path"] = str(inside(store.home, str(wm_cfg["logo_path"])))
            _safety_guard(str(wm_cfg.get("text") or ""), stage="export")
        return upscale.batch_export(
            src, store.home / "vyrola" / "exports",
            list(value.get("specs") or []),
            fast_preset=bool(value.get("fast_preset", False)),
            single_pass=bool(value.get("single_pass", True)),
            hardware=bool(value.get("hardware", True)),
            quality_mode=str(value.get("quality_mode", "balanced")),
            watermark_config=wm_cfg,
            dry_run=dry_run,
        )

    @app.post("/api/vyrola/publish-copy")
    def publish_copy_route(value: dict) -> dict:
        """Editorial publish copy (title, hook, description, hashtags) — never forced #VYROLA."""
        from mmv.vyrola import publish_copy
        base_lang = str(value.get("language") or "fr")
        desc_lang = str(value.get("description_language") or base_lang)
        tag_lang = str(value.get("hashtag_language") or base_lang)
        res = publish_copy.generate_publish_copy(
            brief=str(value.get("brief") or ""),
            title=str(value.get("title") or ""),
            platform=str(value.get("platform") or "youtube"),
            language=base_lang,
            description_language=desc_lang,
            hashtag_language=tag_lang,
            tone=str(value.get("tone") or "editorial"),
            use_ollama=bool(value.get("use_ollama", True)),
            ollama_model=value.get("ollama_model") or None,
            home=store.home,
            project_id=str(value.get("project_id") or "") or None,
            force_regenerate=bool(value.get("force_regenerate", False)),
        )
        if tag_lang and tag_lang.lower()[:2] != desc_lang.lower()[:2]:
            tag_res = publish_copy.generate_publish_copy(
                brief=str(value.get("brief") or ""),
                title=str(value.get("title") or ""),
                platform=str(value.get("platform") or "youtube"),
                language=tag_lang,
                tone=str(value.get("tone") or "editorial"),
                use_ollama=bool(value.get("use_ollama", True)),
                ollama_model=value.get("ollama_model") or None,
            )
            res["hashtags"] = tag_res.get("hashtags") or res.get("hashtags") or []
            res["hashtag_language"] = tag_lang
        res["description_language"] = desc_lang
        return res

    @app.post("/api/vyrola/watermark/schedule")
    def watermark_schedule_route(value: dict | None = None) -> dict:
        """Preview watermark placement schedule across a clip duration."""
        from mmv.vyrola import watermark as wm_mod
        body = value or {}
        return {
            "modes": list(wm_mod.WATERMARK_MODES),
            "positions": list(wm_mod.POSITIONS),
            "schedule": wm_mod.build_schedule(
                str(body.get("mode") or "fixed"),
                position=str(body.get("position") or "bottom_right"),
                duration=float(body.get("duration") or 10.0),
                interval_s=float(body.get("interval_s") or 3.0),
                seed=int(body.get("seed") or 42),
            ),
        }

    @app.post("/api/vyrola/watermark/apply")
    def watermark_apply_route(value: dict) -> dict:
        """Apply a watermark directly to an existing exported or rendered video."""
        from mmv.vyrola import watermark as wm_mod
        src = inside(store.home, str(value.get("source") or ""))
        cfg = dict(value.get("watermark") or value)
        cfg["enabled"] = True
        lf = str(cfg.pop("logo_file", "") or "").strip()
        if lf:
            cfg["logo_path"] = str(image_direct.resolve_image(store.home, lf))
        elif cfg.get("logo_path"):
            cfg["logo_path"] = str(inside(store.home, str(cfg["logo_path"])))
        _safety_guard(str(cfg.get("text") or ""), stage="export")
        out_dir = store.home / "vyrola" / "exports"
        out_dir.mkdir(parents=True, exist_ok=True)
        dst = out_dir / f"{src.stem}-wm-{int(time.time())}.mp4"
        res = wm_mod.apply_watermark(src, dst, cfg, ffmpeg=_ffmpeg_exe())
        res["output"] = dst.name
        res["relative_output"] = f"vyrola/exports/{dst.name}"
        res["download_url"] = f"/api/vyrola/exports/{dst.name}?download=true"
        return res

    @app.post("/api/vyrola/viral/upload")
    async def viral_upload_route(file: UploadFile = File(...)) -> dict:
        """Upload a local reference video for structural pacing analysis (never scrapes URLs)."""
        raw_name = Path(file.filename or "reference.mp4").name
        ext = Path(raw_name).suffix.lower()
        if ext not in (".mp4", ".mov", ".m4v", ".webm", ".mkv"):
            raise ValueError("Format vidéo non supporté (utilisez MP4, MOV, M4V, WebM ou MKV).")
        ref_dir = store.home / "vyrola" / "viral-refs"
        ref_dir.mkdir(parents=True, exist_ok=True)
        stem = identifier(Path(raw_name).stem or "ref")
        fname = f"{stem}-{int(time.time())}{ext}"
        dest = ref_dir / fname
        total = 0
        limit = 500 * 1024 * 1024
        with dest.open("wb") as fh:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > limit:
                    fh.close()
                    dest.unlink(missing_ok=True)
                    raise ValueError("Fichier trop volumineux (limite 500 Mo).")
                fh.write(chunk)
        return {"file": fname, "path": f"vyrola/viral-refs/{fname}", "bytes": total}

    @app.post("/api/vyrola/viral/analyze")
    def viral_analyze_route(value: dict) -> dict:
        """Run FFmpeg structural analysis (cuts, pacing, silences, keyframes) on a local reference video."""
        from mmv.vyrola import viral_recreate
        rel = str(value.get("path") or value.get("file") or "").strip()
        if not rel:
            raise ValueError("Chemin de la vidéo de référence requis.")
        if "/" not in rel and "\\" not in rel:
            rel = f"vyrola/viral-refs/{rel}"
        src = inside(store.home, rel)
        run_id = identifier(f"an-{src.stem}-{int(time.time())}")
        kf_dir = store.home / "vyrola" / "viral-kf" / run_id
        analysis = viral_recreate.analyze_reference_video(
            src, keyframes_dir=kf_dir,
            scene_threshold=float(value.get("scene_threshold") or 0.30),
            max_keyframes=int(value.get("max_keyframes") or 8),
            ffmpeg=_ffmpeg_exe(),
        )
        analysis["analysis_id"] = run_id
        for kf in analysis.get("keyframes") or []:
            kf["url"] = f"/api/vyrola/viral/keyframes/{run_id}/{kf['file']}"
        write_json(store.home / "vyrola" / "viral-kf" / f"{run_id}.json", analysis)
        return analysis

    @app.get("/api/vyrola/viral/keyframes/{run_id}/{filename}")
    def viral_keyframe_file(run_id: str, filename: str):
        path = inside(store.home / "vyrola" / "viral-kf", f"{identifier(run_id)}/{Path(filename).name}")
        if not path.is_file():
            raise ValueError("Keyframe not found")
        return FileResponse(path, media_type="image/jpeg")

    @app.post("/api/vyrola/viral/recreate")
    def viral_recreate_route(value: dict) -> dict:
        """Build a 100% original storyboard matching only the analyzed pacing (rights_attested required)."""
        from mmv.vyrola import viral_recreate
        analysis = value.get("analysis")
        if not isinstance(analysis, dict):
            aid = str(value.get("analysis_id") or "").strip()
            if not aid:
                raise ValueError("analysis or analysis_id is required")
            analysis = read_json(store.home / "vyrola" / "viral-kf" / f"{identifier(aid)}.json")
        if not isinstance(analysis, dict):
            raise ValueError("Analyse de référence introuvable.")
        return viral_recreate.build_recreation_storyboard(
            analysis,
            original_topic=str(value.get("original_topic") or ""),
            title=str(value.get("title") or ""),
            language=str(value.get("language") or "fr"),
            project_type=str(value.get("project_type") or "short_film"),
            style_direction=str(value.get("style_direction") or "cinematic photography, clean natural lighting"),
            rights_attested=bool(value.get("rights_attested", False)),
        )

    @app.get("/api/vyrola/models")
    def models_list() -> dict:
        """Magic Model Manager — full disclosure BEFORE any download."""
        return models_registry.list_models(store.home)

    @app.get("/api/vyrola/install/plan")
    def install_plan() -> dict:
        """Magic Smart Install — hardware-tailored install plan (no auto-downloads)."""
        from mmv.vyrola import smart_install
        return smart_install.build_install_plan(store.home)

    @app.post("/api/vyrola/install/verify")
    def install_verify(value: dict) -> dict:
        from mmv.vyrola import smart_install
        target = inside(store.home, str(value.get("path", "")))
        return smart_install.verify_sha256(target, str(value.get("sha256", "")))

    @app.post("/api/vyrola/install/repair")
    def install_repair() -> dict:
        """Safe studio repair: refresh engine detection cache, remove 0-byte orphan renders,
        and inspect FastMetal checkpoints — NEVER deletes user models or originals."""
        from mmv.vyrola.video_engines import detect_all, invalidate_cache
        from mmv.vyrola.video_engines.fastmetal import scan_local_models
        invalidate_cache()
        rdir = render_dir()
        removed_orphans = 0
        for p in list(rdir.glob("*.mp4")):
            try:
                if p.is_file() and p.stat().st_size == 0:
                    p.unlink()
                    removed_orphans += 1
            except OSError:
                pass
        engines = detect_all(force=True)
        return {
            "ok": True,
            "removed_empty_renders": removed_orphans,
            "engines_refreshed": len(engines),
            "fastmetal_checkpoints": scan_local_models(),
            "message_fr": f"Réparation terminée : détection rafraîchie ({len(engines)} moteurs), {removed_orphans} fichier(s) vide(s) nettoyé(s). Vos modèles et originaux n'ont pas été modifiés.",
            "message_en": f"Repair complete: detection refreshed ({len(engines)} engines), {removed_orphans} empty render(s) cleaned. User models and originals untouched.",
        }

    @app.get("/api/vyrola/content/presets")
    def content_presets() -> dict:
        from mmv.vyrola import content_factory
        from mmv.vyrola.video_engines import CREATION_MODES
        return {"presets": content_factory.PRESETS, "modes": CREATION_MODES}

    @app.post("/api/vyrola/content/create")
    def content_create(value: dict) -> dict:
        from mmv.vyrola import content_factory
        return content_factory.create_content_package(
            store.home,
            title=str(value.get("title", "VYROLA")),
            description=str(value.get("description", "")),
            preset=str(value.get("preset", "tiktok")),
            mode=str(value.get("mode", "auto")),
            engine=str(value.get("engine", "fastmetal")),
            language=str(value.get("language", "fr")),
            duration_seconds=value.get("duration_seconds"),
            scene_seconds=value.get("scene_seconds"),
            style=str(value.get("style", "")),
            characters=str(value.get("characters", "")),
            decor=str(value.get("decor", "")),
            use_cache=bool(value.get("use_cache", True)),
        )

    @app.get("/api/vyrola/cache/stats")
    def cache_stats() -> dict:
        from mmv.vyrola.cache import MagicCache
        return MagicCache(store.home).stats()

    @app.post("/api/vyrola/cache/purge")
    def cache_purge(value: dict | None = None) -> dict:
        from mmv.vyrola.cache import MagicCache
        payload = value or {}
        return MagicCache(store.home).purge(
            kind=payload.get("kind") or None,
            max_age_seconds=payload.get("max_age_seconds"),
        )

    @app.post("/api/vyrola/models/confirm")
    def models_confirm(value: _ModelConfirm) -> dict:
        return models_registry.confirm_download(store.home, value.model_id, value.confirmed)


class _SimpleScenario(BaseModel):
    title: str = "Magic Create"
    description: str = ""
    project_type: str = "short_film"
    style_direction: str = "cinematic"
    duration_seconds: float = 30.0
    scene_seconds: float = 6.0
    singer_id: str = ""
    decor: str = ""
    characters: str = ""
    language: str = "fr"
    use_ollama: bool = False
    ollama_model: str = ""


def install_musicless_routes(app: FastAPI, store: Storage) -> None:
    @app.post("/api/vyrola/scenario/simple")
    def simple_scenario(value: _SimpleScenario) -> dict:
        """Universal creation WITHOUT music: cooking, comedy, short film, ad,
        social clip, documentary, travel, dialogue… Generates true non-musical
        prompts (no 'MUSIC VIDEO SCENE' or 'the singer performs' boilerplate)."""
        _safety_guard(value.description, value.title, value.decor, value.characters, stage="request")
        if not 5 <= value.duration_seconds <= 3600:
            raise ValueError("Duration must be between 5 and 3600 seconds")

        characters_text = value.characters.strip()
        if not characters_text and value.singer_id:
            library = SingerLibrary(store.home)
            try:
                singer = library.get(value.singer_id)
                characters_text = singer.get("name", "")
            except ValueError:
                pass
        client = None
        model = None
        if value.use_ollama:
            model = value.ollama_model or detect_ollama().get("suggested_model")
            if model:
                client = _OllamaClient()
        scenario = build_simple_scenario(
            title=value.title,
            description=value.description,
            project_type=value.project_type,
            style_direction=value.style_direction or "cinematic",
            duration_seconds=value.duration_seconds,
            scene_seconds=value.scene_seconds,
            decor=value.decor or value.project_type,
            characters=characters_text,
            language="en" if str(value.language).lower().startswith("en") else "fr",
            ollama_client=client,
            ollama_model=model,
        )
        identifier_value = f"scn-{int(time.time())}-{hashlib.sha1((value.title + value.description).encode()).hexdigest()[:6]}"
        directory = _vyrola_dir(store) / "scenarios"
        directory.mkdir(parents=True, exist_ok=True)
        write_json(directory / f"{identifier(identifier_value)}.json",
                   {"id": identifier_value, "scenario": scenario,
                    "music_required": False, "project_type": value.project_type,
                    "description": value.description, "created_at": time.time()})
        return {"id": identifier_value, "scenario": scenario, "music_required": False,
                "timing_note_en": "Scene pacing scripted from your duration (no music analysis).",
                "timing_note_fr": "Découpage scripté à partir de votre durée (sans analyse musicale)."}


# ------------------------------------------------- Phase 5 — Ultra Premium shell + NEXORA

def install_phase5_routes(app: FastAPI, store: Storage) -> None:
    web_root = Path(__file__).parent
    assets_root = Path(__file__).resolve().parents[1] / "assets" / "vyrola"

    @app.get("/nexora.css")
    def nexora_css():
        return FileResponse(web_root / "nexora.css", media_type="text/css")

    @app.get("/assets/vyrola/{filename}")
    def vyrola_asset(filename: str):
        path = inside(assets_root, filename)
        if not path.is_file():
            raise ValueError("Asset not found")
        return FileResponse(path)

    @app.get("/api/vyrola/voice")
    def voice_status():
        from mmv.vyrola import voice as voice_mod
        return voice_mod.detect()

    @app.get("/api/vyrola/nexora")
    def nexora_status():
        """NEXORA MAGIC ENGINE — one honest snapshot of every shared engine."""
        from mmv.nexora import aggregate_status, resource_report
        return {"engine": aggregate_status(), "resources": resource_report()}

    @app.post("/api/vyrola/voice/speak")
    async def voice_speak(request: Request, text: str = "", lang: str = "fr", voice: str = "", engine: str = ""):
        from mmv.vyrola import voice as voice_mod
        # Accept BOTH JSON body (home.js) and query params (legacy clients/tests).
        if not text:
            try:
                body = await request.json()
                if isinstance(body, dict):
                    text = str(body.get("text", "") or "")
                    lang = str(body.get("lang", lang) or lang)
                    voice = str(body.get("voice", voice) or voice)
                    engine = str(body.get("engine", engine) or engine)
            except Exception:
                pass
        _safety_guard(text, stage="request")
        if not text.strip():
            raise ValueError("No narration text")
        if len(text) > 5000:
            raise ValueError("Narration text too long (5000 chars max)")
        fname = f"narration-{int(time.time())}-{hashlib.sha1(text.encode()).hexdigest()[:6]}.wav"
        output = store.home / "vyrola" / "narration" / fname
        output.parent.mkdir(parents=True, exist_ok=True)
        res = voice_mod.synthesize(text, output, lang=lang, voice=voice, engine=engine)
        res["file"] = fname
        res["path"] = f"vyrola/narration/{fname}"
        res["url"] = f"/api/vyrola/narration/{fname}"
        res["download_url"] = f"/api/vyrola/narration/{fname}?download=true"
        return res

    @app.get("/api/vyrola/narration/{filename}")
    def narration_file(filename: str, download: bool = False):
        if Path(filename).name != filename:
            raise ValueError("Invalid narration filename")
        path = inside(store.home / "vyrola" / "narration", filename)
        if not path.is_file():
            raise ValueError("Narration audio not found")
        if download:
            return FileResponse(path, media_type="audio/wav", filename=path.name)
        return FileResponse(path, media_type="audio/wav")

    @app.post("/api/vyrola/voice/dialogue")
    def voice_dialogue(value: dict) -> dict:
        from mmv.vyrola import voice as voice_mod
        lines = list(value.get("lines") or [])
        if not lines:
            raise ValueError("No dialogue lines provided")
        for line in lines:
            _safety_guard(str(line.get("text", "")), stage="request")
        return voice_mod.synthesize_dialogue(
            lines, store.home / "vyrola" / "narration",
            prefix=identifier(str(value.get("project_id", "dlg"))),
            default_lang=str(value.get("lang", "fr")),
        )

    @app.get("/api/vyrola/lipsync/engines")
    def lipsync_engines() -> dict:
        from mmv.vyrola import voice as voice_mod
        return voice_mod.lip_sync_catalog()

    @app.get("/api/vyrola/characters")
    def characters_list() -> dict:
        from mmv.vyrola.characters import CharacterStore
        return {"characters": CharacterStore(store.home).list_characters(include_singers=True)}

    @app.post("/api/vyrola/characters")
    def characters_upsert(value: dict) -> dict:
        from mmv.vyrola.characters import CharacterStore
        return CharacterStore(store.home).upsert_character(value)

    @app.delete("/api/vyrola/characters/{char_id}")
    def characters_delete(char_id: str) -> dict:
        from mmv.vyrola.characters import CharacterStore
        return CharacterStore(store.home).delete_character(char_id)

    @app.get("/api/vyrola/sets")
    def sets_list() -> dict:
        from mmv.vyrola.characters import CharacterStore
        return {"sets": CharacterStore(store.home).list_sets()}

    @app.post("/api/vyrola/sets")
    def sets_upsert(value: dict) -> dict:
        from mmv.vyrola.characters import CharacterStore
        return CharacterStore(store.home).upsert_set(value)

    @app.delete("/api/vyrola/sets/{set_id}")
    def sets_delete(set_id: str) -> dict:
        from mmv.vyrola.characters import CharacterStore
        return CharacterStore(store.home).delete_set(set_id)

    # -- Magic Timeline (optional collapsible pro multi-track editor) ----------
    @app.get("/api/vyrola/timeline/{project_id}")
    def timeline_get(project_id: str) -> dict:
        from mmv.vyrola.timeline import TimelineStore
        return TimelineStore(store.home).get(project_id)

    @app.post("/api/vyrola/timeline/{project_id}/item")
    def timeline_add_item(project_id: str, value: dict) -> dict:
        from mmv.vyrola.timeline import TimelineStore
        return TimelineStore(store.home).add_item(project_id, str(value.get("track_id", "video")), value)

    @app.post("/api/vyrola/timeline/{project_id}/move")
    def timeline_move(project_id: str, value: dict) -> dict:
        from mmv.vyrola.timeline import TimelineStore
        return TimelineStore(store.home).move_item(
            project_id, str(value["item_id"]), float(value["new_start"]),
            target_track=value.get("target_track") or None)

    @app.post("/api/vyrola/timeline/{project_id}/resize")
    def timeline_resize(project_id: str, value: dict) -> dict:
        from mmv.vyrola.timeline import TimelineStore
        return TimelineStore(store.home).resize_item(project_id, str(value["item_id"]), float(value["new_duration"]))

    @app.post("/api/vyrola/timeline/{project_id}/cut")
    def timeline_cut(project_id: str, value: dict) -> dict:
        from mmv.vyrola.timeline import TimelineStore
        return TimelineStore(store.home).cut_item(project_id, str(value["item_id"]), float(value["split_at"]))

    @app.delete("/api/vyrola/timeline/{project_id}/item/{item_id}")
    def timeline_delete(project_id: str, item_id: str) -> dict:
        from mmv.vyrola.timeline import TimelineStore
        return TimelineStore(store.home).delete_item(project_id, item_id)

    @app.post("/api/vyrola/timeline/{project_id}/transition")
    def timeline_transition(project_id: str, value: dict) -> dict:
        from mmv.vyrola.timeline import TimelineStore
        return TimelineStore(store.home).set_transition(
            project_id, str(value["item_id"]), str(value.get("transition", "fade")),
            float(value.get("seconds", 0.25)))

    @app.post("/api/vyrola/timeline/{project_id}/lock")
    def timeline_lock(project_id: str, value: dict) -> dict:
        from mmv.vyrola.timeline import TimelineStore
        return TimelineStore(store.home).set_lock(
            project_id, track_id=value.get("track_id"), item_id=value.get("item_id"),
            locked=bool(value.get("locked", True)))

    @app.post("/api/vyrola/timeline/{project_id}/undo")
    def timeline_undo(project_id: str) -> dict:
        from mmv.vyrola.timeline import TimelineStore
        return TimelineStore(store.home).undo(project_id)

    @app.post("/api/vyrola/timeline/{project_id}/redo")
    def timeline_redo(project_id: str) -> dict:
        from mmv.vyrola.timeline import TimelineStore
        return TimelineStore(store.home).redo(project_id)

    @app.get("/api/vyrola/timeline/{project_id}/compile")
    def timeline_compile(project_id: str) -> dict:
        from mmv.vyrola.timeline import TimelineStore
        return TimelineStore(store.home).to_montage_payload(project_id)

    # -- Magic Cinema Factory (lazy-loaded long-form projects) -----------------
    @app.get("/api/vyrola/cinema")
    def cinema_list() -> dict:
        from mmv.vyrola.cinema import CinemaStore
        return {"films": CinemaStore(store.home).list_films()}

    @app.post("/api/vyrola/cinema")
    def cinema_create(value: dict) -> dict:
        from mmv.vyrola.cinema import CinemaStore
        return CinemaStore(store.home).create_film(
            title=str(value.get("title", "Film VYROLA")),
            logline=str(value.get("logline", "")),
            credits=str(value.get("credits", "")),
            character_ids=value.get("character_ids"),
            chapters=value.get("chapters"),
        )

    @app.get("/api/vyrola/cinema/{film_id}")
    def cinema_manifest(film_id: str) -> dict:
        from mmv.vyrola.cinema import CinemaStore
        return CinemaStore(store.home).get_manifest(film_id)

    @app.get("/api/vyrola/cinema/{film_id}/resume")
    def cinema_resume(film_id: str) -> dict:
        from mmv.vyrola.cinema import CinemaStore
        return CinemaStore(store.home).resume_plan(film_id)

    @app.post("/api/vyrola/cinema/{film_id}/scene")
    def cinema_save_scene(film_id: str, value: dict) -> dict:
        from mmv.vyrola.cinema import CinemaStore
        return CinemaStore(store.home).save_scene(
            film_id, value,
            chapter_id=str(value.get("chapter_id", "ch-1")),
            sequence_id=str(value.get("sequence_id", "seq-1")),
        )

    @app.get("/api/vyrola/cinema/{film_id}/scene/{scene_id}")
    def cinema_get_scene(film_id: str, scene_id: str) -> dict:
        from mmv.vyrola.cinema import CinemaStore
        return CinemaStore(store.home).get_scene(film_id, scene_id)

    @app.post("/api/vyrola/cinema/{film_id}/scene/{scene_id}/state")
    def cinema_scene_state(film_id: str, scene_id: str, value: dict) -> dict:
        from mmv.vyrola.cinema import CinemaStore
        return CinemaStore(store.home).set_scene_state(
            film_id, scene_id, str(value.get("state", "validated")),
            output=str(value.get("output", "")),
        )

    # -- Phase 2: MAGIC IMAGE ENGINE -------------------------------------------
    _parallel_lock = threading.RLock()
    _parallel_threads: dict[str, threading.Thread] = {}

    def _ref_with_url(entry: dict) -> dict:
        rec = dict(entry)
        if rec.get("image_path") and Path(str(rec["image_path"])).is_file():
            rec["image_url"] = f"/api/vyrola/references/asset/{rec['id']}"
        else:
            rec["image_url"] = ""
        return rec

    @app.get("/api/vyrola/image-engine/status")
    def image_engine_status() -> dict:
        from mmv.vyrola.export import detect_hardware_encoders
        from mmv.vyrola.image_gen import detect_image_engines, inspect_mflux_flags
        from mmv.vyrola.magic_image_engine import detect_sd_cpp, get_persistent_client
        info = detect_image_engines()
        mf_entry = next((e for e in (info.get("engines") or []) if e.get("id") == "mflux" or e.get("name") == "mflux"), {}) or {}
        binaries = mf_entry.get("binaries") or {}
        mflux_bin = (
            mf_entry.get("binary")
            or mf_entry.get("path")
            or binaries.get("mflux-generate-flux2")
            or next((v for v in binaries.values() if v), "")
        )
        return {
            "engines": info,
            "mflux_python": info.get("mflux_python", ""),
            "mflux_flags": inspect_mflux_flags(mflux_bin) if mflux_bin else {},
            "worker": get_persistent_client().status(),
            "sd_cpp": detect_sd_cpp(),
            "hardware_encoders": detect_hardware_encoders(),
        }

    @app.post("/api/vyrola/image-engine/plan")
    def image_engine_plan(value: dict) -> dict:
        from mmv.vyrola.magic_image_engine import plan_image_run
        return plan_image_run(
            mode=str(value.get("mode", "auto")),
            aspect=str(value.get("aspect", "16:9")),
            width=int(value.get("width") or 0),
            height=int(value.get("height") or 0),
            model_id=str(value.get("model_id", "flux2_klein_4b")),
            has_reference=bool(value.get("has_reference", False)),
            continuity_strength=str(value.get("continuity_strength", "edit")),
            ram_gb=float(value.get("ram_gb") or 16.0),
            vram_gb=float(value.get("vram_gb") or 0.0),
            pressure_level=str(value.get("pressure_level", "normal")),
            chip_gen=str(value.get("chip_gen", "")),
            options=dict(value.get("options") or {}),
        )

    @app.post("/api/vyrola/image-engine/preencode")
    def image_engine_preencode(value: dict) -> dict:
        from mmv.vyrola.magic_image_engine import preencode_prompts
        prompts = value.get("prompts") or []
        if not isinstance(prompts, list):
            raise HTTPException(status_code=400, detail="prompts must be a list of strings")
        return preencode_prompts(
            [str(p) for p in prompts],
            home=store.home,
            mode=str(value.get("mode") or "auto"),
            model_id=str(value.get("model_id") or "flux2_klein_4b"),
            options=dict(value.get("options") or {}),
            allow_download=bool(value.get("allow_download", False)),
        )

    @app.post("/api/vyrola/image-engine/refine")
    def image_engine_refine(value: dict) -> dict:
        """Regenerate an approved draft image at full native PREMIUM/CINEMA quality."""
        from mmv.vyrola.magic_image_engine import generate_optimized
        prompt = str(value.get("prompt") or "").strip()
        if not prompt:
            raise HTTPException(status_code=400, detail="prompt is required")
        _safety_guard(prompt, stage="image_prompt")
        target_mode = str(value.get("mode") or "premium").strip().lower()
        if target_mode not in ("premium", "cinema"):
            target_mode = "premium"
        out_name = identifier(str(value.get("name") or f"refine-{int(time.time())}")) + ".png"
        out_path = store.home / "vyrola" / "images" / out_name
        refs: list[str] = []
        for rf in ([value.get("reference_image")] if value.get("reference_image") else []) + list(value.get("reference_images") or []):
            r = str(rf or "").strip()
            if r:
                refs.append(str(image_direct.resolve_image(store.home, r)))
        res = generate_optimized(
            prompt, out_path, home=store.home, mode=target_mode,
            aspect=str(value.get("aspect") or "16:9"),
            width=int(value.get("width") or 1024),
            height=int(value.get("height") or 576),
            model_id=str(value.get("model_id") or "flux2_klein_4b"),
            seed=int(value.get("seed") or 42),
            reference_images=refs or None,
            allow_download=bool(value.get("allow_download", False)),
            options=dict(value.get("options") or {}),
        )
        res["refined"] = True
        res["mode"] = target_mode
        if res.get("ok"):
            res["file"] = out_name
            res["url"] = f"/api/vyrola/images/file/{out_name}"
        return res

    @app.post("/api/vyrola/image-engine/release")
    def image_engine_release() -> dict:
        from mmv.vyrola.magic_image_engine import release_for_heavy_video
        return {"ok": True, "released": bool(release_for_heavy_video())}

    # -- Phase 3: MAGIC PARALLEL RENDER ENGINE & strict stream-copy check ------
    @app.post("/api/vyrola/parallel/{project_id}/plan")
    def parallel_plan(project_id: str, value: dict) -> dict:
        from mmv.vyrola.parallel_engine import ParallelRenderEngine, summarize_dag
        eng = ParallelRenderEngine(store.home)
        dag = eng.create_or_resume(
            project_id,
            list(value.get("scenes") or []),
            needs_images=bool(value.get("needs_images", True)),
            needs_video=bool(value.get("needs_video", True)),
            needs_voice=bool(value.get("needs_voice", False)),
            needs_qa=bool(value.get("needs_qa", True)),
            include_final_assembly=bool(value.get("include_final_assembly", True)),
            mode=str(value.get("mode", "auto")),
            aspect=str(value.get("aspect", "16:9")),
        )
        return {"summary": summarize_dag(dag), "dag": dag}

    @app.post("/api/vyrola/parallel/{project_id}/run")
    def parallel_run(project_id: str, value: dict | None = None) -> dict:
        """Execute a project's universal DAG in a background thread (5 s -> 1 h+)."""
        from mmv.nexora import engine as nx_engine, resources as nx_res
        from mmv.vyrola.live_production import LiveProductionStore
        from mmv.vyrola.magic_image_engine import generate_optimized, release_for_heavy_video
        from mmv.vyrola.parallel_engine import ParallelRenderEngine, compute_worker_budgets, summarize_dag
        from mmv.vyrola.video_engines import machine_profile, resolve_engine

        pid = identifier(project_id)
        body = value or {}
        with _parallel_lock:
            existing_t = _parallel_threads.get(pid)
            if existing_t and existing_t.is_alive():
                dag_now = ParallelRenderEngine(store.home).load(pid)
                return {"started": False, "already_running": True,
                        "summary": summarize_dag(dag_now) if dag_now else None}

        draft_mode = bool(body.get("draft_mode", False))
        mode = "express" if draft_mode else str(body.get("mode") or "auto")
        aspect = str(body.get("aspect") or "16:9")
        width = int(body.get("width") or 1280)
        height = int(body.get("height") or 720)
        fps = int(body.get("fps") or 24)
        engine_req = str(body.get("engine") or "auto").strip().lower()
        quality = str(body.get("quality") or "balanced")
        seed_base = int(body.get("seed") or 42)
        title = str(body.get("title") or pid)
        needs_images = bool(body.get("needs_images", False))
        needs_video = bool(body.get("needs_video", True))
        needs_qa = bool(body.get("needs_qa", False))
        include_final = bool(body.get("include_final_assembly", True))
        duck_music = bool(body.get("duck_music", False))
        hardware = bool(body.get("hardware", True))
        allow_download = bool(body.get("allow_download", False))
        credits_text = str(body.get("credits_text") or "")
        fit = str(body.get("fit") or "pad")
        raw_subtitles = list(body.get("subtitles") or [])
        raw_tracks = list(body.get("audio_tracks") or [])
        engine_options = dict(body.get("engine_options") or {})
        prep_seconds = max(0.0, float(body.get("prep_seconds") or 0.0))

        hw_sum = nx_engine._cached_hardware_summary()
        prof = machine_profile(hw_sum)
        mp = nx_res.memory_pressure()
        budgets = compute_worker_budgets(
            ram_gb=float(hw_sum.get("ram_gb") or nx_res.total_ram_gb() or 16.0),
            vram_gb=float((hw_sum.get("gpu") or {}).get("nvidia_vram_gb") or 0.0),
            gpu_count=int(body.get("gpu_count") or 1),
            pressure_level=str(mp.get("level") or "normal"),
            is_apple_silicon=bool((hw_sum.get("gpu") or {}).get("apple_silicon")),
        )

        dag_engine = ParallelRenderEngine(store.home)
        scenes_in = list(body.get("scenes") or [])
        force_i2v = bool(body.get("require_i2v", False))
        prio_req = str(body.get("priority") or engine_options.get("priority") or "balanced").strip().lower()
        if prio_req != "balanced":
            engine_options.setdefault("priority", prio_req)
        if scenes_in:
            norm_scenes: list[dict] = []
            first_sid = ""
            for i, sc in enumerate(scenes_in):
                s = dict(sc)
                s.setdefault("index", i)
                s.setdefault("scene_id", f"sc-{i + 1:03d}")
                if i == 0:
                    first_sid = str(s["scene_id"])
                elif needs_images and prio_req == "continuity" and first_sid and not s.get("image_file") and not s.get("reference_from_scene_id"):
                    s["reference_from_scene_id"] = first_sid
                s["seconds"] = float(s.get("seconds") or s.get("duration") or 4.0)
                has_img = bool(str(s.get("image_file") or "").strip()) or needs_images or force_i2v
                sc_eng = str(s.get("engine") or engine_req or "auto").strip().lower()
                if sc_eng in ("", "auto", "magic", "magic_auto", "universal", "vyrola_universal"):
                    _, sc_eng = resolve_engine("auto", profile=prof, mode=mode, require_i2v=has_img)
                s["engine"] = sc_eng
                norm_scenes.append(s)
            dag = dag_engine.create_or_resume(
                pid, norm_scenes,
                needs_images=needs_images, needs_video=needs_video, needs_voice=False,
                needs_qa=needs_qa, include_final_assembly=include_final,
                mode=mode, aspect=aspect,
            )
            scene_meta_by_id = {str(s["scene_id"]): s for s in norm_scenes}
        else:
            dag = dag_engine.load(pid)
            if not dag:
                raise HTTPException(status_code=400, detail="scenes list required when no saved DAG exists")
            scene_meta_by_id = {}

        # Pre-resolve optional audio tracks & subtitles safely
        safe_tracks: list[dict] = []
        for tr in raw_tracks:
            rp = str(tr.get("path") or "").strip()
            if rp:
                safe_tracks.append({
                    "path": str(inside(store.home, rp)),
                    "kind": str(tr.get("kind") or "music"),
                    "volume": float(tr.get("volume", 1.0)),
                    "start_seconds": float(tr.get("start_seconds", 0.0) or 0.0),
                })

        from mmv.vyrola.profiler import StageProfiler

        def _file_fingerprint(path: Path) -> dict:
            if not path.is_file():
                return {"exists": False, "bytes": 0, "sha256_12": "", "duration_s": 0.0, "width": 0, "height": 0}
            h = hashlib.sha256()
            with path.open("rb") as fh:
                for chunk in iter(lambda: fh.read(65536), b""):
                    h.update(chunk)
            dur_s, w_px, h_px = 0.0, 0, 0
            try:
                sig = vy_montage.probe_stream_signature(vy_montage._ffmpeg(), str(path))
                if sig.get("ok"):
                    dur_s = round(float(sig.get("duration") or 0.0), 3)
                    w_px = int(sig.get("width") or 0)
                    h_px = int(sig.get("height") or 0)
            except Exception:                                 # noqa: BLE001
                pass
            return {
                "exists": True, "bytes": path.stat().st_size,
                "sha256_12": h.hexdigest()[:12], "duration_s": dur_s,
                "width": w_px, "height": h_px,
            }

        live = LiveProductionStore(store.home)
        live.start(pid, project_id=pid, title=title, mode=mode,
                   total_scenes=int(dag.get("scene_count") or 0),
                   prep_seconds=prep_seconds)
        stage_prof = StageProfiler(
            store.home,
            project_id=pid,
            kind="production",
            model_key=str(engine_req or "auto"),
            meta={"mode": mode, "scene_count": int(dag.get("scene_count") or 0), "prep_seconds": round(prep_seconds, 2)},
        )
        if prep_seconds > 0:
            stage_prof.record("prompt_encode", prep_seconds, label="pre_dag_prep")
        released_mflux = {"done": False}
        release_lock = threading.Lock()
        chapter_count = len(dag.get("chapters") or [])
        final_export_dir = store.home / "vyrola" / "exports"
        final_export_dir.mkdir(parents=True, exist_ok=True)
        img_dir = store.home / "vyrola" / "images"
        img_dir.mkdir(parents=True, exist_ok=True)
        chap_dir = store.home / "vyrola" / "chapters" / pid
        chap_dir.mkdir(parents=True, exist_ok=True)

        def h_image(node: dict, deps: dict) -> dict:
            pl = node.get("payload") or {}
            sid = str(node.get("scene_id") or "sc")
            sidx = int(node.get("scene_index", 0))
            prompt = str(pl.get("prompt") or "").strip()
            if not prompt:
                return {"ok": False, "error": "Empty image prompt"}
            _safety_guard(prompt, stage="image_prompt")
            out_name = f"{pid}-{identifier(sid)}.png"
            out_path = img_dir / out_name
            refs: list[str] = []
            ref_dep = str(pl.get("reference_from_scene_id") or "").strip()
            if ref_dep and deps.get(f"image:{ref_dep}", {}).get("output_path"):
                refs.append(str(deps[f"image:{ref_dep}"]["output_path"]))
            for rf in ([pl.get("reference_image")] if pl.get("reference_image") else []) + list(pl.get("reference_images") or []):
                r = str(rf or "").strip()
                if r:
                    p = Path(r)
                    refs.append(str(p) if p.is_file() else str(image_direct.resolve_image(store.home, r)))
            t0 = time.perf_counter()
            with stage_prof.span("image_generate", label=f"image:{sid}", scene_index=sidx, ref_count=len(refs)):
                res = generate_optimized(
                    prompt, out_path, home=store.home,
                    mode=str(pl.get("mode") or mode), aspect=aspect,
                    width=int(body.get("image_width") or 1024),
                    height=int(body.get("image_height") or 576),
                    seed=int(pl.get("seed") or (seed_base + sidx * 17)),
                    reference_images=refs or None, allow_download=allow_download,
                )
            dt = time.perf_counter() - t0
            if not res.get("ok"):
                return {"ok": False, "error": str(res.get("error") or res.get("message_fr") or "Image generation failed")}
            live.update(pid, phase="images", stage="images", stage_sample_s=dt,
                        preview={"scene_id": sid, "kind": "image", "path": str(out_path),
                                 "url": f"/api/vyrola/images/file/{out_name}", "label": sid})
            return {"ok": True, "output_path": str(out_path), "file": out_name}

        def h_video(node: dict, deps: dict) -> dict:
            if node.get("resource") == "gpu":
                with release_lock:
                    if not released_mflux["done"]:
                        try:
                            release_for_heavy_video()
                        except Exception:                     # noqa: BLE001
                            pass
                        released_mflux["done"] = True
            pl = node.get("payload") or {}
            sid = str(node.get("scene_id") or "sc")
            sidx = int(node.get("scene_index", 0))
            meta = scene_meta_by_id.get(sid) or {}
            img_dep = deps.get(f"image:{sid}", {})
            img_file = str((img_dep.get("meta") or {}).get("file") or meta.get("image_file") or "")
            if not img_file and img_dep.get("output_path"):
                img_file = Path(str(img_dep["output_path"])).name
            req = _SceneRender(
                project_id=pid,
                scene_index=sidx,
                image_file=img_file,
                prompt=str(pl.get("prompt") or meta.get("action") or ""),
                title=str(meta.get("title") or meta.get("action") or f"Scène {sidx + 1}"),
                motion=str(pl.get("motion") or meta.get("camera") or "gentle drift"),
                seconds=max(0.5, min(30.0, float(pl.get("seconds") or 4.0))),
                fps=fps, width=width, height=height,
                resolution=str(body.get("resolution") or "auto"),
                aspect=aspect, mode=str(pl.get("mode") or mode),
                quality=quality, seed=seed_base + sidx * 17,
                engine=str(pl.get("engine") or engine_req or "auto"),
                engine_options=engine_options,
            )
            t0 = time.perf_counter()
            with stage_prof.span("video_render", label=f"video:{sid}", scene_index=sidx, engine=req.engine):
                res = app.state.vyrola_scene_render(req)
            dt = time.perf_counter() - t0
            meas = res.get("measured") if isinstance(res.get("measured"), dict) else {}
            st_map = meas.get("stage_timings") if isinstance(meas.get("stage_timings"), dict) else {}
            for sk, sv in st_map.items():
                if isinstance(sv, (int, float)) and sv > 0:
                    stage_prof.record(str(sk), float(sv), label=f"{sid}:{sk}")
            fp = _file_fingerprint(Path(str(res["output"])))
            live.update(pid, phase="videos", stage="videos", stage_sample_s=dt,
                        engine=str(res.get("engine") or ""), is_ai_video=bool(res.get("is_ai_video")),
                        preview={"scene_id": sid, "kind": "video",
                                 "path": str(res.get("relative_output") or res.get("output") or ""),
                                 "url": str(res.get("preview_url") or ""), "label": f"S{sidx + 1}",
                                 "sha256_12": fp["sha256_12"], "duration_s": fp["duration_s"], "bytes": fp["bytes"]})
            return {"ok": True, "output_path": str(res["output"]), "relative_output": res.get("relative_output", ""),
                    "preview_url": res.get("preview_url", ""), "is_ai_video": bool(res.get("is_ai_video")),
                    "engine": str(res.get("engine") or ""), "execution_mode": str(meas.get("execution_mode") or ""),
                    "sha256_12": fp["sha256_12"], "bytes": fp["bytes"], "duration_s": fp["duration_s"],
                    "width": fp["width"], "height": fp["height"]}

        def h_chapter(node: dict, deps: dict) -> dict:
            cid = str(node.get("chapter_id") or "ch-001")
            sids = list((node.get("payload") or {}).get("scene_ids") or [])
            clips = [str(deps[f"video:{s}"]["output_path"]) for s in sids if deps.get(f"video:{s}", {}).get("output_path")]
            if not clips:
                return {"ok": False, "error": f"No video clips for chapter {cid}"}
            if len(clips) == 1 and chapter_count == 1:
                return {"ok": True, "output_path": clips[0], "clips": clips}
            ch_out = chap_dir / f"{identifier(cid)}.mp4"
            with stage_prof.span("montage_video", label=f"chapter:{cid}", clip_count=len(clips)):
                res = vy_montage.assemble(
                    clips, ch_out, width=width, height=height, fps=fps, fit=fit,
                    allow_stream_copy=True, hardware=hardware, quality_mode=mode,
                )
            return {"ok": True, "output_path": str(ch_out), "stream_copied": bool(res.get("stream_copied")), "clips": clips}

        def h_assemble(node: dict, deps: dict) -> dict:
            cids = list((node.get("payload") or {}).get("chapters") or [])
            clips = [str(deps[f"chapter:{c}"]["output_path"]) for c in cids if deps.get(f"chapter:{c}", {}).get("output_path")]
            if not clips:
                return {"ok": False, "error": "No chapter clips to assemble"}
            sub_path = None
            if raw_subtitles:
                rdir = store.home / "vyrola" / "renders"
                rdir.mkdir(parents=True, exist_ok=True)
                sub_path = rdir / f"{pid}-subtitles.srt"
                vy_montage.write_srt(sub_path, raw_subtitles)
            out_mp4 = final_export_dir / f"{pid}-montage.mp4"
            with stage_prof.span("montage_mux", label="assemble:final", clip_count=len(clips)):
                res = vy_montage.assemble(
                    clips, out_mp4, audio_tracks=safe_tracks, subtitles=sub_path,
                    credits_text=credits_text, fade_in=0.3, fade_out=0.8,
                    width=width, height=height, fps=fps, fit=fit,
                    allow_stream_copy=True, duck_music=duck_music,
                    hardware=hardware, quality_mode=mode,
                )
            fp = _file_fingerprint(out_mp4)
            dur_s = fp["duration_s"] or float(res.get("duration") or res.get("total_seconds") or 0.0)
            live.update(pid, phase="assembly", final_output=out_mp4.name,
                        stage="assembly", stage_done=1, stage_total=1)
            return {"ok": True, "output_path": str(out_mp4), "output": out_mp4.name,
                    "download_url": f"/api/vyrola/exports/{out_mp4.name}?download=true",
                    "duration_s": round(dur_s, 2), "bytes": fp["bytes"],
                    "sha256_12": fp["sha256_12"], "width": fp["width"], "height": fp["height"],
                    "clips_included": len(clips),
                    "stream_copied": bool(res.get("stream_copied"))}

        def _bg() -> None:
            try:
                dag_engine.run(
                    pid,
                    {"image": h_image, "video": h_video, "chapter": h_chapter, "assemble": h_assemble},
                    gpu_slots=budgets["gpu_slots"],
                    cpu_slots=budgets["cpu_slots"],
                    on_update=lambda snap: live.sync_from_dag(pid, snap, title=title),
                )
            except Exception as exc:                          # noqa: BLE001
                live.update(pid, status="failed", error=str(exc)[:400])
            finally:
                try:
                    saved_prof = stage_prof.save()
                    final_dag = dag_engine.load(pid) or {}
                    ver = _verify_dag_outputs(store.home, pid, final_dag)
                    live.update(pid, profile_run_id=saved_prof["run_id"],
                                stage_summary=saved_prof["by_stage_s"],
                                outputs_verified=ver)
                except Exception:                             # noqa: BLE001
                    pass
                with _parallel_lock:
                    _parallel_threads.pop(pid, None)

        th = threading.Thread(target=_bg, name=f"vyrola-dag-{pid}", daemon=True)
        with _parallel_lock:
            _parallel_threads[pid] = th
        th.start()
        return {"started": True, "project_id": pid, "budgets": budgets,
                "draft_mode": draft_mode, "profile_run_id": stage_prof.run_id,
                "summary": summarize_dag(dag)}

    def _verify_dag_outputs(home_dir: Path, pid: str, dag: dict) -> dict:
        """Verify that every rendered scene preview and Final montage map to real, distinct files."""
        nodes = (dag or {}).get("nodes") or {}
        scenes_info: list[dict] = []
        seen_paths: set[str] = set()
        duplicate_paths: list[str] = []
        missing_scenes: list[str] = []
        for nid in sorted(k for k in nodes if k.startswith("video:")):
            n = nodes[nid]
            meta = n.get("meta") or {}
            op = str(n.get("output_path") or meta.get("output_path") or "").strip()
            p = Path(op) if op else None
            exists = bool(p and p.is_file() and p.stat().st_size > 0)
            resolved = str(p.resolve()) if p and exists else ""
            if resolved:
                if resolved in seen_paths:
                    duplicate_paths.append(resolved)
                seen_paths.add(resolved)
            else:
                missing_scenes.append(nid)
            scenes_info.append({
                "node_id": nid,
                "scene_id": str(n.get("scene_id") or ""),
                "scene_index": int(n.get("scene_index", 0)),
                "exists": exists,
                "file": p.name if p else "",
                "preview_url": str(meta.get("preview_url") or ""),
                "bytes": int(meta.get("bytes") or (p.stat().st_size if exists and p else 0)),
                "duration_s": float(meta.get("duration_s") or 0.0),
                "sha256_12": str(meta.get("sha256_12") or ""),
                "engine": str(meta.get("engine") or ""),
                "is_ai_video": bool(meta.get("is_ai_video", False)),
            })
        fin_node = nodes.get("assemble:final") or {}
        fin_meta = fin_node.get("meta") or {}
        fin_path = Path(str(fin_node.get("output_path") or fin_meta.get("output_path") or (home_dir / "vyrola" / "exports" / f"{pid}-montage.mp4")))
        fin_exists = fin_path.is_file() and fin_path.stat().st_size > 0
        fin_distinct = bool(fin_exists and str(fin_path.resolve()) not in seen_paths)
        sum_scene_dur = round(sum(s["duration_s"] for s in scenes_info), 2)
        fin_dur = round(float(fin_meta.get("duration_s") or 0.0), 2)
        if fin_exists and fin_dur <= 0.0:
            try:
                from mmv.vyrola import montage as vy_m
                sig = vy_m.probe_stream_signature(vy_m._ffmpeg(), str(fin_path))
                if sig.get("ok"):
                    fin_dur = round(float(sig.get("duration") or 0.0), 2)
            except Exception:                                 # noqa: BLE001
                pass
        issues: list[str] = []
        if missing_scenes:
            issues.append(f"missing_scenes:{','.join(missing_scenes)}")
        if duplicate_paths:
            issues.append("duplicate_scene_output_paths")
        if not fin_exists:
            issues.append("final_montage_missing")
        elif not fin_distinct:
            issues.append("final_aliases_scene_file")
        if len(scenes_info) >= 2 and fin_exists and sum_scene_dur > 0 and fin_dur + 0.5 < sum_scene_dur:
            issues.append(f"final_shorter_than_scenes:{fin_dur}s<{sum_scene_dur}s")
        return {
            "ok": not issues,
            "project_id": pid,
            "scene_count": len(scenes_info),
            "scenes": scenes_info,
            "sum_scene_duration_s": sum_scene_dur,
            "final": {
                "exists": fin_exists,
                "distinct_from_scenes": fin_distinct,
                "file": fin_path.name,
                "url": f"/api/vyrola/exports/{fin_path.name}",
                "bytes": int(fin_meta.get("bytes") or (fin_path.stat().st_size if fin_exists else 0)),
                "duration_s": fin_dur,
                "sha256_12": str(fin_meta.get("sha256_12") or ""),
                "stream_copied": bool(fin_meta.get("stream_copied", False)),
            },
            "issues": issues,
        }

    @app.get("/api/vyrola/projects/{project_id}/verify-outputs")
    def verify_project_outputs_route(project_id: str) -> dict:
        from mmv.vyrola.parallel_engine import ParallelRenderEngine
        pid = identifier(project_id)
        dag = ParallelRenderEngine(store.home).load(pid) or {}
        return _verify_dag_outputs(store.home, pid, dag)

    @app.get("/api/vyrola/parallel/{project_id}")
    def parallel_get(project_id: str) -> dict:
        from mmv.vyrola.parallel_engine import ParallelRenderEngine, summarize_dag
        pid = identifier(project_id)
        dag = ParallelRenderEngine(store.home).load(pid)
        if not dag:
            raise HTTPException(status_code=404, detail="Parallel DAG not found")
        with _parallel_lock:
            t = _parallel_threads.get(pid)
            running = bool(t and t.is_alive())
        return {"summary": summarize_dag(dag), "running": running, "dag": dag}

    @app.post("/api/vyrola/parallel/{project_id}/invalidate/{scene_id}")
    def parallel_invalidate(project_id: str, scene_id: str, value: dict | None = None) -> dict:
        from mmv.vyrola.parallel_engine import ParallelRenderEngine, summarize_dag
        v = value or {}
        try:
            dag = ParallelRenderEngine(store.home).invalidate_scene(
                project_id, scene_id,
                include_image=bool(v.get("include_image", True)),
                include_video=bool(v.get("include_video", True)),
                include_voice=bool(v.get("include_voice", False)),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"summary": summarize_dag(dag)}

    @app.post("/api/vyrola/parallel/{project_id}/refine")
    def parallel_refine(project_id: str, value: dict | None = None) -> dict:
        """Upgrade selected draft scenes to native PREMIUM/CINEMA quality."""
        from mmv.vyrola.parallel_engine import ParallelRenderEngine, summarize_dag
        v = value or {}
        try:
            dag = ParallelRenderEngine(store.home).refine_scenes(
                project_id,
                list(v.get("scene_ids") or []),
                target_mode=str(v.get("mode") or "premium"),
                include_image=bool(v.get("include_image", True)),
                include_video=bool(v.get("include_video", True)),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"ok": True, "summary": summarize_dag(dag)}

    @app.post("/api/vyrola/parallel/{project_id}/cancel")
    def parallel_cancel(project_id: str) -> dict:
        from mmv.vyrola.parallel_engine import ParallelRenderEngine
        from mmv.vyrola.live_production import LiveProductionStore
        res = ParallelRenderEngine(store.home).cancel(project_id)
        try:
            render_queue.RenderQueue(store.home).stop_worker(project_id, cancel_pending=True)
        except Exception:                                     # noqa: BLE001
            pass
        LiveProductionStore(store.home).update(project_id, status="cancelled", message="Cancelled by user")
        return res

    @app.post("/api/vyrola/montage/check-copy")
    def montage_check_copy(value: dict) -> dict:
        from mmv.vyrola.montage import _ffmpeg, check_stream_copy_compatible
        ff = _ffmpeg()
        if not ff:
            raise HTTPException(status_code=400, detail="FFmpeg not installed")
        return check_stream_copy_compatible(
            ff, list(value.get("clips") or []),
            target_width=int(value.get("width") or 0),
            target_height=int(value.get("height") or 0),
            target_fps=int(value.get("fps") or 0),
        )

    # -- Phase 4: MAGIC CONTINUITY ULTRA & reference library -------------------
    @app.get("/api/vyrola/references")
    def references_list(project_id: str | None = None, category: str | None = None) -> dict:
        from mmv.vyrola.reference_library import REFERENCE_CATEGORIES, ReferenceLibrary
        refs = ReferenceLibrary(store.home).list(project_id=project_id, category=category)
        return {
            "categories": list(REFERENCE_CATEGORIES),
            "references": [_ref_with_url(r) for r in refs],
        }

    @app.post("/api/vyrola/references")
    def references_upsert(value: dict) -> dict:
        from mmv.vyrola.reference_library import ReferenceLibrary
        raw_img = str(value.get("image_path") or value.get("image_file") or "").strip()
        resolved_img = ""
        if raw_img:
            p = Path(raw_img)
            if p.is_absolute():
                resolved_img = str(inside(store.home, p)) if p.exists() else raw_img
            else:
                try:
                    resolved_img = str(image_direct.resolve_image(store.home, raw_img))
                except Exception:                             # noqa: BLE001
                    resolved_img = str(inside(store.home, raw_img))
        try:
            entry = ReferenceLibrary(store.home).upsert(
                name=str(value.get("name", "")),
                category=str(value.get("category", "object")),
                project_id=str(value.get("project_id", "global")),
                description=str(value.get("description", "")),
                image_path=resolved_img,
                locked=bool(value.get("locked", True)),
                tags=list(value.get("tags") or []),
                palette_hex=list(value.get("palette_hex") or []),
                ref_id=str(value.get("id", "")),
            )
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "reference": _ref_with_url(entry)}

    @app.post("/api/vyrola/references/upload")
    async def references_upload(
        name: str = Form(...),
        category: str = Form("object"),
        project_id: str = Form("global"),
        description: str = Form(""),
        locked: bool = Form(True),
        file: UploadFile | None = File(default=None),
    ) -> dict:
        from mmv.vyrola.reference_library import ReferenceLibrary
        tmp_path: Path | None = None
        if file is not None and file.filename:
            ext = Path(file.filename).suffix.lower()
            if ext not in (".png", ".jpg", ".jpeg", ".webp"):
                raise HTTPException(status_code=400, detail="Unsupported image format (use PNG, JPG, or WebP).")
            up_dir = store.home / "vyrola" / "references" / "_tmp"
            up_dir.mkdir(parents=True, exist_ok=True)
            tmp_path = up_dir / f"up-{int(time.time() * 1000)}{ext}"
            data = await file.read(25 * 1024 * 1024 + 1)
            if len(data) > 25 * 1024 * 1024:
                raise HTTPException(status_code=400, detail="Reference image exceeds 25 MB limit.")
            tmp_path.write_bytes(data)
        try:
            entry = ReferenceLibrary(store.home).upsert(
                name=name, category=category, project_id=project_id,
                description=description, image_path=str(tmp_path) if tmp_path else "",
                locked=locked,
            )
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
        return {"ok": True, "reference": _ref_with_url(entry)}

    @app.get("/api/vyrola/references/asset/{ref_id}")
    def references_asset(ref_id: str):
        from mmv.vyrola.reference_library import ReferenceLibrary
        entry = ReferenceLibrary(store.home).get(ref_id)
        if not entry or not entry.get("image_path"):
            raise HTTPException(status_code=404, detail="Reference asset not found")
        asset = inside(store.home, Path(str(entry["image_path"])))
        if not asset.is_file():
            raise HTTPException(status_code=404, detail="Reference asset file missing")
        return FileResponse(asset)

    @app.delete("/api/vyrola/references/{ref_id}")
    def references_delete(ref_id: str) -> dict:
        from mmv.vyrola.reference_library import ReferenceLibrary
        return {"ok": ReferenceLibrary(store.home).delete(ref_id)}

    @app.post("/api/vyrola/continuity/ultra")
    def continuity_ultra(value: dict) -> dict:
        from mmv.vyrola.continuity import check_continuity_ultra
        from mmv.vyrola.reference_library import ReferenceLibrary
        pid = str(value.get("project_id") or "")
        refs = ReferenceLibrary(store.home).list(project_id=pid) if pid else list(value.get("references") or [])
        return check_continuity_ultra(
            dict(value.get("scenario") or value),
            reference_entries=refs,
            scene_images=dict(value.get("scene_images") or {}),
        )

    @app.post("/api/vyrola/continuity/inspect-pack")
    def continuity_inspect_pack(value: dict) -> dict:
        from mmv.vyrola.continuity import build_visual_inspection_pack
        pid = str(value.get("project_id") or "project")
        out_dir = Path(store.home) / "vyrola" / "continuity" / "packs"
        safe_items: list[dict] = []
        for it in (value.get("items") or []):
            rec = dict(it)
            for key in ("reference_image", "generated_image"):
                raw = str(rec.get(key) or "").strip()
                if not raw:
                    continue
                p = Path(raw)
                if p.is_absolute():
                    rec[key] = str(inside(store.home, p))
                else:
                    try:
                        rec[key] = str(image_direct.resolve_image(store.home, raw))
                    except Exception:                         # noqa: BLE001
                        rec[key] = str(inside(store.home, raw))
            safe_items.append(rec)
        pack = build_visual_inspection_pack(pid, safe_items, out_dir, title=str(value.get("title") or ""))
        if pack.get("sheet_path"):
            pack["sheet_url"] = f"/api/vyrola/continuity/packs/{Path(str(pack['sheet_path'])).name}"
        if pack.get("html_path"):
            pack["html_url"] = f"/api/vyrola/continuity/packs/{Path(str(pack['html_path'])).name}"
        return pack

    @app.get("/api/vyrola/continuity/packs/{filename}")
    def continuity_pack_file(filename: str):
        safe_name = Path(filename).name
        target = inside(store.home / "vyrola" / "continuity" / "packs", safe_name)
        if not target.is_file():
            raise HTTPException(status_code=404, detail="Inspection pack file not found")
        media = "text/html; charset=utf-8" if target.suffix.lower() == ".html" else None
        return FileResponse(target, media_type=media)

    @app.get("/api/vyrola/continuity/reviews/{project_id}")
    def continuity_reviews_get(project_id: str) -> dict:
        pid = identifier(project_id)
        path = Path(store.home) / "vyrola" / "continuity" / f"{pid}-reviews.json"
        data = read_json(path)
        return {"project_id": pid, "reviews": data if isinstance(data, dict) else {}}

    @app.post("/api/vyrola/continuity/review")
    def continuity_review(value: dict) -> dict:
        from mmv.vyrola.continuity import record_visual_review
        try:
            reviews = record_visual_review(
                store.home, str(value.get("project_id") or "project"),
                str(value.get("scene_id") or ""),
                verdict=str(value.get("verdict") or "pending"),
                notes=str(value.get("notes") or ""),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "reviews": reviews}

    # -- Phase 5: MAGIC SMART AI ENGINE ----------------------------------------
    @app.post("/api/vyrola/smart-pipeline")
    def smart_pipeline(value: dict) -> dict:
        from mmv.vyrola.video_engines import smart_select_pipeline
        return smart_select_pipeline(
            profile=value.get("profile"),
            mode=str(value.get("mode", "auto")),
            priority=str(value.get("priority", "balanced")),
            duration_seconds=float(value.get("duration_seconds") or 15.0),
            require_continuity=bool(value.get("require_continuity", False)),
            require_i2v=bool(value.get("require_i2v", False)),
            has_reference_images=bool(value.get("has_reference_images", False)),
            aspect=str(value.get("aspect", "16:9")),
            target_resolution=str(value.get("target_resolution", "1080p")),
            chip_name=str(value.get("chip_name", "")),
            gpu_count=int(value.get("gpu_count") or 1),
            pressure_level=str(value.get("pressure_level", "normal")),
            use_experimental_kv_cache=bool(value.get("use_experimental_kv_cache", False)),
        )

    # -- Phase 6: MAGIC LIVE PRODUCTION ----------------------------------------
    @app.get("/api/vyrola/live")
    def live_active() -> dict:
        from mmv.vyrola.live_production import LiveProductionStore
        return LiveProductionStore(store.home).active_summary()

    @app.get("/api/vyrola/live/{job_id}")
    def live_get(job_id: str) -> dict:
        from mmv.vyrola.live_production import LiveProductionStore
        job = LiveProductionStore(store.home).get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Live job not found")
        return {"job": job}

    @app.post("/api/vyrola/live/{job_id}/start")
    def live_start(job_id: str, value: dict) -> dict:
        from mmv.vyrola.live_production import LiveProductionStore
        job = LiveProductionStore(store.home).start(
            job_id,
            project_id=str(value.get("project_id") or job_id),
            title=str(value.get("title") or job_id),
            mode=str(value.get("mode") or "auto"),
            total_scenes=int(value.get("total_scenes") or 0),
            is_ai_video=bool(value.get("is_ai_video", False)),
            engine=str(value.get("engine") or ""),
        )
        return {"ok": True, "job": job}

    @app.post("/api/vyrola/live/{job_id}/update")
    def live_update(job_id: str, value: dict) -> dict:
        from mmv.vyrola.live_production import LiveProductionStore
        job = LiveProductionStore(store.home).update(
            job_id,
            status=value.get("status"),
            phase=value.get("phase"),
            message=value.get("message"),
            completed_scenes=value.get("completed_scenes"),
            stage=value.get("stage"),
            stage_done=value.get("stage_done"),
            stage_total=value.get("stage_total"),
            stage_sample_s=value.get("stage_sample_s"),
            preview=value.get("preview"),
            final_output=value.get("final_output"),
            error=value.get("error"),
        )
        return {"ok": True, "job": job}

    @app.post("/api/vyrola/live/{job_id}/cancel")
    def live_cancel(job_id: str) -> dict:
        from mmv.vyrola.live_production import LiveProductionStore
        from mmv.vyrola.parallel_engine import ParallelRenderEngine
        try:
            ParallelRenderEngine(store.home).cancel(job_id)
        except Exception:                                     # noqa: BLE001
            pass
        try:
            render_queue.RenderQueue(store.home).stop_worker(job_id, cancel_pending=True)
        except Exception:                                     # noqa: BLE001
            pass
        try:
            from mmv.vyrola.video_engines.fastmetal import stop_all_active
            stop_all_active()
        except Exception:                                     # noqa: BLE001
            pass
        job = LiveProductionStore(store.home).update(job_id, status="cancelled", message="Cancelled by user")
        return {"ok": True, "job": job}

    # -- Phase 7: MAGIC MULTILINGUAL -------------------------------------------
    @app.get("/api/vyrola/multilingual")
    def multilingual_status() -> dict:
        from mmv.vyrola.multilingual import audit_locales, load_saved_layers, voice_compatibility_matrix
        return {
            "audit": audit_locales(),
            "layers": load_saved_layers(store.home),
            "voices": voice_compatibility_matrix(),
        }

    @app.get("/api/vyrola/multilingual/layers")
    def multilingual_layers_get() -> dict:
        from mmv.vyrola.multilingual import load_saved_layers
        return load_saved_layers(store.home)

    @app.post("/api/vyrola/multilingual/layers")
    def multilingual_layers_save(value: dict) -> dict:
        from mmv.vyrola.multilingual import save_layers
        cfg = value.get("layers") if isinstance(value.get("layers"), dict) else value
        return save_layers(store.home, cfg, default_lang=str(value.get("default_lang") or "fr"))

    @app.get("/api/vyrola/multilingual/{lang}")
    def multilingual_bundle(lang: str) -> dict:
        from mmv.vyrola.multilingual import load_locale_bundle
        return load_locale_bundle(lang)

    # -- Lot B: Profiler, FastMetal worker, Continuity, 6-stage Storyboard, Social Publish --
    @app.get("/api/vyrola/profiles")
    def vyrola_profiles_list(limit: int = 30) -> dict:
        from mmv.vyrola.profiler import list_profiles
        return {"profiles": list_profiles(store.home, limit=max(1, min(200, int(limit))))}

    @app.get("/api/vyrola/profiles/{run_id}")
    def vyrola_profile_get(run_id: str) -> dict:
        from mmv.vyrola.profiler import load_profile
        data = load_profile(store.home, run_id)
        if not data:
            raise HTTPException(status_code=404, detail="Profile not found")
        return data

    @app.get("/api/vyrola/engines/fastmetal/models")
    def fastmetal_models_compare() -> dict:
        from mmv.vyrola.video_engines import fastmetal, machine_profile
        prof = machine_profile()
        return {"models": fastmetal.compare_installed_models(ram_gb=float(prof.get("ram_gb") or 0.0))}

    @app.get("/api/vyrola/engines/fastmetal/worker")
    def fastmetal_worker_status() -> dict:
        from mmv.vyrola.video_engines.fastmetal_worker import get_fastmetal_worker
        return get_fastmetal_worker().status()

    @app.post("/api/vyrola/engines/fastmetal/worker/stop")
    def fastmetal_worker_stop() -> dict:
        from mmv.vyrola.video_engines.fastmetal_worker import stop_fastmetal_worker
        return {"ok": True, "stopped": stop_fastmetal_worker()}

    # -- VYROLA UNIVERSAL AI ENGINE (Option 1A + Option 1B-ready) --
    @app.get("/api/vyrola/universal-engine")
    def universal_engine_overview_route() -> dict:
        from mmv.nexora import engine as nx_engine
        from mmv.vyrola.video_engines import detect_all, machine_profile
        from mmv.vyrola.video_engines.universal_engine import universal_engine_overview
        prof = machine_profile(nx_engine._cached_hardware_summary())
        return universal_engine_overview(profile=prof, statuses_list=detect_all())

    @app.post("/api/vyrola/universal-engine/select")
    def universal_engine_select_route(value: dict) -> dict:
        from mmv.nexora import engine as nx_engine
        from mmv.nexora import resources as nx_res
        from mmv.vyrola.video_engines import detect_all, machine_profile
        from mmv.vyrola.video_engines.universal_engine import select_universal_engine
        prof = value.get("profile") if isinstance(value.get("profile"), dict) else machine_profile(nx_engine._cached_hardware_summary())
        mp = nx_res.memory_pressure() or {}
        return select_universal_engine(
            profile=prof,
            statuses_list=detect_all(),
            mode=str(value.get("mode") or "auto"),
            priority=str(value.get("priority") or "balanced"),
            require_i2v=bool(value.get("require_i2v", False)),
            has_reference_images=bool(value.get("has_reference_images", False)),
            duration_seconds=float(value.get("duration_seconds") or 5.0),
            scene_count=int(value.get("scene_count") or 1),
            pressure_level=str(mp.get("level") or "normal"),
            prefer_lota_fallback=bool(value.get("prefer_lota_fallback", False)),
        )

    @app.get("/api/vyrola/engines/sd-cpp/status")
    def sd_cpp_status_route() -> dict:
        from mmv.nexora import engine as nx_engine
        from mmv.vyrola.video_engines import machine_profile, sd_cpp
        prof = machine_profile(nx_engine._cached_hardware_summary())
        cli = sd_cpp.find_sd_cli()
        assets = sd_cpp.scan_local_assets()
        return {
            "status": sd_cpp.SdCppEngine().detect().as_dict(),
            "backends": sd_cpp.detect_backends(cli, profile=prof),
            "assets": assets,
            "download_plan_q5": sd_cpp.compute_download_plan(assets, t5_quant="Q5_K_M", has_binary=bool(cli)),
            "download_plan_q4": sd_cpp.compute_download_plan(assets, t5_quant="Q4_K_M", has_binary=bool(cli)),
            "download_plan_q8": sd_cpp.compute_download_plan(assets, t5_quant="Q8_0", has_binary=bool(cli)),
        }

    @app.get("/api/vyrola/engines/lightx2v/status")
    def lightx2v_status_route() -> dict:
        from mmv.vyrola.video_engines import lightx2v
        eng = lightx2v.LightX2VEngine()
        return {
            "status": eng.detect().as_dict(),
            "capabilities": eng.capabilities(),
            "install": eng.install_instructions(),
            "optional": True,
            "mandatory": False,
        }

    @app.post("/api/vyrola/continuity/plan")
    def continuity_plan_route(value: dict) -> dict:
        from mmv.vyrola.continuity_pipeline import plan_continuity_pipeline
        from mmv.vyrola.video_engines import detect_all, machine_profile
        prof = machine_profile()
        pid = str(value.get("project_id") or "project")
        scenes = value.get("scenes") if isinstance(value.get("scenes"), list) else []
        if not scenes and value.get("project_id"):
            try:
                proj = ProjectStore(store.home).get(pid)
                scenes = list(proj.get("scenes") or (proj.get("scenario") or {}).get("scenes") or [])
            except Exception:                                 # noqa: BLE001
                scenes = []
        return plan_continuity_pipeline(
            store.home, pid, scenes,
            mode=str(value.get("mode") or "auto"),
            aspect=str(value.get("aspect") or "16:9"),
            ram_gb=float(prof.get("ram_gb") or 0.0),
            family=str(prof.get("family") or ""),
            statuses=detect_all(),
        )

    @app.get("/api/vyrola/continuity/i2v-compare")
    def continuity_i2v_compare() -> dict:
        from mmv.vyrola.continuity_pipeline import compare_i2v_engines
        from mmv.vyrola.video_engines import detect_all, machine_profile
        prof = machine_profile()
        return {"engines": compare_i2v_engines(
            ram_gb=float(prof.get("ram_gb") or 0.0),
            family=str(prof.get("family") or ""),
            statuses=detect_all(),
        )}

    @app.post("/api/vyrola/references/{ref_id}/lock")
    def reference_set_lock(ref_id: str, value: dict) -> dict:
        from mmv.vyrola.reference_library import ReferenceLibrary
        entry = ReferenceLibrary(store.home).set_locked(ref_id, bool(value.get("locked", True)))
        if not entry:
            raise HTTPException(status_code=404, detail="Reference not found")
        return {"ok": True, "reference": entry}

    @app.post("/api/vyrola/scenario/simple/start")
    def simple_scenario_start(value: _SimpleScenario) -> dict:
        from mmv.vyrola import ollama as ollama_mod
        from mmv.vyrola import scenario as scen_mod
        _safety_guard(value.description, value.title, value.decor, value.characters, stage="request")
        if not 5 <= value.duration_seconds <= 3600:
            raise ValueError("Duration must be between 5 and 3600 seconds")
        model = (value.ollama_model or (ollama_mod.detect().get("suggested_model") if value.use_ollama else None))
        scen_id = f"scn-{int(time.time())}-{hashlib.sha1((value.title + value.description).encode()).hexdigest()[:6]}"
        def _save_scen(scen: dict) -> None:
            directory = _vyrola_dir(store) / "scenarios"
            directory.mkdir(parents=True, exist_ok=True)
            write_json(directory / f"{scen_id}.json", scen)
        job = scen_mod.start_simple_scenario_job(
            title=value.title, description=value.description, project_type=value.project_type,
            style_direction=value.style_direction or "cinematic", duration_seconds=value.duration_seconds,
            scene_seconds=value.scene_seconds, decor=value.decor or value.project_type, characters=value.characters,
            language="en" if str(value.language).lower().startswith("en") else "fr",
            seed=getattr(value, "seed", None) or 42,
            ollama_client=ollama_mod if (value.use_ollama and model) else None,
            ollama_model=model,
            on_complete=_save_scen,
        )
        job["scenario_id"] = scen_id
        with scen_mod._SB_LOCK:
            if job["job_id"] in scen_mod._SB_JOBS:
                scen_mod._SB_JOBS[job["job_id"]]["scenario_id"] = scen_id
        return {"ok": True, "job": job, "scenario_id": scen_id}

    @app.get("/api/vyrola/scenario/simple/job/{job_id}")
    def simple_scenario_job(job_id: str) -> dict:
        from mmv.vyrola import scenario as scen_mod
        job = scen_mod.get_simple_scenario_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Storyboard job not found")
        return {"ok": True, "job": job}

    @app.get("/api/vyrola/social/platforms")
    def social_platforms_list() -> dict:
        from mmv.vyrola.social_publish import PUBLISH_WORKFLOW_STEPS, PublishManager
        pm = PublishManager(store.home)
        return {"platforms": pm.list_platforms(), "steps": list(PUBLISH_WORKFLOW_STEPS), "vault_backend": pm.vault.backend_name()}

    @app.post("/api/vyrola/social/oauth-url")
    def social_oauth_url(value: dict) -> dict:
        from mmv.vyrola.social_publish import PublishManager
        return PublishManager(store.home).build_oauth_authorize_url(
            str(value.get("platform") or "youtube"),
            client_id=str(value.get("client_id") or ""),
            redirect_uri=str(value.get("redirect_uri") or ""),
        )

    @app.post("/api/vyrola/social/connect")
    def social_connect(value: dict) -> dict:
        from mmv.vyrola.social_publish import PublishManager
        meta = PublishManager(store.home).save_account_token(
            str(value.get("platform") or "youtube"),
            access_token=str(value.get("access_token") or ""),
            refresh_token=str(value.get("refresh_token") or ""),
            account_label=str(value.get("account_label") or ""),
            destination_id=str(value.get("destination_id") or ""),
            app_approved=bool(value.get("app_approved", False)),
        )
        return {"ok": True, "account": meta}

    @app.post("/api/vyrola/social/disconnect")
    def social_disconnect(value: dict) -> dict:
        from mmv.vyrola.social_publish import PublishManager
        return {"ok": True, **PublishManager(store.home).disconnect_account(str(value.get("platform") or "youtube"))}

    @app.post("/api/vyrola/social/draft")
    def social_draft(value: dict) -> dict:
        from mmv.vyrola.social_publish import PublishManager
        draft = PublishManager(store.home).prepare_draft(
            project_id=str(value.get("project_id") or "project"),
            platform=str(value.get("platform") or "youtube"),
            title=str(value.get("title") or ""),
            description=str(value.get("description") or ""),
            hashtags=value.get("hashtags") if isinstance(value.get("hashtags"), list) else [],
            media_path=str(value.get("media_path") or "") or None,
            thumbnail_path=str(value.get("thumbnail_path") or "") or None,
            visibility=str(value.get("visibility") or "") or None,
            schedule_iso=str(value.get("schedule_iso") or "") or None,
            ai_generated=bool(value.get("ai_generated", True)),
            duration_s=float(value["duration_s"]) if value.get("duration_s") is not None else None,
            aspect=str(value.get("aspect") or ""),
        )
        return {"ok": True, "draft": draft}

    @app.post("/api/vyrola/social/publish")
    def social_publish_exec(value: dict) -> dict:
        from mmv.vyrola.social_publish import PublishManager
        return PublishManager(store.home).execute_publish(
            str(value.get("draft_id") or ""),
            explicit_user_confirmation=bool(value.get("explicit_user_confirmation", False)),
            rights_attested=bool(value.get("rights_attested", False)),
            prefer_assisted=bool(value.get("prefer_assisted", False)),
        )

    @app.get("/api/vyrola/social/history")
    def social_history(limit: int = 30) -> dict:
        from mmv.vyrola.social_publish import PublishManager
        return {"history": PublishManager(store.home).history(limit=max(1, min(200, int(limit))))}

    @app.post("/api/vyrola/export/verify-encoders")
    def export_verify_encoders() -> dict:
        from mmv.vyrola import export as vy_export
        return vy_export.detect_hardware_encoders(refresh=True, verify_runtime=True)

    @app.post("/api/vyrola/watermark/upload")
    async def watermark_upload(file: UploadFile = File(...)) -> dict:
        from pathlib import Path as _Path
        from mmv.vyrola import watermark as wm_mod
        name = _Path(file.filename or "logo.png").name
        ext = _Path(name).suffix.lower()
        if ext not in wm_mod.ALLOWED_LOGO_EXTENSIONS:
            raise HTTPException(status_code=400, detail=f"Unsupported logo format: {ext}. Allowed: PNG, SVG, JPG, WebP.")
        raw = await file.read()
        if not raw or len(raw) > 15 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Logo file must be between 1 byte and 15 MB.")
        out_dir = _Path(store.home) / "assets" / "images"
        out_dir.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^a-zA-Z0-9._-]", "_", name)
        dst = out_dir / f"wm-{safe}"
        dst.write_bytes(raw)
        return {"ok": True, "filename": dst.name, "path": str(dst), "size": len(raw), "ext": ext}

    # --- Chantier 1: Speed breakdown, honest ETA & upscaler choices ---
    @app.get("/api/vyrola/upscalers")
    def vyrola_upscalers() -> dict:
        from mmv.vyrola import upscale as up_mod
        return {"choices": up_mod.upscaler_choices()}

    @app.get("/api/vyrola/perf/breakdown/{project_id}")
    def vyrola_perf_breakdown(project_id: str) -> dict:
        from mmv.nexora import resources as nx_res
        from mmv.vyrola import perf_profile as pp
        from mmv.vyrola.profiler import list_profiles
        rows = [r for r in list_profiles(store.home, limit=100) if str(r.get("project_id") or "") == project_id]
        raw_prof = rows[0] if rows else {}
        stage_map = raw_prof.get("stages") or {}
        if isinstance(stage_map, list):
            stage_map = {str(s.get("name")): s.get("duration_s", s.get("seconds")) for s in stage_map if isinstance(s, dict)}
        stages = pp.normalize_stage_timings(stage_map or raw_prof)
        total = round(sum(stages.values()), 3) if stages else float(raw_prof.get("total_s") or raw_prof.get("wall_clock_seconds") or 0.0)
        breakdown = [
            {"stage": k, "seconds": stages.get(k),
             "pct": round((stages[k] / total) * 100.0, 1) if (k in stages and total > 0) else None}
            for k in pp.UNIFIED_STAGE_KEYS
        ]
        raw_swap = nx_res.swap_usage_mb()
        swap_mb = float((raw_swap[0] if isinstance(raw_swap, (tuple, list)) and raw_swap else raw_swap) or 0.0)
        return {
            "project_id": project_id, "measured": bool(stages),
            "total_seconds": total if stages else None,
            "breakdown": breakdown,
            "swap_used_mb": round(swap_mb, 1),
            "swap_warning": swap_mb >= 2048.0,
        }

    @app.post("/api/vyrola/speed/estimate")
    def vyrola_speed_estimate(payload: dict) -> dict:
        from mmv.vyrola import perf_profile as pp
        from mmv.vyrola.video_engines.base import GenerationRequest
        from mmv.vyrola.video_engines.fastmetal import plan_fastmetal_run
        from mmv.vyrola.video_engines.fastwan import inspect_nvidia_gpu, plan_fastwan_run
        engine = str(payload.get("engine") or "fastmetal").strip().lower()
        mode = str(payload.get("mode") or "auto").strip().lower()
        scenes = max(1, int(payload.get("scene_count") or 1))
        seconds = float(payload.get("seconds") or 5.0)
        req = GenerationRequest(
            prompt="estimate", seconds=seconds, mode=mode,
            resolution=str(payload.get("resolution") or "720p"),
            aspect=str(payload.get("aspect") or "16:9"),
            engine_options=dict(payload.get("engine_options") or {}, scene_count=scenes),
        )
        nv = inspect_nvidia_gpu() if engine == "fastwan" else {}
        plan = plan_fastwan_run(req, vram_gb=nv.get("vram_gb", 0.0),
                                compute_sm=nv.get("compute_sm", 0)) if engine == "fastwan" else plan_fastmetal_run(req)
        res_str = f"{plan.get('width', 832)}x{plan.get('height', 480)}"
        run_kind = "cached_prompt" if payload.get("cached_prompt") else "new_prompt"
        est = pp.estimate_scene_seconds(
            store.home, engine, resolution=res_str, mode=mode, run_kind=run_kind,
            model_key=str(plan.get("model_key") or ""),
        )
        per_s = est.get("seconds", est.get("estimated_seconds")) if isinstance(est, dict) else None
        return {
            "engine": engine, "mode": mode, "scene_count": scenes, "plan": plan,
            "estimate": est,
            "total_estimated_seconds": round(per_s * scenes, 1) if isinstance(per_s, (int, float)) else None,
            "honest_note": "Estimation strictement issue des mesures locales précédentes." if per_s is not None else "Aucune mesure locale disponible pour ce profil (non estimé).",
        }

    # --- Chantier 2: LoRA registry & prompt trigger preview (OFF by default) ---
    @app.get("/api/vyrola/loras")
    def vyrola_list_loras(engine: str = "", mode: str = "auto") -> dict:
        from mmv.vyrola.models_registry import list_loras
        return list_loras(store.home, engine=engine, mode=mode)

    @app.post("/api/vyrola/loras/preview")
    def vyrola_preview_lora(payload: dict) -> dict:
        from mmv.vyrola.models_registry import resolve_lora_for_engine
        return resolve_lora_for_engine(
            store.home, str(payload.get("lora_id") or ""),
            engine=str(payload.get("engine") or ""),
            mode=str(payload.get("mode") or "auto"),
            strength=payload.get("strength"),
            prompt=str(payload.get("prompt") or ""),
        )

    # --- Chantier 3: Dual-platform compatibility & NVIDIA readiness ---
    @app.get("/api/vyrola/platform/compatibility")
    def vyrola_platform_compatibility() -> dict:
        from mmv.vyrola.platform_compat import check_path_safety, compatibility_matrix, evaluate_nvidia_readiness
        return {
            "matrix": compatibility_matrix(),
            "nvidia_readiness": evaluate_nvidia_readiness(),
            "path_safety": check_path_safety(store.home),
        }

    # --- Chantier 4: Optional hybrid cloud render (OFF by default, no accounts/payments) ---
    @app.get("/api/vyrola/cloud/status")
    def vyrola_cloud_status() -> dict:
        from mmv.vyrola import cloud_render as cr
        return cr.get_status(store.home)

    @app.post("/api/vyrola/cloud/settings")
    def vyrola_cloud_settings(payload: dict) -> dict:
        from mmv.vyrola import cloud_render as cr
        try:
            return cr.update_settings(store.home, payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/vyrola/cloud/estimate")
    def vyrola_cloud_estimate(payload: dict) -> dict:
        from mmv.vyrola import cloud_render as cr
        return cr.estimate_remote_render(
            scene_count=int(payload.get("scene_count") or 1),
            seconds_per_scene=float(payload.get("seconds_per_scene") or 5.0),
            gpu_tier=str(payload.get("gpu_tier") or "rtx_4090_24gb"),
            include_reference_images=bool(payload.get("include_reference_images", False)),
        )

    @app.post("/api/vyrola/cloud/jobs")
    def vyrola_cloud_create_job(payload: dict) -> dict:
        from mmv.vyrola import cloud_render as cr
        try:
            return cr.create_or_resume_job(
                store.home,
                project_id=str(payload.get("project_id") or "default"),
                scene_ids=list(payload.get("scene_ids") or []),
                completed_scene_ids=list(payload.get("completed_scene_ids") or []),
                seconds_per_scene=float(payload.get("seconds_per_scene") or 5.0),
                gpu_tier=payload.get("gpu_tier"),
                explicit_consent=bool(payload.get("explicit_consent", False)),
                include_reference_images=bool(payload.get("include_reference_images", False)),
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/vyrola/cloud/jobs/{job_id}/cancel")
    def vyrola_cloud_cancel_job(job_id: str) -> dict:
        from mmv.vyrola import cloud_render as cr
        try:
            return cr.cancel_job(store.home, job_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
