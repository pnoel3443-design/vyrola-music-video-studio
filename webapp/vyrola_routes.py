"""Vyrola API routes — installed into the studio app alongside the Mondo routes.

All endpoints are additive (``/api/vyrola/...``). They never spend money:
analysis, scenario, estimation and export run locally; external engines are
only reached through the existing, approval-gated Mondo flows.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from fastapi import FastAPI, File, UploadFile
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
from mmv.vyrola.scenario import (add_scene, build_scenario, delete_scene, edit_scene,
                                 duplicate_scene, lock_scene, parse_timed_lyrics,
                                 regenerate_scene, swap_scene_staging)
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
    singer_id: str = ""
    style_direction: str = ""
    image_id: str | None = None
    motion: str | None = None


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
    dry_run: bool = False
    ai_generated: bool = True
    attested: bool = False


def install_vyrola_routes(app: FastAPI, store: Storage) -> None:
    singers = SingerLibrary(store.home)
    web_root = Path(__file__).parent

    @app.get("/vyrola.css")
    def vyrola_css():
        return FileResponse(web_root / "vyrola.css", media_type="text/css")

    # -- interface language -------------------------------------------------
    @app.get("/api/vyrola/i18n")
    def vyrola_i18n(lang: str = "en"):
        return {"lang": lang if lang in languages() else "en",
                "languages": languages(), "strings": get_language(lang)}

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
                      stage="prompt")
        directory = _vyrola_dir(store) / "scenarios"
        cached = read_json(directory / f"{identifier(value.scenario_id)}.json")
        if not cached:
            raise ValueError("Scenario not found")
        singer = singers.get(value.singer_id) if value.singer_id else None
        scenario = edit_scene(cached["scenario"], value.index, prompt=value.prompt,
                              action=value.action, camera=value.camera,
                              shot_scale=value.shot_scale, decor=value.decor,
                              characters=value.characters, singer=singer,
                              style_direction=value.style_direction or None,
                              image_id=value.image_id, motion=value.motion)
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
        if comfy_models_dir:
            for folder, bucket in (("diffusion_models", video_names), ("unet", video_names),
                                   ("checkpoints", video_names), ("loras", lipsync_names)):
                target = Path(comfy_models_dir) / folder
                if target.is_dir():
                    names = [p.name for p in sorted(target.iterdir())
                             if p.suffix.lower() in (".safetensors", ".ckpt", ".pt", ".pth")]
                    bucket.extend(names[:20])
        installed["comfy_video"] = video_names
        installed["comfy_lipsync"] = lipsync_names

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
            result = subprocess.run(command, capture_output=True, text=True)
            if result.returncode != 0:
                raise ValueError("FFmpeg could not trim the song — check the FFmpeg installation.")
        return {"song": target.name, "start": start, "end": end,
                "duration": round(end - start, 3)}

    @app.get("/api/vyrola/ollama")
    def vyrola_ollama():
        return detect_ollama()

    @app.post("/api/vyrola/ollama/generate")
    def vyrola_ollama_generate(value: dict):
        model = value.get("model") or detect_ollama().get("suggested_model")
        if not model:
            raise ValueError("No local Ollama model available")
        return {"text": ollama_generate(model, str(value.get("prompt", "")),
                                        system=value.get("system") or None)}

    # -- export presets ---------------------------------------------------------
    @app.get("/api/vyrola/exports/sources")
    def vyrola_export_sources():
        sources = []
        for folder, prefix in (("runs", "runs/"), ("exports", "exports/")):
            root = store.home / folder
            for path in sorted(root.rglob("*")) if root.is_dir() else []:
                if path.suffix.lower() in (".mp4", ".mov", ".webm") and path.is_file():
                    sources.append({"path": prefix + str(path.relative_to(root)), "name": path.stem,
                                    "bytes": path.stat().st_size})
        return {"sources": sources[-200:]}

    @app.post("/api/vyrola/export")
    def vyrola_export(value: ExportBody):
        # Magic Safety — essential text control at export, then the honest
        # visual-verification gate: without a detector, the user must attest.
        _safety_guard(value.source, stage="export")
        visual = safety_mod.check_visual_capability(False)
        if value.ai_generated and not value.attested:
            raise ValueError(
                "Confirmez avoir regardé la vidéo avant export (la modération visuelle "
                "automatique n'est pas disponible sur cette machine). / Confirm you have "
                "watched the video before export (automatic visual moderation is not "
                "available on this machine).")
        if value.aspect not in ASPECTS:
            raise ValueError(f"Unknown aspect — choose one of {', '.join(ASPECTS)}")
        if value.quality not in QUALITIES:
            raise ValueError("Quality must be full_hd or 4k")
        source = inside(store.home, value.source)
        if not source.is_file():
            raise ValueError("Source video not found")
        target = store.home / "exports" / f"{source.stem}-{value.aspect.replace(':', 'x')}-{value.quality}.mp4"
        result = export_clip(source, target, value.aspect, value.quality,
                             ffmpeg=_ffmpeg_exe(), dry_run=value.dry_run)
        result["output"] = str(Path(result["output"]).name)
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
    image_file: str = Field(description="Image from the personal library used for the 5s test")
    seconds: float = 5.0
    engine: str = "ffmpeg_motion"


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
    image_file: str = Field(description="Personal image (library file) to animate")
    motion: str = ""
    seconds: float = 5.0
    fps: int = 24
    width: int = 1280
    height: int = 720


class _MontageTrack(BaseModel):
    path: str = ""
    kind: str = "music"
    volume: float = 1.0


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


class _ModelConfirm(BaseModel):
    model_id: str
    confirmed: bool


def install_phase4_routes(app: FastAPI, store: Storage) -> None:
    def render_dir() -> Path:
        directory = store.home / "vyrola" / "renders"
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    @app.get("/api/vyrola/engines")
    def engines_auto() -> dict:
        """MAGIC ENGINE AUTO — real hardware detection + engine statuses."""
        report = run_diagnostics(store.home, settings=store.settings())
        profile = machine_profile(report)
        selection = select_video_engine(profile)
        selection["detect"] = {"video_engines": detect_video_engines(),
                               "ai_generation": engine_matrix.matrix()}
        return selection

    @app.post("/api/vyrola/benchmark")
    def benchmark_run(value: _BenchmarkRequest) -> dict:
        """MAGIC BENCHMARK — a real 5s render with measured numbers only."""
        image = image_direct.image_path(store.home, value.image_file)
        return vy_benchmark.run_benchmark(store.home, image, seconds=value.seconds,
                                          engine_name=value.engine)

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
        return render_queue.RenderQueue(store.home).view(project_id)

    @app.post("/api/vyrola/queue/{project_id}/sync")
    def queue_sync(project_id: str, value: _QueueSync) -> dict:
        queue = render_queue.RenderQueue(store.home)
        queue.sync_scenes(project_id, value.scenes)
        return queue.view(project_id)

    @app.post("/api/vyrola/queue/{project_id}/mark")
    def queue_mark(project_id: str, value: _QueueMark) -> dict:
        queue = render_queue.RenderQueue(store.home)
        queue.mark(project_id, value.scene_index, value.state,
                   output=value.output, error=value.error)
        return queue.view(project_id)

    @app.post("/api/vyrola/queue/{project_id}/retry-failed")
    def queue_retry(project_id: str) -> dict:
        queue = render_queue.RenderQueue(store.home)
        queue.retry_failed(project_id)
        return queue.view(project_id)

    @app.post("/api/vyrola/queue/{project_id}/pause")
    def queue_pause(project_id: str, value: _QueuePause) -> dict:
        queue = render_queue.RenderQueue(store.home)
        queue.set_paused(project_id, value.paused)
        return queue.view(project_id)

    @app.post("/api/vyrola/scene/render")
    def scene_render(value: _SceneRender) -> dict:
        """Render one scene clip from a personal image. REAL frames, honest label:
        camera animation (FFmpeg) unless a real AI engine produced it."""
        _safety_guard(value.motion, stage="motion_description")
        if value.seconds <= 0 or value.seconds > 30:
            raise ValueError("Scene length must be between 0 and 30 seconds")
        image = image_direct.image_path(store.home, value.image_file)
        queue = render_queue.RenderQueue(store.home)
        try:
            queue.mark(value.project_id, value.scene_index, "running")
        except ValueError:
            queue.sync_scenes(value.project_id, [{"index": value.scene_index}])
            queue.mark(value.project_id, value.scene_index, "running")
        try:
            data = FFmpegMotionEngine().render_clip(
                image, render_dir() / f"{value.project_id}-scene{value.scene_index:03d}.mp4",
                seconds=value.seconds,
                motion=motion_from_description(value.motion),
                fps=value.fps, width=value.width, height=value.height)
        except ValueError as exc:
            queue.mark(value.project_id, value.scene_index, "failed", error=str(exc))
            raise
        queue.mark(value.project_id, value.scene_index, "done", output=data["output"])
        return {**data, "camera_animation_warning_en":
                "Camera animation on a still image — real movement generation "
                "(walk, gestures) requires an installed AI video engine (WanGP / Phosphene).",
                "camera_animation_warning_fr":
                "Animation caméra sur une image fixe — la génération de mouvement réel "
                "(marche, gestes) nécessite un moteur vidéo IA installé (WanGP / Phosphene)."}

    @app.post("/api/vyrola/montage")
    def montage_assemble(value: _MontageRequest) -> dict:
        """Magic Montage — real FFmpeg assembly with multi-track audio mixing."""
        clips = [inside(store.home, clip) for clip in value.clips]
        tracks = []
        for track in value.audio_tracks:
            path = track.path
            if path:
                path = str(inside(store.home, track.path))
            tracks.append({"path": path, "kind": track.kind, "volume": track.volume})
        subtitles = None
        if value.subtitles:
            subtitles = render_dir() / f"{value.project_id}-subtitles.srt"
            vy_montage.write_srt(subtitles, value.subtitles)
        target = store.home / "vyrola" / "exports" / f"{value.project_id}-montage.mp4"
        target.parent.mkdir(parents=True, exist_ok=True)
        result = vy_montage.assemble(
            [str(clip) for clip in clips], target, audio_tracks=tracks,
            subtitles=subtitles, credits_text=value.credits_text,
            transition_seconds=value.transition_seconds,
            master_volume=value.master_volume,
            fade_in=value.fade_in, fade_out=value.fade_out)
        result["output"] = str(Path(result["output"]).name)
        return result

    @app.get("/api/vyrola/renders/{filename}")
    def renders_file(filename: str):
        path = inside(render_dir(), filename)
        if not path.is_file():
            raise ValueError("Rendered clip not found")
        return FileResponse(path)

    @app.get("/api/vyrola/exports/{filename}")
    def exports_file(filename: str):
        directory = store.home / "vyrola" / "exports"
        path = inside(directory, filename)
        if not path.is_file():
            raise ValueError("Montage not found")
        return FileResponse(path)

    @app.get("/api/vyrola/models")
    def models_list() -> dict:
        """Magic Model Manager — full disclosure BEFORE any download."""
        return models_registry.list_models(store.home)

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


def install_musicless_routes(app: FastAPI, store: Storage) -> None:
    @app.post("/api/vyrola/scenario/simple")
    def simple_scenario(value: _SimpleScenario) -> dict:
        """Universal creation WITHOUT music (Phase 4): comedy, short film, ad,
        social clip, dialogue film… The timeline comes from the chosen duration
        only — labelled honestly as scripted pacing, not music analysis."""
        _safety_guard(value.description, value.title, value.decor, stage="request")
        if not 5 <= value.duration_seconds <= 600:
            raise ValueError("Duration must be between 5 and 600 seconds")
        from mmv.vyrola.scenario import build_scenario

        count = max(1, round(value.duration_seconds / max(3.0, value.scene_seconds)))
        sections = []
        for index in range(count):
            start = value.duration_seconds * index / count
            end = value.duration_seconds * (index + 1) / count
            energy = 0.35 + 0.3 * ((index % 3) / 2)
            energy_label = "low" if energy < 0.45 else ("mid" if energy < 0.6 else "high")
            sections.append({
                "start_second": round(start, 3), "end_second": round(end, 3),
                "energy": round(energy, 3), "energy_label": energy_label,
                "valence": 0.55, "arousal": round(energy, 3),
                "mood_en": "neutral", "mood_fr": "neutre",
            })
        analysis = {"total_seconds": value.duration_seconds, "tempo_bpm": 0,
                    "sections": sections,
                    "emotion": {"mood_en": "neutral", "mood_fr": "neutre",
                                "valence": 0.55, "arousal": 0.5},
                    "lyrics_timed": [],
                    "timing_source": "scripted_pacing"}
        singer = None
        if value.singer_id:
            library = SingerLibrary(store.home)
            try:
                singer = library.get(value.singer_id)
            except ValueError:
                singer = None
        style_direction = value.style_direction or "cinematic"
        if value.description:
            style_direction = f"{style_direction}; {value.description}"
        scenario = build_scenario(analysis, singer=singer, title=value.title,
                                  style_direction=style_direction,
                                  target_scene_seconds=value.scene_seconds,
                                  decor=value.decor or value.project_type)
        identifier_value = f"scn-{int(time.time())}-{hashlib.sha1(value.title.encode()).hexdigest()[:6]}"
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
    def voice_speak(text: str = "", lang: str = "fr", voice: str = ""):
        from mmv.vyrola import voice as voice_mod
        _safety_guard(text, stage="request")
        if not text.strip():
            raise ValueError("No narration text")
        if len(text) > 5000:
            raise ValueError("Narration text too long (5000 chars max)")
        output = store.home / "vyrola" / "narration" / f"narration-{int(time.time())}.wav"
        output.parent.mkdir(parents=True, exist_ok=True)
        return voice_mod.synthesize(text, output, lang=lang, voice=voice)
