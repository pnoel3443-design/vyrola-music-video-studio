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
from mmv.vyrola import engine_matrix
from mmv.vyrola.diagnostics import run_diagnostics
from mmv.vyrola.emotion import analyze_song
from mmv.vyrola.estimates import estimate
from mmv.vyrola.export import ASPECTS, QUALITIES, export_clip
from mmv.vyrola.i18n import get_language, languages
from mmv.vyrola.ollama import detect as detect_ollama, generate as ollama_generate
from mmv.vyrola.scenario import build_scenario, parse_timed_lyrics, regenerate_scene
from mmv.vyrola.singers import GENDERS, SingerLibrary


def _vyrola_dir(store: Storage) -> Path:
    directory = store.home / "vyrola"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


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
    seed: int = 42
    use_ollama: bool = False
    ollama_model: str = ""
    target_scene_seconds: float = Field(default=8.0, ge=3.0, le=30.0)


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

    # -- analysis -------------------------------------------------------------
    @app.post("/api/vyrola/analyze")
    def vyrola_analyze(value: AnalyzeBody):
        song = inside(store.home / "uploads", value.song)
        if not song.is_file():
            raise ValueError("Song not found — upload it first")
        lyrics = value.lyrics.strip()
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
            target_scene_seconds=value.target_scene_seconds,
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
        if value.aspect not in ASPECTS:
            raise ValueError(f"Unknown aspect — choose one of {', '.join(ASPECTS)}")
        if value.quality not in QUALITIES:
            raise ValueError("Quality must be full_hd or 4k")
        source = inside(store.home, value.source)
        if not source.is_file():
            raise ValueError("Source video not found")
        target = store.home / "exports" / f"{source.stem}-{value.aspect.replace(':', 'x')}-{value.quality}.mp4"
        result = export_clip(source, target, value.aspect, value.quality, dry_run=value.dry_run)
        result["output"] = str(Path(result["output"]).name)
        return result


class _OllamaClient:
    """Adapter matching the scenario generator's optional LLM interface."""

    def generate(self, model: str, prompt: str, system: str | None = None) -> str:
        return ollama_generate(model, prompt, system=system)
