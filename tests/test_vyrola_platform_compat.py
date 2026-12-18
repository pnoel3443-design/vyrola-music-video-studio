"""Tests for Chantier 3 — Dual-platform compatibility (Windows + NVIDIA & Mac), paths, diagnostics."""
from __future__ import annotations

import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from mmv.vyrola import diagnostics, engine_matrix, platform_compat


def test_path_safety_spaces_accents_and_long_paths():
    ok = platform_compat.check_path_safety(r"C:\vyrola\proj", assume_windows=True)
    assert ok["ok"] and not ok["warnings"]
    sp = platform_compat.check_path_safety(r"C:\Users\Élodie\Mes Vidéos\été 2026", assume_windows=True)
    assert sp["has_spaces"] and sp["has_non_ascii"] and len(sp["warnings"]) >= 2
    lng = platform_compat.check_path_safety("C:\\" + "a" * 250, assume_windows=True)
    assert lng["long_path_risk"] is True and lng["ok"] is False


def test_nvidia_readiness_tiers_and_fallback():
    none = platform_compat.evaluate_nvidia_readiness({"has_nvidia": False})
    assert not none["compatible"] and none["fallback_engine"] == "ffmpeg_motion"
    low = platform_compat.evaluate_nvidia_readiness({"has_nvidia": True, "vram_gb": 6.0, "compute_sm": 86})
    assert not low["compatible"] and low["fallback_engine"] == "ffmpeg_motion"
    old = platform_compat.evaluate_nvidia_readiness({"has_nvidia": True, "vram_gb": 12.0, "compute_sm": 61})
    assert not old["compatible"]
    mid = platform_compat.evaluate_nvidia_readiness({"has_nvidia": True, "vram_gb": 12.0, "compute_sm": 86, "driver_version": "560.94", "cuda_version": "12.6"})
    assert mid["compatible"] and mid["precision"] == "bf16"
    hi = platform_compat.evaluate_nvidia_readiness({"has_nvidia": True, "vram_gb": 24.0, "compute_sm": 89, "driver_version": "565.0", "cuda_version": "12.6"})
    assert hi["compatible"] and hi["precision"] == "fp8" and hi["supports_fp8"] is True


def test_compatibility_matrix_and_engine_matrix_and_diagnostics(tmp_path: Path):
    rows = platform_compat.compatibility_matrix()
    assert len(rows) >= 15
    for r in rows:
        for col in ("mac_m2_16gb", "windows_nvidia", "linux_cpu_sandbox"):
            assert r[col] in platform_compat.VALID_STATUSES, (r, col)
    names = " ".join(e["engine"] for e in engine_matrix.matrix()).lower()
    for token in ("fastmetal", "fastwan", "stable-diffusion.cpp", "wangp", "lightx2v"):
        assert token in names
    diag = diagnostics.run_diagnostics(home=tmp_path)
    assert "nvidia_readiness" in diag and "path_safety" in diag
    assert "nvidia_driver_version" in diag["gpu"] and "nvidia_cuda_version" in diag["gpu"]


def test_ffmpeg_handles_spaces_and_accents_and_api(tmp_path: Path):
    from mmv.vyrola.montage import _ffmpeg
    d = tmp_path / "scène été 2026"
    d.mkdir()
    out = d / "sortie finale accentuée.mp4"
    subprocess.run(
        [_ffmpeg(), "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=160x90:d=0.5:r=16",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out)], check=True,
    )
    assert out.is_file() and out.stat().st_size > 200

    from webapp.mondo_web import create_app
    client = TestClient(create_app(home=tmp_path, test_hosts=True))
    res = client.get("/api/vyrola/platform/compatibility")
    assert res.status_code == 200
    body = res.json()
    assert len(body["matrix"]) >= 15 and "nvidia_readiness" in body
