"""Comprehensive regression & contract tests for VYROLA ULTIMATE V2 optimization mission."""
from __future__ import annotations

import ast
import hashlib
import re
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from mmv.nexora import resources as nx_res
from mmv.vyrola import (
    content_factory,
    continuity,
    hybrid_video,
    image_gen,
    models_registry,
    ollama,
    perf_profile,
    prompt_optimizer,
    publish_copy,
    scenario,
    smart_install,
    viral_recreate,
    watermark,
)
from mmv.vyrola.i18n import STRINGS
from mmv.vyrola.video_engines import base as ve_base
from mmv.vyrola.video_engines import fastmetal, fastmetal_preencode
from webapp.mondo_web import create_app

REPO = Path(__file__).resolve().parent.parent
CAR_BRIEF = (
    "Une vidéo publicitaire photoréaliste d'une voiture de sport argentée dans un showroom "
    "en marbre de luxe, reflets naturels, mouvement caméra lent, sans texte, sans logo, sans narration."
)


# ------------------------------------------------------------------ Phase 1: Smart AI Engine V2
def test_memory_pressure_classification_and_recommendation():
    assert nx_res.classify_memory_pressure(None, 0) == "unknown"
    assert nx_res.classify_memory_pressure(60.0, 200.0) == "normal"
    assert nx_res.classify_memory_pressure(32.0, 500.0) == "warn"
    assert nx_res.classify_memory_pressure(27.0, 5654.0) == "critical"

    rec = nx_res.smart_ram_recommendation(
        ram_gb=16.0, is_apple_silicon=True, free_ram_pct=27.0, swap_used_mb=5654.0,
    )
    assert rec["memory_architecture"] == "unified"
    assert rec["memory_pressure"] == "critical"
    assert rec["memory_warning_fr"] and "5654" in rec["memory_warning_fr"]


def test_ollama_exact_tag_matching_and_license_audit():
    installed = ["library/qwen2.5:3b-instruct-q4_K_M", "llama3.2:latest"]
    assert ollama.has_model(installed, "qwen2.5:3b") is True
    assert ollama.has_model(installed, "Qwen2.5:3B") is True
    assert ollama.has_model(installed, "qwen2.5:7b") is False
    assert ollama.has_model(installed, "qwen2.5:32b") is False
    assert ollama.has_model(installed, "llama3.2:latest") is True

    assert ollama.model_license_info("qwen2.5:3b")["commercial_status"] == "non_commercial"
    assert ollama.model_license_info("qwen2.5:72b")["commercial_status"] == "non_commercial"
    assert ollama.model_license_info("qwen3:4b")["commercial_status"] == "ok"
    assert ollama.model_license_info("qwen2.5:7b")["commercial_status"] == "ok"
    assert ollama.model_license_info("qwen2.5:1.5b")["commercial_status"] == "ok"


def test_models_registry_commercial_license_accuracy(tmp_path: Path):
    by_id = {m["id"]: m for m in models_registry.list_models(tmp_path)["models"]}
    assert by_id["qwen25_3b_ollama"]["commercial_status"] == "non_commercial"
    assert "non-commercial" in by_id["qwen25_3b_ollama"]["license"].lower()
    assert by_id["qwen3_4b_ollama"]["commercial_status"] == "ok"
    assert "Apache-2.0" in by_id["qwen3_4b_ollama"]["license"]
    assert by_id["qwen25_7b_ollama"]["commercial_status"] == "ok"
    assert by_id["qwen25_1_5b_ollama"]["commercial_status"] == "ok"
    assert by_id["wan22_ti2v_5B"]["commercial_status"] == "verify"
    assert "Community License 2.0" in by_id["wan22_ti2v_5B"]["license"]


def test_smart_install_exposes_unified_memory_on_apple_silicon(monkeypatch, tmp_path: Path):
    fake_diag = {
        "ram_gb": 16.0, "free_ram_gb": 4.3, "disk_free_gb": 80.0,
        "memory_pressure": {"level": "critical", "free_ram_pct": 27.0, "swap_used_mb": 5654.0},
        "gpu": {"apple_silicon": True, "nvidia_vram_gb": 0.0, "amd_vram_gb": 0.0},
        "ollama": {"available": False, "running": False, "binary_installed": True, "models": ["qwen2.5:3b"]},
    }
    monkeypatch.setattr(smart_install, "machine_profile", lambda _rep=None: {"family": "mac_apple_silicon", "system": "Darwin", "machine": "arm64"})
    plan = smart_install.build_install_plan(tmp_path, report=fake_diag)
    assert plan["memory_architecture"] == "unified"
    assert plan["unified_memory_gb"] == 16.0
    assert plan["vram_gb"] is None
    assert plan["ollama_running"] is False
    assert "qwen2.5:3b" in plan["ollama_models"]
    rec_ids = {m["id"]: m for m in plan["recommended_models"]}
    assert rec_ids["qwen25_3b_ollama"]["already_present"] is True
    assert "non commercial" in rec_ids["qwen25_3b_ollama"]["status_fr"].lower()


def test_fastmetal_plan_adapts_across_tiers_modes_and_pressure():
    eng = fastmetal.FastMetalEngine()
    avail_both = ["FastMetal-1.3B-QAD", "FastMetal-5B-QAD"]
    avail_5b = ["FastMetal-5B-QAD"]

    # Real user case: M2 Air 16 GB, 27% free, 5654 MB swap, Auto, 720p, 2.5s
    req = ve_base.GenerationRequest(prompt="silver sports car", seconds=2.5, aspect="16:9", resolution="720p", mode="auto")
    p_crit_both = fastmetal.plan_fastmetal_run(req, ram_gb=16.0, available_models=avail_both, pressure_level="critical", free_ram_pct=27.0, swap_used_mb=5654.0)
    assert p_crit_both["model_key"] == "fastmetal_1_3b"
    assert (p_crit_both["width"], p_crit_both["height"]) == (640, 352)
    assert p_crit_both["fast_rife"] is True
    assert p_crit_both["compile_dit"] is False
    assert p_crit_both["adjustments_fr"]

    p_crit_5b = fastmetal.plan_fastmetal_run(req, ram_gb=16.0, available_models=avail_5b, pressure_level="critical", free_ram_pct=27.0, swap_used_mb=5654.0)
    assert p_crit_5b["model_key"] == "fastmetal_5b"
    assert (p_crit_5b["width"], p_crit_5b["height"]) == (640, 352)
    assert p_crit_5b["compile_dit"] is False
    assert p_crit_5b["fast_rife"] is True
    cmd_crit = eng.build_command(req, model_root="/tmp/FastMetal-5B-QAD", model_key="fastmetal_5b", ram_gb=16.0, pressure_level="critical")
    assert "--compile" not in cmd_crit
    assert "--fast" in cmd_crit
    assert cmd_crit[cmd_crit.index("--width") + 1] == "640"

    # Calm 16 GB Auto 720p -> 832x480 + RIFE 2x (NOT 1280x704!)
    p_calm_16 = fastmetal.plan_fastmetal_run(req, ram_gb=16.0, available_models=avail_5b, pressure_level="normal")
    assert (p_calm_16["width"], p_calm_16["height"]) == (832, 480)
    assert p_calm_16["fast_rife"] is True

    # 36 GB Pro/Max Premium -> full 1280x704 native, no RIFE, compiled
    req_pro = ve_base.GenerationRequest(prompt="silver sports car", seconds=3.0, aspect="16:9", resolution="720p", mode="premium")
    p_pro = fastmetal.plan_fastmetal_run(req_pro, ram_gb=36.0, available_models=avail_5b, pressure_level="normal")
    assert p_pro["model_key"] == "fastmetal_5b"
    assert p_pro["width"] == 1280 and p_pro["height"] == 704
    assert p_pro["fast_rife"] is False
    assert p_pro["compile_dit"] is True


def test_fastmetal_log_parser_and_flag_inspector(tmp_path: Path):
    assert fastmetal.parse_fastmetal_log_line("[wan22 fast] generating 33 frames, RIFE 2x -> 61")["phase"] == "fast_plan"
    pe_hit = fastmetal.parse_fastmetal_log_line("[5B] prompt encoded (cached) in 0.12s")
    assert pe_hit["cache_hit"] is True and pe_hit["pct"] == 20
    pe_miss = fastmetal.parse_fastmetal_log_line("[5B] prompt encoded in 18.4s")
    assert pe_miss["cache_hit"] is False
    assert fastmetal.parse_fastmetal_log_line("[5B] DiT loaded in 4.2s")["phase"] == "denoise"
    st = fastmetal.parse_fastmetal_log_line("denoise step 2/3 complete")
    assert st["step"] == 2 and st["steps_total"] == 3 and st["pct_source"] == "step_exact"
    assert fastmetal.parse_fastmetal_log_line("[5B] denoise 3 steps in 42.1s, peak 7.9 GiB")["phase"] == "decode"
    assert fastmetal.parse_fastmetal_log_line("[5B] decoded via taehv in 1.9s")["phase"] == "post"

    fake_script = tmp_path / "mlx_wan22_generate.py"
    fake_script.write_text('parser.add_argument("--prompt-cache")\nparser.add_argument("--fast")\n', encoding="utf-8")
    flags = fastmetal.inspect_script_flags(fake_script)
    assert "--prompt-cache" in flags and "--fast" in flags and "--compile" not in flags


def test_fastmetal_preencode_worker_matches_upstream_contract():
    worker = fastmetal_preencode._WORKER_SCRIPT
    ast.parse(worker)
    assert "text_encoder_fingerprint(model_root)" in worker
    assert "text_encoder_fingerprint(str(" not in worker
    assert "save_prompt_cache(cpath, arr, fp)" in worker
    assert "extra=" not in worker
    assert "low_cpu_mem_usage=True" in worker
    assert "new_zeros(max_seq - u.size(0)" in worker
    assert "torch.stack(" in worker


def test_perf_profile_buckets_and_localized_labels(tmp_path: Path):
    perf_profile.record_measurement(
        tmp_path, "fastmetal",
        {"wall_clock_seconds": 35.7, "prompt_cache_hit": False, "model_key": "fastmetal_1_3b", "num_frames": 61, "rife_enabled": True, "compile_enabled": False},
        resolution="640x352", mode="auto",
    )
    est = perf_profile.estimate_scene_seconds(tmp_path, "fastmetal", resolution="640x352", mode="auto", run_kind="new_prompt", model_key="fastmetal_1_3b", frames=61, rife=True, compile_dit=False)
    assert est["measured"] is True
    assert est["median_seconds"] == 35.7
    assert est["confidence"] == "low"
    assert est["run_kind_label_fr"] == "Nouveau prompt (cache froid)"


# ------------------------------------------------------------------ Phase 2: Prompts, Continuity & Image First
def test_prompt_optimizer_and_scenario_sports_car_no_humans_no_narration():
    info = prompt_optimizer.detect_subject_and_constraints(CAR_BRIEF)
    assert info["subject"] == "vehicle"
    assert info["has_humans"] is False
    assert {"no_text", "no_logo", "no_narration", "slow_camera"} <= set(info["constraints"])

    opt = prompt_optimizer.optimize_prompt(CAR_BRIEF, engine="fastmetal", camera="fast dolly-in")
    assert opt["supports_negative"] is False
    assert opt["negative_prompt"] == ""
    low = opt["prompt"].lower()
    assert "fast dolly" not in low
    assert "fictional adult" not in low
    assert "wardrobe" not in low and "hairstyle" not in low

    for img_eng in ("flux2_klein_4b", "z_image_turbo"):
        assert prompt_optimizer.optimize_prompt(CAR_BRIEF, engine=img_eng)["supports_negative"] is False

    scn = scenario.build_simple_scenario(
        title="Sports Car", description=CAR_BRIEF, project_type="pub",
        duration_seconds=5.0, scene_seconds=2.5, language="fr",
    )
    assert scn["scene_count"] == 2
    assert all(sc["duration"] == 2.5 for sc in scn["scenes"])
    assert all(sc["narration"] == "" for sc in scn["scenes"])
    assert len({sc["scene_id"] for sc in scn["scenes"]}) == 2
    for sc in scn["scenes"]:
        pl = sc["prompt"].lower()
        assert "fictional adult" not in pl
        assert "wardrobe" not in pl and "hairstyle" not in pl
        assert "video scene (" not in pl

    cont = continuity.check_continuity(scn)
    aspects = {c["aspect"] for c in cont["checks"]}
    assert "finish" in aspects and "lighting" in aspects
    assert "face" not in aspects and "hair" not in aspects and "clothes" not in aspects
    assert cont["visual_checked"] is False
    assert "honesty_note_fr" in cont


def test_scene_ids_stay_unique_after_duplicate_and_add():
    scn = scenario.build_simple_scenario(title="Test", description="A luxury watch on dark slate", duration_seconds=6.0, scene_seconds=3.0)
    scenario.duplicate_scene(scn, 0)
    scenario.add_scene(scn, 2)
    ids = [s["scene_id"] for s in scn["scenes"]]
    assert len(ids) == 4 and len(set(ids)) == 4


def test_image_validation_and_hybrid_strict_t2v_gating(tmp_path: Path):
    black = tmp_path / "black.png"
    Image.new("RGB", (512, 512), (0, 0, 0)).save(black)
    vb = image_gen.validate_image_composition(black)
    assert vb["ok"] is True and vb["quality_ok"] is False

    crisp = tmp_path / "crisp.png"
    im = Image.new("RGB", (512, 512), (120, 140, 160))
    for x in range(0, 512, 16):
        for y in range(0, 512, 16):
            if (x // 16 + y // 16) % 2 == 0:
                im.paste((240, 60, 80), (x, y, x + 16, y + 16))
    im.save(crisp)
    vc = image_gen.validate_image_composition(crisp)
    assert vc["ok"] is True and vc["quality_ok"] is True

    fm_only = [{"name": "fastmetal", "installed": True, "models": ["FastMetal-5B-QAD"]}]
    plan_img = hybrid_video.plan_scene_strategy({"image_file": "car.png"}, video_statuses=fm_only, image_status={"available": False})
    assert plan_img["engine"] != "fastmetal" and plan_img["is_ai_video"] is False
    plan_t2i = hybrid_video.plan_scene_strategy({"preferred_strategy": "t2i_to_i2v"}, video_statuses=fm_only, image_status={"available": True})
    assert plan_t2i["engine"] == "ffmpeg_motion" and plan_t2i["is_ai_video"] is False


# ------------------------------------------------------------------ Phase 3: Publish Copy, Watermark & Viral
def test_publish_copy_no_vyrola_and_no_prompt_echo():
    for plat in ("youtube", "tiktok", "instagram", "linkedin", "x"):
        for lang in ("fr", "en"):
            res = publish_copy.generate_publish_copy(brief=CAR_BRIEF, title="Sports Car", platform=plat, language=lang, use_ollama=False)
            assert res["title"] and res["description"]
            assert "#vyrola" not in res["hashtags_text"].lower()
            assert "sans texte" not in res["description"].lower()
            assert "sans narration" not in res["description"].lower()
            assert len(res["hashtags"]) == len({t.lower() for t in res["hashtags"]})
    # Independent content language
    es = publish_copy.generate_publish_copy(brief="Reloj de lujo", platform="instagram", language="es", use_ollama=False)
    assert es["language"] == "es"
    # Content factory also drops #vyrola
    for p in content_factory.PRESETS.values():
        assert all(t.lower() != "#vyrola" for t in p["tags_fr"] + p["tags_en"])


def test_watermark_stamp_and_deterministic_schedule(tmp_path: Path):
    stamp, sw, sh = watermark.render_watermark_png(tmp_path / "wm.png", text="@studio", video_width=1280, video_height=720)
    assert stamp.is_file() and sw > 0 and sh > 0
    s1 = watermark.build_schedule("random", duration=12.0, interval_s=3.0, seed=99)
    s2 = watermark.build_schedule("random", duration=12.0, interval_s=3.0, seed=99)
    assert s1 == s2 and len(s1) >= 4
    for mode in watermark.WATERMARK_MODES:
        x_expr, y_expr = watermark.overlay_expressions(mode, vw=1280, vh=720, sw=sw, sh=sh, duration=10.0)
        assert x_expr and y_expr


def test_viral_recreate_requires_rights_attestation():
    fake_an = {"duration": 6.0, "aspect": "9:16", "pacing": "medium", "hook_seconds": 2.0, "shots": [
        {"start": 0.0, "end": 2.0, "duration": 2.0, "role": "hook"},
        {"start": 2.0, "end": 6.0, "duration": 4.0, "role": "outro"},
    ]}
    with pytest.raises(ValueError):
        viral_recreate.build_recreation_storyboard(fake_an, original_topic="My new espresso machine", rights_attested=False)
    out = viral_recreate.build_recreation_storyboard(fake_an, original_topic="My new espresso machine", rights_attested=True, language="en")
    assert out["original_work"] is True and out["scenario"]["scene_count"] == 2
    assert out["scenario"]["scenes"][0]["duration"] == 2.0


# ------------------------------------------------------------------ Phase 4: API & Frontend Integrity
def test_new_api_routes_and_partial_export_guard(tmp_path: Path):
    app = create_app(home=tmp_path, test_hosts=True)
    client = TestClient(app)

    r_prog = client.get("/api/vyrola/engines/active-progress")
    assert r_prog.status_code == 200 and "active" in r_prog.json()

    r_plan = client.post("/api/vyrola/engines/fastmetal/plan", json={"ram_gb": 16, "mode": "auto", "resolution": "720p", "pressure_level": "critical", "free_ram_pct": 27, "swap_used_mb": 5654})
    assert r_plan.status_code == 200 and r_plan.json()["compile_dit"] is False

    r_copy = client.post("/api/vyrola/publish-copy", json={"brief": CAR_BRIEF, "platform": "youtube", "language": "fr", "use_ollama": False})
    assert r_copy.status_code == 200 and "#vyrola" not in r_copy.json()["hashtags_text"].lower()

    r_wm = client.post("/api/vyrola/watermark/schedule", json={"mode": "dynamic", "duration": 10})
    assert r_wm.status_code == 200 and len(r_wm.json()["schedule"]) >= 3

    # Partial export guard rejects unapproved partial export
    exp_dir = tmp_path / "vyrola" / "exports"
    exp_dir.mkdir(parents=True, exist_ok=True)
    dummy = exp_dir / "clip.mp4"
    dummy.write_bytes(b"fake")
    r_block = client.post("/api/vyrola/export", json={
        "source": "vyrola/exports/clip.mp4", "aspect": "16:9", "quality": "720p",
        "attested": True, "expected_scenes": 3, "rendered_scenes": 1, "allow_partial": False,
    })
    assert r_block.status_code == 400 or r_block.status_code == 422


def test_frontend_ui_invariants_and_i18n_parity():
    html = (REPO / "webapp" / "index.html").read_text(encoding="utf-8")
    css = (REPO / "webapp" / "nexora.css").read_text(encoding="utf-8")
    js = (REPO / "webapp" / "js" / "home.js").read_text(encoding="utf-8")
    marker = '<div id="nx-studio" hidden>'
    head, tail = html.split(marker, 1)

    orig_tail = subprocess.check_output(["git", "show", "e8c30e41:webapp/index.html"], cwd=str(REPO), text=True).split(marker, 1)[1]
    assert hashlib.sha256(tail.encode()).hexdigest() == hashlib.sha256(orig_tail.encode()).hexdigest()

    head_ids = re.findall(r'\bid="([^"]+)"', head)
    assert len(head_ids) == len(set(head_ids))
    assert not (set(head_ids) & set(re.findall(r'\bid="([^"]+)"', tail)))

    assert ".nx-modal .nx-btn-primary" in css
    assert 'id="nx-creation-return"' in head
    assert "#VYROLA" not in head and "#VYROLA" not in js
    assert "Changer la langue / Switch language" not in head
    assert "smart_crop" in head and "nx-wm-overlay" in head
    assert set(STRINGS["en"]) == set(STRINGS["fr"])
