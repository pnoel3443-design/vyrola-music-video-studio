"""Comprehensive Lot B regression & contract tests (covering all 14 real Mac M2 defects)."""
from __future__ import annotations

import hashlib
import io
import os
import re
import stat
import sys
import time
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from mmv.storage import Storage
from mmv.vyrola import (
    continuity,
    continuity_pipeline,
    demo_sitevoryx,
    export,
    magic_image_engine as mie,
    profiler,
    prompt_optimizer,
    publish_copy,
    reference_library,
    scenario,
    social_publish,
    watermark,
)
from mmv.vyrola.video_engines import fastmetal, smart_select_pipeline
from mmv.vyrola.video_engines.fastmetal_worker import FastMetalWorkerClient, FastMetalWorkerState
from webapp.vyrola_routes import install_musicless_routes, install_phase4_routes, install_phase5_routes, install_vyrola_routes

ROOT = Path(__file__).resolve().parents[1]
CAR_BRIEF = (
    "Voiture de sport coupé argent dans un showroom minimaliste, "
    "mouvement lent, sans personne, sans texte, sans logo, sans narration"
)


def _make_app(tmp_path: Path) -> TestClient:
    store = Storage(tmp_path)
    app = FastAPI()
    install_vyrola_routes(app, store)
    install_phase4_routes(app, store)
    install_musicless_routes(app, store)
    install_phase5_routes(app, store)
    return TestClient(app)


# --- Phase 1: Profiler ------------------------------------------------------

def test_lot_b_profiler_persists_cold_warm_successive(tmp_path: Path):
    mk = f"test_model_{time.time_ns()}"
    assert profiler.classify_run_kind(mk) == "cold"
    assert profiler.classify_run_kind(mk) == "warm"
    assert profiler.classify_run_kind(mk) == "successive"
    sp = profiler.StageProfiler(home=tmp_path, run_id="run-a", kind="video", model_key=mk, run_kind="cold", meta={"engine": "fastmetal_5b"})
    with sp.span("prompt_encode"):
        time.sleep(0.01)
    saved = sp.save()
    assert saved["run_id"] == "run-a"
    assert saved["run_kind"] == "cold"
    assert saved["total_s"] >= 0.005
    listed = profiler.list_profiles(tmp_path)
    assert any(p["run_id"] == "run-a" for p in listed)
    assert profiler.load_profile(tmp_path, "run-a")["meta"]["engine"] == "fastmetal_5b"


# --- Phase 2: FastMetal persistent worker & guards --------------------------

def test_lot_b_fastmetal_worker_ipc_and_experimental_i2v_opt_in():
    client = FastMetalWorkerClient()
    res = client.start(sys.executable, ram_gb=16.0)
    assert res["ok"] is True
    try:
        assert client.send({"cmd": "ping"})["pong"] is True
        st = client.send({"cmd": "status"})
        assert st["ram_gb"] == 16.0
        assert st["keep_text_encoder_resident"] is False
        assert st["experimental_i2v_supported"] is False
        # Must refuse experimental I2V without explicit opt-in
        refused = client.send({"cmd": "generate", "experimental_i2v_first_frame": True})
        assert refused["ok"] is False
        assert refused["error"] == "experimental_i2v_requires_explicit_opt_in"
    finally:
        assert client.stop() is True
    assert client.is_running() is False


def test_lot_b_fastmetal_stage_timing_parser_and_double_rife_guard():
    log = (
        "UMT5 text encoder loaded in 18.4 s\n"
        "Prompt encoded in 4.2s\n"
        "DiT loaded: 7.5 s\n"
        "MLX compile: 1.8 s\n"
        "Denoising done in 62.5 s\n"
        "TAEHV decode finished in 2.3s\n"
        "RIFE 2x interpolation: 11.1 s\n"
    )
    t = fastmetal.parse_stage_timings(log)
    assert t["text_encoder_load"] == 18.4
    assert t["prompt_encode"] == 4.2
    assert t["dit_load"] == 7.5
    assert t["mlx_compile"] == 1.8
    assert t["denoise"] == 62.5
    assert t["vae_decode"] == 2.3
    assert t["rife"] == 11.1

    rows = fastmetal.compare_installed_models(ram_gb=16.0)
    keys = {r["model_key"] for r in rows}
    assert {"fastmetal_1_3b", "fastmetal_5b", "fastmetal_14b"} <= keys
    assert all(r["supports_i2v_official"] is False for r in rows)


# --- Phase 3: FLUX.2 pre-quantized local auto-reuse & experimental flags ----

def test_lot_b_flux2_prequantized_detection_and_safe_defaults(tmp_path: Path, monkeypatch):
    ckpt = tmp_path / "FLUX.2-klein-4B-mflux-4bit"
    ckpt.mkdir()
    (ckpt / "config.json").write_text('{"quantization_level": 4}', encoding="utf-8")
    monkeypatch.setenv("MFLUX_MODELS_DIR", str(tmp_path))
    monkeypatch.delenv("VYROLA_MFLUX_MODEL_PATH", raising=False)

    found = mie.find_local_flux2_model("flux2_klein_4b")
    assert found["found"] is True
    assert found["is_prequantized"] is True
    assert found["prequant_bits"] == 4
    assert found["skip_requantize"] is True

    plan = mie.plan_image_run(mode="auto", aspect="16:9", ram_gb=16.0, platform_name="darwin", chip_gen="m2")
    assert plan["is_prequantized"] is True
    assert plan["effective_quantize"] is None
    assert plan["use_kv_cache"] is False
    assert plan["early_exit_text_encoder"] is False

    prem = mie.plan_image_run(mode="premium", aspect="16:9", ram_gb=16.0, platform_name="darwin", chip_gen="m2")
    assert prem["preserves_native_quality"] is True
    assert prem["max_sequence_length"] == 512


# --- Phase 4: MAGIC CONTINUITY (Defects #1, #2) -----------------------------

def test_lot_b_continuity_pipeline_honest_i2v_and_lock(tmp_path: Path):
    img1 = tmp_path / "c1.png"
    img2 = tmp_path / "c2.png"
    Image.new("RGB", (128, 72), (190, 190, 195)).save(img1)
    Image.new("RGB", (128, 72), (15, 15, 20)).save(img2)

    lib = reference_library.ReferenceLibrary(tmp_path)
    entry = lib.upsert(name="Coupé Argent", category="vehicle", project_id="car", image_path=img1, locked=True)
    assert lib.set_locked(entry["id"], False)["locked"] is False
    assert lib.set_locked(entry["id"], True)["locked"] is True

    plan = continuity_pipeline.plan_continuity_pipeline(
        tmp_path, "car", [{"scene_id": "sc-1", "prompt": CAR_BRIEF}],
        ram_gb=16.0, family="mac_apple_silicon", statuses=[],
    )
    assert len(plan["steps"]) == 8
    assert len(plan["traits"]) == 12
    assert plan["i2v_selection"]["engine"] == "ffmpeg_motion"
    assert plan["i2v_selection"]["is_ai_video"] is False
    assert plan["i2v_selection"]["honest_fallback"] is True
    assert plan["i2v_selection"]["auto_download"] is False

    # FastMetal must never claim true I2V in the comparison matrix
    fm_row = next(r for r in plan["i2v_selection"]["comparison"] if r["id"] == "fastmetal_5b_official")
    assert fm_row["supports_true_i2v"] is False

    cuts = continuity_pipeline.check_cut_continuity([
        {"scene_id": "sc-1", "image_path": str(img1)},
        {"scene_id": "sc-2", "image_path": str(img2)},
    ])
    assert cuts["cut_count"] == 1 and cuts["flagged_count"] == 1

    # Inspection HTML pack includes anti-emblem/plate checklist
    pack = continuity.build_visual_inspection_pack(
        "car",
        [{"label": "Car", "category": "vehicle", "reference_path": str(img1), "generated_path": str(img2)}],
        tmp_path / "pack",
    )
    html = Path(pack["html_path"]).read_text(encoding="utf-8")
    assert "plaque d'immatriculation" in html
    assert "emblème" in html


# --- Phase 5: Smart pipeline priority & native vs final resolution ----------

def test_lot_b_smart_pipeline_priority_and_resolution():
    for prio in ("speed", "balanced", "quality", "continuity"):
        sp = smart_select_pipeline(mode="auto", priority=prio, aspect="16:9", target_resolution="1080p")
        assert sp["priority"] == prio
        assert "native_resolution" in sp and "final_resolution" in sp
        assert "is_upscaled" in sp
        assert sp["budgets"] == sp["worker_budgets"]


# --- Phase 7: Storyboard constraints & 6-stage job (Defects #3, #4, #5, #6, #13)

def test_lot_b_storyboard_car_showroom_defects():
    an = prompt_optimizer.detect_subject_and_constraints(CAR_BRIEF)
    assert an["subject"] == "vehicle"
    assert an["slow_camera"] is True
    assert an["is_indoor"] is True
    assert an["no_logo"] is True
    assert an["no_text"] is True
    assert an["no_people"] is True
    assert an["no_narration"] is True

    opt = prompt_optimizer.optimize_prompt(CAR_BRIEF, use_ollama=False)
    low = opt["prompt"].lower()
    assert "license plate" in low
    assert "no emblem" in low or "emblem" in low
    assert "fast" not in low

    # Preserve SITEVORYX exact spelling contract
    opt_sv = prompt_optimizer.optimize_prompt("Publicité pour SITEVORYX", use_ollama=False)
    assert "SITEVORYX" in opt_sv["prompt"] or "SITEVORYX" in str(opt_sv)

    scen = scenario.build_simple_scenario(
        title="Coupé Argent", description=CAR_BRIEF, project_type="pub",
        duration_seconds=5.0, scene_seconds=2.5,
    )
    for sc in scen["scenes"]:
        assert "fast" not in sc["camera"].lower()
        assert sc["narration"] == ""

    scrubbed = scenario.scrub_scene_text("La carrosserie capte les reflets d'un lac calme.", an)
    assert "lac" not in scrubbed.lower()

    job = scenario.start_simple_scenario_job(
        title="Coupé Argent", description=CAR_BRIEF, project_type="pub",
        duration_seconds=5.0, scene_seconds=2.5,
    )
    for _ in range(80):
        st = scenario.get_simple_scenario_job(job["job_id"])
        if st["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    assert st["status"] == "done" and st["percent"] == 100 and len(st["stages"]) == 6


# --- Phase 8: Publish copy 9 platforms x 12 languages (Defects #9, #10, #11) -

def test_lot_b_publish_copy_9_platforms_12_langs_and_validator(tmp_path: Path):
    assert len(publish_copy.PLATFORMS) == 9
    assert {"tiktok", "youtube", "youtube_shorts", "instagram_reels", "instagram_post", "facebook_reels", "facebook_post", "linkedin", "x"} == set(publish_copy.PLATFORMS)
    assert publish_copy.normalize_platform("facebook") == "facebook_reels"
    assert publish_copy.normalize_platform("instagram") == "instagram_reels"

    # Defect #10: reject #ArgentRouge, #LuxusPersonnalisé, #VYROLA
    assert not publish_copy.is_valid_hashtag_for_lang("#ArgentRouge", "fr", source_brief=CAR_BRIEF)
    assert not publish_copy.is_valid_hashtag_for_lang("#LuxusPersonnalisé", "fr", source_brief=CAR_BRIEF)
    assert not publish_copy.is_valid_hashtag_for_lang("#VYROLA", "fr", source_brief=CAR_BRIEF)
    assert publish_copy.is_valid_hashtag_for_lang("#Automobile", "fr", source_brief=CAR_BRIEF)

    for lang in publish_copy.LANG_NAMES:
        res = publish_copy.build_publish_copy(
            title="Coupé Argent", brief=CAR_BRIEF, platform="facebook_reels",
            language=lang, use_ollama=False, home=tmp_path, project_id="car",
        )
        assert len(res["hashtags"]) >= 3
        assert all("vyrola" not in h.lower() for h in res["hashtags"])
        assert res["cache_hit"] is False

    hit = publish_copy.build_publish_copy(
        title="Coupé Argent", brief=CAR_BRIEF, platform="facebook_reels",
        language="fr", use_ollama=False, home=tmp_path, project_id="car",
    )
    assert hit["cache_hit"] is True


# --- Phase 9: Social publish 14 steps & secure vault (Defect #12) ------------

def test_lot_b_social_publish_vault_and_confirm_guards(tmp_path: Path):
    assert len(social_publish.SOCIAL_PLATFORM_SPECS) == 9
    assert len(social_publish.PUBLISH_WORKFLOW_STEPS) == 14
    pm = social_publish.PublishManager(tmp_path)

    secret = "ya29.extremely_secret_token_987654"
    meta = pm.save_account_token("youtube", access_token=secret, account_label="Test")
    assert secret not in str(meta)
    assert meta["connected"] is True
    if os.name != "nt" and pm.vault.fallback_path.is_file():
        assert stat.S_IMODE(pm.vault.fallback_path.stat().st_mode) == 0o600

    draft = pm.prepare_draft(project_id="car", platform="x", title="Test", description="Hello", hashtags=["#Video"])
    no_confirm = pm.execute_publish(draft["draft_id"], explicit_user_confirmation=False, rights_attested=True)
    assert no_confirm["ok"] is False and no_confirm["status"] == "confirmation_required"
    no_rights = pm.execute_publish(draft["draft_id"], explicit_user_confirmation=True, rights_attested=False)
    assert no_rights["ok"] is False and no_rights["status"] == "rights_attestation_required"
    assisted = pm.execute_publish(draft["draft_id"], explicit_user_confirmation=True, rights_attested=True, prefer_assisted=True)
    assert assisted["ok"] is True and assisted["status"] == "ready_for_assisted_publish" and assisted["published"] is False


# --- Phases 10, 11, 15: Export encoder verify, SVG watermark, SITEVORYX ------

def test_lot_b_export_runtime_encoder_and_sitevoryx_labeling(tmp_path: Path):
    ff = export.resolve_ffmpeg()
    ver = export.detect_hardware_encoders(ff, refresh=True, verify_runtime=True)
    assert ver["detection_note"] == "runtime_verified"
    assert ver["preferred_h264"] == "libx264" or ver["runtime_verified"].get(ver["preferred_h264"]) is True

    assert ".svg" in watermark.ALLOWED_LOGO_EXTENSIONS

    ph = demo_sitevoryx.build_sitevoryx_demo(tmp_path / "h1", aspect="9:16")
    assert ph["asset_source"] == "placeholder_wireframe" and ph["is_placeholder"] is True

    shot = tmp_path / "real.png"
    Image.new("RGB", (1280, 800), (20, 40, 60)).save(shot)
    real = demo_sitevoryx.build_sitevoryx_demo(tmp_path / "h2", aspect="16:9", screenshots=[shot])
    assert real["asset_source"] == "user_provided" and real["is_placeholder"] is False


# --- Phases 12 & 13: UI & HTTP E2E contracts (Defects #7, #8, #9, #11-#14) ---

def test_lot_b_ui_contracts_and_studio_tail():
    css = (ROOT / "webapp" / "nexora.css").read_text(encoding="utf-8")
    assert re.search(r"\.nx-live-banner\s*\{[^}]*top:\s*var\(--nx-topbar-h\);\s*z-index:\s*28;", css, re.S)

    html = (ROOT / "webapp" / "index.html").read_text(encoding="utf-8")
    tag_start = html.rfind("<", 0, html.index('id="nx-studio"'))
    tail = html[tag_start:]
    assert len(tail) == 132453
    assert hashlib.sha256(tail.encode("utf-8")).hexdigest()[:16] == "7e3cac9447d36284"

    for anchor in (
        'id="nx-sb-progress"', 'id="nx-publish-open-btn"', 'id="nx-wm-upload"',
        'id="nx-wm-badge"', 'id="nx-priority"', 'value="facebook_reels"', 'value="facebook_post"',
        'value="youtube_shorts"', 'value="instagram_reels"', 'value="instagram_post"',
        'value="ar"', 'value="zh"', 'value="ja"', 'value="ko"',
    ):
        assert anchor in html, f"missing anchor: {anchor}"


def test_lot_b_http_routes_e2e(tmp_path: Path):
    client = _make_app(tmp_path)
    assert client.get("/api/vyrola/profiles").status_code == 200
    assert client.get("/api/vyrola/engines/fastmetal/models").status_code == 200
    assert client.get("/api/vyrola/engines/fastmetal/worker").status_code == 200
    assert client.get("/api/vyrola/continuity/i2v-compare").status_code == 200
    r_plan = client.post("/api/vyrola/continuity/plan", json={"project_id": "car", "scenes": []})
    assert r_plan.status_code == 200 and len(r_plan.json()["steps"]) == 8

    r_sp = client.post("/api/vyrola/smart-pipeline", json={"mode": "auto", "priority": "continuity"})
    assert r_sp.status_code == 200 and r_sp.json()["priority"] == "continuity"

    r_sb = client.post("/api/vyrola/scenario/simple/start", json={
        "title": "Coupé", "description": CAR_BRIEF, "project_type": "pub",
        "duration_seconds": 5, "scene_seconds": 2.5, "use_ollama": False,
    })
    assert r_sb.status_code == 200
    jid = r_sb.json()["job"]["job_id"]
    for _ in range(80):
        st = client.get(f"/api/vyrola/scenario/simple/job/{jid}").json()["job"]
        if st["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    assert st["status"] == "done" and st["percent"] == 100

    r_soc = client.get("/api/vyrola/social/platforms")
    assert r_soc.status_code == 200 and len(r_soc.json()["platforms"]) == 9

    buf = io.BytesIO()
    Image.new("RGBA", (64, 64), (255, 0, 60, 200)).save(buf, format="PNG")
    r_up = client.post("/api/vyrola/watermark/upload", files={"file": ("brand.png", buf.getvalue(), "image/png")})
    assert r_up.status_code == 200 and r_up.json()["ok"] is True

    r_bad = client.post("/api/vyrola/watermark/upload", files={"file": ("evil.exe", b"MZ", "application/octet-stream")})
    assert r_bad.status_code == 400


def test_hotfix_unified_clock_speed_priority_and_montage_5s(tmp_path: Path) -> None:
    """Post-Lot-B M2 hotfix: single official clock, speed priority, no 1.3B 24fps oversample, 5s final."""
    import subprocess
    from mmv.vyrola.live_production import LiveProductionStore
    from mmv.vyrola.video_engines import base as ve_base
    from mmv.vyrola.video_engines import fastmetal
    from mmv.vyrola import montage, prompt_optimizer

    # 1. Unified LiveProductionStore clock includes prep_seconds and splits prep_s / render_s.
    store = LiveProductionStore(tmp_path)
    j = store.start("job-m2", title="Car", total_scenes=2, prep_seconds=172.0)
    assert j["prep_s"] == 172.0
    assert j["elapsed_s"] >= 172.0
    assert 0.0 <= j["render_s"] <= 5.0

    # 2. FastMetal 16 GB speed priority -> 640x352 on 5B, 1.3B preferred when installed, 1.3B stays 16 fps.
    req_speed = ve_base.GenerationRequest(
        prompt="silver sports car", seconds=5.0, aspect="16:9", resolution="720p",
        mode="auto", fps=24, engine_options={"priority": "speed"},
    )
    p5_speed = fastmetal.plan_fastmetal_run(req_speed, ram_gb=16.0, available_models=["FastMetal-5B-QAD"], pressure_level="normal")
    assert (p5_speed["width"], p5_speed["height"]) == (640, 352)
    pboth_speed = fastmetal.plan_fastmetal_run(
        req_speed, ram_gb=16.0, available_models=["FastMetal-5B-QAD", "FastMetal-1.3B-QAD"], pressure_level="normal",
    )
    assert pboth_speed["model_key"] == "fastmetal_1_3b"
    assert pboth_speed["fps"] == 16  # native 16 fps, not oversampled to 24 fps

    # Warn pressure on 16 GB also steps 5B down to 640x352; calm auto stays 832x480; 36 GB premium stays 1280x704.
    req_auto = ve_base.GenerationRequest(prompt="silver sports car", seconds=5.0, aspect="16:9", resolution="720p", mode="auto")
    assert fastmetal.plan_fastmetal_run(req_auto, ram_gb=16.0, available_models=["FastMetal-5B-QAD"], pressure_level="warn")["width"] == 640
    assert fastmetal.plan_fastmetal_run(req_auto, ram_gb=16.0, available_models=["FastMetal-5B-QAD"], pressure_level="normal")["width"] == 832
    req_prem = ve_base.GenerationRequest(prompt="silver sports car", seconds=5.0, aspect="16:9", resolution="720p", mode="premium", engine_options={"priority": "speed"})
    assert fastmetal.plan_fastmetal_run(req_prem, ram_gb=36.0, available_models=["FastMetal-5B-QAD"], pressure_level="normal")["width"] == 1280

    # 3. Strengthened anti-emblem wording for vehicles with "sans logo".
    opt = prompt_optimizer.optimize_prompt("Coupé sportif argenté dans un showroom, sans texte, sans logo.")
    opt_txt = (opt["prompt"] if isinstance(opt, dict) else str(opt)).lower()
    assert "no wings" in opt_txt and "no crest" in opt_txt and "no emblem" in opt_txt

    # 4. Real 2 x 2.5 s FFmpeg assembly stays exact ~5.0 s & stream-copied when credits_text="".
    ff = montage._ffmpeg()
    c1, c2 = tmp_path / "s1.mp4", tmp_path / "s2.mp4"
    for clip, col in ((c1, "0x111122"), (c2, "0x223344")):
        subprocess.run(
            [ff, "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={col}:s=320x180:r=24:d=2.5",
             "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(clip)],
            check=True,
        )
    out5 = tmp_path / "final5.mp4"
    res5 = montage.assemble([str(c1), str(c2)], out5, credits_text="", width=320, height=180, fps=24, allow_stream_copy=True, hardware=False)
    assert res5.get("stream_copied") is True
    sig5 = montage.probe_stream_signature(ff, str(out5))
    assert 4.7 <= float(sig5.get("duration") or 0.0) <= 5.3, sig5

    # 5. Frontend contract checks (no MFLUX contention on needsImages=false, 1 shot <= 6s, unified clock, cache-buster).
    hjs = Path("webapp/js/home.js").read_text(encoding="utf-8")
    assert "const targetScenes = duration <= 6 ? 1 :" in hjs
    assert "if (needsImages && uniquePrompts.length >= 2)" in hjs
    assert "uniquePrompts.length >= 2" in hjs
    assert "Temps total :" in hjs
    assert "prep_seconds:" in hjs
    assert "wantsNoText" in hjs
    assert "video.load();" in hjs

