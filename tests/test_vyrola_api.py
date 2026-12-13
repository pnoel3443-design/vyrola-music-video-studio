"""Vyrola API integration tests against the real FastAPI app (no network)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from vyrola_fixtures import write_test_song


@pytest.fixture()
def client(tmp_path):
    """Build the studio app against a temp home (hosts allowed for TestClient)."""
    from webapp.mondo_web import create_app
    app = create_app(home=tmp_path, test_hosts=True)
    with TestClient(app) as test_client:
        yield test_client


def test_i18n_endpoint(client):
    response = client.get("/api/vyrola/i18n?lang=fr")
    assert response.status_code == 200
    data = response.json()
    assert data["lang"] == "fr"
    assert data["strings"]["nav.video"] == "Clip musical"


def test_static_assets_served(client):
    assert client.get("/vyrola.css").status_code == 200
    assert client.get("/js/i18n.js").status_code == 200
    assert client.get("/js/scenario.js").status_code == 200
    assert b"initI18n" in client.get("/js/i18n.js").content


def test_singer_lifecycle_over_http(client):
    created = client.post("/api/vyrola/singers", json={
        "id": "nova-lane", "name": "Nova Lane", "gender": "feminine",
        "appearance": "silver-blue eyes, long dark hair",
        "voice": {"timbre": "mezzo", "range": "A3-E5", "language": "French"},
    })
    assert created.status_code == 200
    assert client.get("/api/vyrola/singers").json()["singers"][0]["id"] == "nova-lane"

    # Reference image upload and fetch.
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
    uploaded = client.post("/api/vyrola/singers/nova-lane/references",
                           files={"file": ("face.png", png, "image/png")})
    assert uploaded.status_code == 200
    fetched = client.get("/api/vyrola/singers/nova-lane/references/face.png")
    assert fetched.status_code == 200 and fetched.content == png

    patched = client.put("/api/vyrola/singers/nova-lane", json={"name": "Nova Lane II"})
    assert patched.json()["name"] == "Nova Lane II"
    assert client.delete("/api/vyrola/singers/nova-lane").status_code == 200
    assert client.get("/api/vyrola/singers").json()["singers"] == []


def test_singer_validation_over_http(client):
    bad = client.post("/api/vyrola/singers", json={"id": "x", "name": "N", "gender": "robot", "appearance": "y"})
    assert bad.status_code == 400
    missing_appearance = client.post("/api/vyrola/singers", json={"id": "x", "name": "N", "gender": "neutral"})
    assert missing_appearance.status_code == 400


def test_analyze_scenario_flow_over_http(client, tmp_path):
    song_path = write_test_song(tmp_path / "uploads" / "song.wav", seconds=4.0)
    assert song_path.is_file()          # the fixture wrote into the app's uploads dir

    analysed = client.post("/api/vyrola/analyze", json={"song": "song.wav", "lyrics": "love shine light"})
    assert analysed.status_code == 200
    payload = analysed.json()
    assert payload["cached"] is False
    analysis_id = payload["id"]
    assert payload["analysis"]["beats"] > 0

    cached = client.post("/api/vyrola/analyze", json={"song": "song.wav", "lyrics": "love shine light"})
    assert cached.json()["cached"] is True

    scenario = client.post("/api/vyrola/scenario", json={
        "analysis_id": analysis_id, "title": "Neon Sky", "seed": 7, "use_ollama": False,
    })
    assert scenario.status_code == 200
    data = scenario.json()
    assert data["scenario"]["scene_count"] >= 1
    assert data["scenario"]["generator"] == "deterministic"
    scenario_id = data["id"]

    rerolled = client.post("/api/vyrola/scenario/scene", json={"scenario_id": scenario_id, "index": 0, "seed": 3})
    assert rerolled.status_code == 200
    assert rerolled.json()["scenario"]["scenes"][0].get("regenerated") is True

    listed = client.get("/api/vyrola/scenarios").json()["scenarios"]
    assert listed and listed[0]["id"] == scenario_id


def test_estimate_and_diagnostics_over_http(client):
    estimate = client.post("/api/vyrola/estimate", json={"duration_seconds": 15.0, "backend": "local_h3"})
    assert estimate.status_code == 200
    assert estimate.json()["cost_estimate"]["total"] == 0.0

    diagnostics = client.get("/api/vyrola/diagnostics")
    assert diagnostics.status_code == 200
    report = diagnostics.json()
    assert report["checks"] and "suggested_actions" in report

    matrix = client.get("/api/vyrola/engine-matrix?platform=mac").json()["engines"]
    assert any(entry["task"] == "video" for entry in matrix)
    assert all("evidence" in entry for entry in matrix)


def test_export_over_http_dry_run(client, tmp_path):
    uploads = tmp_path / "uploads"
    uploads.mkdir(exist_ok=True)
    source = uploads / "clip.mp4"
    source.write_bytes(b"\x00" * 32)
    # Phase 3: AI-content exports require the honest pre-export attestation.
    gated = client.post("/api/vyrola/export", json={"source": "uploads/clip.mp4", "aspect": "4:5", "dry_run": True})
    assert gated.status_code == 400
    response = client.post("/api/vyrola/export", json={"source": "uploads/clip.mp4", "aspect": "4:5",
                                                       "dry_run": True, "attested": True})
    assert response.status_code == 200
    result = response.json()
    assert result["dry_run"] is True
    assert any("scale=1080:1350" in part for part in result["command"])

    denied = client.post("/api/vyrola/export", json={"source": "../etc/passwd", "dry_run": True, "attested": True})
    assert denied.status_code == 400


def test_ollama_status_endpoint(client, monkeypatch):
    from mmv.vyrola import ollama

    def refuse(request, timeout=None):
        raise OSError("connection refused")
    monkeypatch.setattr(ollama.urllib.request, "urlopen", refuse)
    status = client.get("/api/vyrola/ollama").json()
    assert status["available"] is False
