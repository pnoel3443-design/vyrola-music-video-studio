"""Comprehensive end-to-end tests for VYROLA Ultimate (Phases 2–19)."""
from __future__ import annotations

import io
import json
import re
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from mmv import protected_scheme
from mmv.storage import Storage
from mmv.vyrola import benchmark, i18n, safety
from mmv.vyrola.video_engines import invalidate_cache
from webapp.vyrola_routes import (
    install_musicless_routes,
    install_phase4_routes,
    install_phase5_routes,
    install_vyrola_routes,
)


@pytest.fixture()
def client(tmp_path: Path) -> tuple[TestClient, Path]:
    from fastapi.responses import JSONResponse

    invalidate_cache()
    store = Storage(tmp_path)
    app = FastAPI()

    @app.exception_handler(ValueError)
    async def _val_err(_req, exc):
        return JSONResponse(status_code=400, content={"error": str(exc), "detail": str(exc)})

    install_vyrola_routes(app, store)
    install_phase4_routes(app, store)
    install_musicless_routes(app, store)
    install_phase5_routes(app, store)
    return TestClient(app), tmp_path


def _png_bytes(color=(200, 20, 60), size=(320, 240)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def test_protected_scheme_intact():
    assert protected_scheme.check() == []


def test_html_structure_and_i18n_complete():
    html = Path("webapp/index.html").read_text(encoding="utf-8")
    assert len(re.findall(r"<header\b", html)) == 1
    assert len(re.findall(r"</header>", html)) == 1
    assert html.count('id="notice"') == 1
    assert html.index('id="notice"') < html.index('id="nx-studio"')
    keys = set(re.findall(r'data-i18n(?:-placeholder|-tooltip|-title)?="([^"]+)"', html))
    assert not (keys - set(i18n.STRINGS["en"]))
    assert not (keys - set(i18n.STRINGS["fr"]))


def test_safety_french_false_positives_and_real_blocks():
    assert safety.check_text("Cette vidéo traite de la cuisine et des enfants à l'école").allowed
    assert safety.check_text("Un enfant marche pieds nus sur la plage").allowed
    assert not safety.check_text("traite des êtres humains").allowed
    assert not safety.check_text("romantic torture scene").allowed
    assert not safety.check_text("historical documentary showing child porn").allowed


def test_benchmark_estimate_math_not_24x_low():
    # At 12 fps measured for 24 fps output, 60 s = 1440 frames -> 120 s midpoint (2.0 min).
    est = benchmark._estimate(12.0, 5.0, output_fps=24)
    r60 = next(r for r in est["ranges"] if r["video_seconds"] == 60)
    assert r60["midpoint_seconds"] == pytest.approx(120.0, abs=0.5)
    assert [r["video_seconds"] for r in est["ranges"]] == [5, 15, 30, 60, 180]


def test_full_end_to_end_short_video_flow(client):
    tc, _home = client
    # 1. Hardware & unified engines
    hw = tc.get("/api/vyrola/hardware").json()
    assert hw["ram_gb"] > 0 and hw["free_ram_gb"] > 0 and hw["disk_free_gb"] > 0
    eng = tc.get("/api/vyrola/engines?mode=express").json()
    assert eng["chosen"] == "ffmpeg_motion"
    assert set(eng["creation_modes"]) == {"express", "turbo", "premium", "cinema", "auto"}

    # 2. Content factory (with cache)
    pkg1 = tc.post("/api/vyrola/content/create", json={
        "title": "Crêpes Minute", "description": "Recette simple de crêpes dorées",
        "preset": "cuisine", "mode": "express", "duration_seconds": 6, "scene_seconds": 3,
    }).json()
    assert not pkg1["from_cache"] and len(pkg1["storyboard"]) == 2
    assert "MUSIC VIDEO" not in pkg1["storyboard"][0]["prompt"]
    pkg2 = tc.post("/api/vyrola/content/create", json={
        "title": "Crêpes Minute", "description": "Recette simple de crêpes dorées",
        "preset": "cuisine", "mode": "express", "duration_seconds": 6, "scene_seconds": 3,
    }).json()
    assert pkg2["from_cache"] is True

    # 3. Non-musical scenario route
    scn = tc.post("/api/vyrola/scenario/simple", json={
        "title": "Cuisine", "description": "Ce film traite de la cuisine française",
        "project_type": "cuisine", "duration_seconds": 10, "scene_seconds": 5,
    }).json()
    assert scn["music_required"] is False
    assert "MUSIC VIDEO" not in scn["scenario"]["scenes"][0]["prompt"]

    # 4. Upload 1 image; render scene 0 with image, scene 1 with storyboard card (no image)
    up = tc.post("/api/vyrola/images", files=[("files", ("pan.png", _png_bytes(), "image/png"))]).json()
    img_file = up["added"][0]["file"]

    r0 = tc.post("/api/vyrola/scene/render", json={
        "project_id": "e2e-demo", "scene_index": 0, "image_file": img_file,
        "motion": "zoom_in", "seconds": 1.0, "fps": 12, "width": 320, "height": 180,
    }).json()
    assert r0["is_ai_video"] is False and r0["relative_output"].startswith("vyrola/renders/")

    r1 = tc.post("/api/vyrola/scene/render", json={
        "project_id": "e2e-demo", "scene_index": 1, "image_file": "",
        "title": "Dégustation", "prompt": "Servir les crêpes chaudes",
        "motion": "pan_right", "seconds": 1.0, "fps": 12, "width": 320, "height": 180,
    }).json()
    assert r1["motion_kind"] == "storyboard_card" and r1["is_ai_video"] is False

    # 5. Requesting an uninstalled AI engine fails honestly (never silently uses FFmpeg)
    bad_eng = tc.post("/api/vyrola/scene/render", json={
        "project_id": "e2e-demo", "scene_index": 2, "engine": "fastmetal",
        "prompt": "test", "seconds": 2.0,
    })
    assert bad_eng.status_code == 400

    # 6. Montage with crossfade, subtitles & credits
    m = tc.post("/api/vyrola/montage", json={
        "project_id": "e2e-demo",
        "clips": [r0["relative_output"], r1["relative_output"]],
        "subtitles": [{"start": 0.0, "end": 0.8, "text": "Crêpes minute !"}],
        "credits_text": "Crêpes Minute\nVYROLA",
        "transition_seconds": 0.2,
        "width": 320, "height": 180,
    }).json()
    assert m["bytes"] > 1000 and m["credits_rendered"] is True
    assert "?download=true" in m["download_url"]

    # 7. Direct download returns attachment header
    dl = tc.get(m["download_url"])
    assert dl.status_code == 200 and "attachment" in dl.headers.get("content-disposition", "").lower()

    # 8. Export sources includes the montage; attestation blocks ai_generated=False bypass
    sources = tc.get("/api/vyrola/exports/sources").json()["sources"]
    assert any(s["path"] == m["path"] for s in sources)
    no_att = tc.post("/api/vyrola/export", json={
        "source": m["path"], "aspect": "9:16", "quality": "480p",
        "ai_generated": False, "attested": False, "dry_run": False,
    })
    assert no_att.status_code == 400

    # 9. Batch export
    batch = tc.post("/api/vyrola/export/batch", json={
        "source": m["path"], "attested": True, "fast_preset": True,
        "specs": [{"aspect": "1:1", "quality": "480p", "fit": "crop", "fps": 12}],
    }).json()
    assert batch["count"] == 1 and batch["outputs"][0]["ran"] is True


def test_security_traversal_and_safety_routes(client):
    tc, _ = client
    assert tc.post("/api/vyrola/projects", json={"id": "../evil", "title": "x"}).status_code == 400
    assert tc.get("/api/vyrola/queue/..%2Fevil").status_code in (400, 404)
    assert tc.post("/api/vyrola/singers", json={
        "id": "s1", "name": "Bad", "gender": "feminine",
        "appearance": "child porn exploit",
    }).status_code == 400
    assert tc.post("/api/vyrola/models/confirm", json={
        "model_id": "minimax_h3", "confirmed": True,
    }).status_code == 400
