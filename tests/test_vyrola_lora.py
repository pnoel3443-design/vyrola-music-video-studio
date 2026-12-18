"""Tests for Chantier 2 — LoRA Style Vyrola prep (registry, dataset QC, local caption, training guard, eval)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from mmv.vyrola.models_registry import (
    LORA_REGISTRY, apply_lora_trigger, list_loras, resolve_lora_for_engine,
)
from mmv.vyrola.video_engines.base import GenerationRequest
from mmv.vyrola.video_engines.fastmetal import plan_fastmetal_run
from mmv.vyrola.video_engines.fastwan import FastWanEngine
from mmv.vyrola.video_engines.sd_cpp import SdCppEngine
from mmv.vyrola.video_engines.wangp import WanGPEngine


def test_lora_registry_and_trigger_and_compatibility(tmp_path: Path):
    assert len(LORA_REGISTRY) >= 2
    p = apply_lora_trigger("silver car in showroom", "VYR_SHOWROOM_LUX")
    assert p.startswith("VYR_SHOWROOM_LUX, ")
    assert apply_lora_trigger(p, "VYR_SHOWROOM_LUX") == p  # idempotent

    # Disabled when empty or strength 0
    off = resolve_lora_for_engine(tmp_path, "", engine="fastwan")
    assert off["enabled"] is False and off["compatible"] is True
    zero = resolve_lora_for_engine(tmp_path, "vyrola_showroom_wan21_1_3b", engine="fastwan", mode="premium", strength=0.0)
    assert zero["enabled"] is False

    # Incompatible on FastMetal QAD and in TURBO mode
    fm = resolve_lora_for_engine(tmp_path, "vyrola_showroom_wan21_1_3b", engine="fastmetal", mode="premium")
    assert fm["compatible"] is False and fm["enabled"] is False
    tb = resolve_lora_for_engine(tmp_path, "vyrola_showroom_wan21_1_3b", engine="fastwan", mode="turbo")
    assert tb["compatible"] is False

    # Compatible on fastwan/premium, installed=False until .safetensors exists
    ok_missing = resolve_lora_for_engine(tmp_path, "vyrola_showroom_wan21_1_3b", engine="fastwan", mode="premium", prompt="car")
    assert ok_missing["compatible"] is True and ok_missing["installed"] is False and "VYR_SHOWROOM_LUX" in ok_missing["prompt"]

    lora_file = tmp_path / "vyrola" / "loras" / "vyrola_showroom_wan21_1_3b.safetensors"
    lora_file.parent.mkdir(parents=True, exist_ok=True)
    lora_file.write_bytes(b"0" * 4096)
    ok_inst = resolve_lora_for_engine(tmp_path, "vyrola_showroom_wan21_1_3b", engine="fastwan", mode="premium", strength=0.8)
    assert ok_inst["enabled"] is True and ok_inst["installed"] is True and ok_inst["strength"] == 0.8


def test_engine_lora_command_wiring(tmp_path: Path):
    lf = tmp_path / "style.safetensors"
    lf.write_bytes(b"1" * 2048)

    # FastMetal explicitly warns & says lora_supported=False
    pfm = plan_fastmetal_run(GenerationRequest(prompt="car", engine_options={"lora_path": str(lf)}), ram_gb=16.0)
    assert pfm["lora_supported"] is False and pfm["lora_warning"]

    # FastWan forwards --lora-path & --lora-strength
    fw = FastWanEngine()
    cmd, _ = fw.build_command(
        GenerationRequest(prompt="car", engine_options={"lora_path": str(lf), "lora_strength": 0.65}),
        model_path=str(tmp_path), model_key="fastwan21_1_3b",
    )
    assert "--lora-path" in cmd and str(lf.resolve()) in cmd and "0.65" in cmd

    # sd_cpp forwards --lora-model-dir & <lora:stem:weight>
    sc = SdCppEngine()
    sc_cmd = sc.build_command(
        GenerationRequest(prompt="car", output=str(tmp_path / "o.mp4"),
                          engine_options={"lora_path": str(lf), "lora_strength": 0.75}),
        sd_cli="sd-cli", diffusion_model=lf, text_encoder=lf, vae=lf,
        backend="metal", supports_fps=True,
    )
    assert "--lora-model-dir" in sc_cmd and str(tmp_path) in sc_cmd
    p_val = sc_cmd[sc_cmd.index("-p") + 1]
    assert "<lora:style:0.75>" in p_val

    # WanGP passes activated_loras in bridge payload
    wg = WanGPEngine()
    captured = {}
    def _fake_bridge(payload, timeout=0):
        captured.update(payload)
        return {"ok": False, "error": "stub"}
    with mock.patch.object(wg, "find_root", return_value=tmp_path), \
         mock.patch.object(wg, "_run_bridge", side_effect=_fake_bridge):
        wg.generate(GenerationRequest(prompt="car", engine_options={"lora_path": str(lf), "lora_strength": 0.5}))
    assert captured["settings"]["activated_loras"] == ["style.safetensors"]
    assert captured["settings"]["loras_multipliers"] == "0.50"


def test_prepare_dataset_refuses_missing_rights_and_flags_dark_and_dups(tmp_path: Path):
    from mmv.vyrola.montage import _ffmpeg
    ff = _ffmpeg()
    in_dir = tmp_path / "raw"
    out_dir = tmp_path / "ready"
    in_dir.mkdir()
    # 1. Valid bright textured clip (mandelbrot/testsrc)
    subprocess.run([ff, "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=16:duration=1.2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(in_dir / "a_good.mp4")], check=True)
    # 2. Exact duplicate of a_good (sorts after a_good)
    (in_dir / "b_dup.mp4").write_bytes((in_dir / "a_good.mp4").read_bytes())
    # 3. Missing DROITS
    (in_dir / "c_norights.mp4").write_bytes((in_dir / "a_good.mp4").read_bytes())
    # 4. Very dark clip with valid rights -> flagged
    subprocess.run([ff, "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=320x240:r=16:d=1.2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(in_dir / "d_dark.mp4")], check=True)
    manifest = {
        "clips": [
            {"file": "a_good.mp4", "source": "studio", "author": "alice", "DROITS": "cession signée", "license": "ok", "date": "2026-12-01"},
            {"file": "b_dup.mp4", "source": "studio", "author": "alice", "DROITS": "cession signée", "license": "ok", "date": "2026-12-01"},
            {"file": "c_norights.mp4", "source": "web", "author": "?", "DROITS": "", "license": "?", "date": "2026-12-01"},
            {"file": "d_dark.mp4", "source": "studio", "author": "alice", "DROITS": "cession signée", "license": "ok", "date": "2026-12-01"},
        ]
    }
    (in_dir / "dataset_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "tools/lora/prepare_dataset.py", "--input-dir", str(in_dir),
         "--output-dir", str(out_dir), "--width", "320", "--height", "192", "--fps", "16", "--frames", "17"],
        capture_output=True, text=True, check=True,
    )
    assert "DATASET_PREP_OK" in proc.stdout
    rep = json.loads((out_dir / "qc_report.json").read_text(encoding="utf-8"))
    by_file = {r["file"]: r for r in rep["clips"]}
    assert by_file["a_good.mp4"]["status"] in ("accepted", "flagged")
    assert by_file["b_dup.mp4"]["status"] == "rejected"
    assert by_file["c_norights.mp4"]["status"] == "rejected"
    assert by_file["d_dark.mp4"]["status"] == "flagged" and "trop_sombre" in by_file["d_dark.mp4"]["flags"]
    assert (out_dir / "qc_report.html").is_file()
    assert not (out_dir / "clips" / "c_norights.mp4").exists()


def test_caption_local_refuses_remote_url_and_writes_offline_template(tmp_path: Path):
    cdir = tmp_path / "clips"
    cdir.mkdir()
    (cdir / "shot1.mp4").write_bytes(b"fake")
    bad = subprocess.run(
        [sys.executable, "tools/lora/caption_local.py", "--clips-dir", str(cdir),
         "--ollama-url", "https://example.com/api/generate"],
        capture_output=True, text=True,
    )
    assert bad.returncode != 0 and "non locale" in bad.stderr.lower()

    ok = subprocess.run(
        [sys.executable, "tools/lora/caption_local.py", "--clips-dir", str(cdir),
         "--trigger", "VYR_SHOWROOM_LUX", "--offline-template", "luxury car shot {stem}"],
        capture_output=True, text=True, check=True,
    )
    assert "CAPTION_OK" in ok.stdout
    txt = (cdir / "shot1.txt").read_text(encoding="utf-8")
    assert txt.startswith("VYR_SHOWROOM_LUX, luxury car shot shot1")


def test_train_launcher_guards_and_eval_lora_and_api(tmp_path: Path):
    out = tmp_path / "train"
    # Full without short-test receipt MUST fail
    r_full = subprocess.run(
        [sys.executable, "tools/lora/train_wan_runpod.py", "--mode", "full", "--output-dir", str(out), "--dry-run"],
        capture_output=True, text=True,
    )
    assert r_full.returncode == 3

    # Short-test dry-run prints JSON cost estimate
    r_st = subprocess.run(
        [sys.executable, "tools/lora/train_wan_runpod.py", "--mode", "short-test", "--output-dir", str(out), "--dry-run"],
        capture_output=True, text=True, check=True,
    )
    assert "DRY_RUN_OK" in r_st.stdout and "estimated_usd" in r_st.stdout

    # Without --confirm-spend refuses execution
    r_nc = subprocess.run(
        [sys.executable, "tools/lora/train_wan_runpod.py", "--mode", "short-test", "--output-dir", str(out)],
        capture_output=True, text=True,
    )
    assert r_nc.returncode == 5

    # eval_lora dry-run writes JSON + HTML with 3 prompts
    ev = tmp_path / "eval.json"
    subprocess.run(
        [sys.executable, "tools/lora/eval_lora.py", "--lora", str(tmp_path / "x.safetensors"),
         "--dry-run", "--out", str(ev)], check=True, capture_output=True,
    )
    assert len(json.loads(ev.read_text())["prompts"]) == 3 and ev.with_suffix(".html").is_file()

    # API routes
    from webapp.mondo_web import create_app
    client = TestClient(create_app(home=tmp_path, test_hosts=True))
    res = client.get("/api/vyrola/loras?engine=fastmetal&mode=premium")
    assert res.status_code == 200 and all(not x["compatible"] for x in res.json()["loras"])
    prev = client.post("/api/vyrola/loras/preview", json={"lora_id": "vyrola_showroom_wan21_1_3b", "engine": "fastwan", "mode": "premium", "prompt": "coupe"})
    assert prev.status_code == 200 and prev.json()["prompt"].startswith("VYR_SHOWROOM_LUX, ")
