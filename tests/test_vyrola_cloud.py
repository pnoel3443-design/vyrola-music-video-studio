"""Tests for Chantier 4 — Optional cloud render (OFF by default, consent gate, secret masking, resume)."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from mmv.vyrola import cloud_render


def test_cloud_off_by_default_and_secret_never_leaked(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("RUNPOD_API_KEY", raising=False)
    st = cloud_render.get_status(tmp_path)
    assert st["enabled"] is False and st["mode"] == "local_only" and st["key_configured"] is False
    assert st["exposes_app_to_internet"] is False and st["accounts_or_payments"] is False

    secret = "rpa_SUPER_SECRET_TEST_KEY_9876"
    updated = cloud_render.update_settings(tmp_path, {"enabled": True, "api_key": secret, "pod_url": "https://pod.example.com"})
    assert updated["enabled"] is True and updated["key_configured"] is True
    assert updated["key_masked"] == "****9876"
    assert secret not in str(updated)
    cfg_txt = (tmp_path / "vyrola" / "cloud-settings.json").read_text(encoding="utf-8")
    assert secret not in cfg_txt


def test_cloud_consent_gate_and_idempotent_resume_and_api(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("RUNPOD_API_KEY", raising=False)
    from webapp.mondo_web import create_app
    client = TestClient(create_app(home=tmp_path, test_hosts=True))

    # Disabled by default -> 403
    r_off = client.post("/api/vyrola/cloud/jobs", json={"project_id": "p1", "scene_ids": ["s1", "s2"], "explicit_consent": True})
    assert r_off.status_code == 403

    # Estimate works even when disabled
    r_est = client.post("/api/vyrola/cloud/estimate", json={"scene_count": 4, "seconds_per_scene": 5.0, "gpu_tier": "a40_48gb"})
    assert r_est.status_code == 200 and r_est.json()["estimated_usd"] > 0 and "data_sent" in r_est.json()

    # Enable + save key
    secret = "rpa_LIVE_SECRET_4321"
    r_set = client.post("/api/vyrola/cloud/settings", json={"enabled": True, "api_key": secret})
    assert r_set.status_code == 200 and secret not in r_set.text and r_set.json()["key_masked"] == "****4321"

    # Without explicit_consent -> 403
    r_nc = client.post("/api/vyrola/cloud/jobs", json={"project_id": "p1", "scene_ids": ["s1", "s2"], "explicit_consent": False})
    assert r_nc.status_code == 403

    # Create job skipping already completed s1
    r_ok = client.post("/api/vyrola/cloud/jobs", json={
        "project_id": "p1", "scene_ids": ["s1", "s2", "s3"], "completed_scene_ids": ["s1"], "explicit_consent": True,
    })
    assert r_ok.status_code == 200
    j1 = r_ok.json()
    assert j1["remaining_scene_ids"] == ["s2", "s3"] and j1["network_dispatched"] is False
    assert secret not in r_ok.text
    jfile = (tmp_path / "vyrola" / "cloud-jobs" / f"{j1['job_id']}.json").read_text(encoding="utf-8")
    assert secret not in jfile

    # Idempotent resume with s2 now completed -> same job_id, only s3 remaining
    r_res = client.post("/api/vyrola/cloud/jobs", json={
        "project_id": "p1", "scene_ids": ["s1", "s2", "s3"], "completed_scene_ids": ["s2"], "explicit_consent": True,
    })
    assert r_res.status_code == 200
    j2 = r_res.json()
    assert j2["job_id"] == j1["job_id"] and j2["resumed"] is True and j2["remaining_scene_ids"] == ["s3"]

    # Cancel job
    r_can = client.post(f"/api/vyrola/cloud/jobs/{j1['job_id']}/cancel")
    assert r_can.status_code == 200 and r_can.json()["status"] == "cancelled"
