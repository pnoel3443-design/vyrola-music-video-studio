"""Comprehensive test suite for VYROLA ULTRA TURBO ENGINE (Phases 2–8)."""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from mmv.vyrola import continuity, i18n, image_gen, models_registry, montage, multilingual, publish_copy
from mmv.vyrola.live_production import BANNER_TEXT_FR, LiveProductionStore, compute_honest_eta
from mmv.vyrola.magic_image_engine import detect_sd_cpp, plan_image_run
from mmv.vyrola.parallel_engine import (
    ParallelRenderEngine,
    RemoteLanWorkerBackend,
    build_production_dag,
    compute_worker_budgets,
    split_into_chapters,
)
from mmv.vyrola.reference_library import REFERENCE_CATEGORIES, ReferenceLibrary
from mmv.vyrola.video_engines import all_engines, classify_hardware_tier, smart_select_pipeline
from webapp.mondo_web import create_app

REPO = Path(__file__).resolve().parent.parent


# ── Phase 2: MAGIC IMAGE ENGINE ──────────────────────────────────────────────
def test_phase2_excluded_models_and_registry():
    assert any("kandinsky" in t for t in image_gen.EXCLUDED_MODEL_TOKENS)
    assert any("qwen" in t for t in image_gen.EXCLUDED_MODEL_TOKENS)
    by_id = {m["id"]: m for m in models_registry.MODEL_REGISTRY}
    assert by_id["kandinsky_6_0"]["commercial_status"] == "excluded"
    assert by_id["qwen_image_2_1"]["commercial_status"] == "non_commercial"
    assert by_id["flux2_small_decoder"]["commercial_status"] == "ok"
    assert by_id["taew2_2_super"]["commercial_status"] == "ok"
    assert by_id["wan22_ti2v_5b_mlx"]["commercial_status"] == "ok"
    assert by_id["ltx_2_5"]["memory_gb"] >= 32


def test_phase2_premium_cinema_native_lock_and_kv_off_default():
    for mode in ("express", "turbo", "premium", "cinema", "auto"):
        p = plan_image_run(mode=mode, aspect="16:9", has_reference=True, ram_gb=16.0, chip_gen="m2")
        assert p["use_kv_cache"] is False, f"{mode} must keep Flux2KVCache OFF by default"
        assert p["reuse_kv_cache"] is False
    for mode in ("premium", "cinema"):
        p = plan_image_run(mode=mode, aspect="16:9", width=1024, height=576, has_reference=True, ram_gb=16.0, chip_gen="m2")
        assert (p["width"], p["height"]) == (1024, 576)
        assert p["max_sequence_length"] == 512
        assert p["preserves_native_quality"] is True
    # Explicit opt-in enables experimental KV cache
    p_kv = plan_image_run(mode="turbo", aspect="16:9", has_reference=True, options={"use_kv_cache": True})
    assert p_kv["use_kv_cache"] is True and p_kv["kv_cache_experimental"] is True
    # Never cap high-RAM M3/M4 Max/Ultra
    p_ultra = plan_image_run(mode="cinema", aspect="16:9", ram_gb=128.0, chip_gen="m4 max", platform_name="Darwin")
    assert p_ultra["quantize"] in (None, 0, 8, 16)
    assert isinstance(detect_sd_cpp(), dict)


def test_phase2_mflux_worker_json_lines_ipc_without_mlx():
    worker = REPO / "mmv" / "vyrola" / "mflux_worker.py"
    proc = subprocess.run(
        [sys.executable, str(worker)],
        input='{"id":"1","cmd":"ping"}\n{"id":"2","cmd":"capabilities"}\n{"id":"3","cmd":"quit"}\n',
        capture_output=True, text=True, timeout=20, check=True,
    )
    lines = [json.loads(ln) for ln in proc.stdout.strip().splitlines() if ln.strip()]
    assert lines[0]["event"] == "ready"
    assert any(m.get("id") == "1" and m.get("ok") for m in lines)
    assert any(m.get("id") == "3" and m.get("bye") for m in lines)


# ── Phase 3: MAGIC PARALLEL RENDER ENGINE & strict stream-copy ───────────────
def test_phase3_worker_budgets_and_remote_stub():
    assert compute_worker_budgets(ram_gb=16, gpu_count=1, is_apple_silicon=True)["gpu_slots"] == 1
    assert compute_worker_budgets(ram_gb=64, gpu_count=2, vram_gb=24, is_apple_silicon=False)["gpu_slots"] == 2
    assert compute_worker_budgets(ram_gb=16, gpu_count=2, vram_gb=24, pressure_level="critical")["gpu_slots"] == 1
    assert compute_worker_budgets(ram_gb=4, cpu_count=8, pressure_level="critical")["cpu_slots"] == 1
    remote = RemoteLanWorkerBackend()
    assert remote.is_available() is False
    with pytest.raises(NotImplementedError):
        remote.execute({}, lambda n: n)


def test_phase3_universal_dag_short_and_long_and_selective_regen(tmp_path: Path):
    # Applies to 5 s, 15 s, 30 s, and 3600 s!
    for dur in (5, 15, 30, 3600):
        n_sc = max(1, dur // 5)
        dag = build_production_dag(f"p-{dur}", [{"seconds": 5.0} for _ in range(n_sc)])
        assert dag["scene_count"] == n_sc
        assert len(dag["chapters"]) >= 1
    assert len(split_into_chapters([{"seconds": 5.0} for _ in range(720)])) == 60

    eng = ParallelRenderEngine(tmp_path)
    scenes = [{"scene_id": f"sc-{i}", "prompt": f"shot {i}", "seconds": 5.0} for i in range(1, 5)]
    eng.create_or_resume("demo", scenes, needs_images=True, needs_video=True)
    calls: list[str] = []
    lock = threading.Lock()
    state = {"cur": 0, "max": 0}

    def h_img(node, deps):
        with lock:
            state["cur"] += 1
            state["max"] = max(state["max"], state["cur"])
            calls.append(node["id"])
        time.sleep(0.01)
        out = tmp_path / f"{node['scene_id']}.png"
        out.write_bytes(b"png")
        with lock:
            state["cur"] -= 1
        return {"ok": True, "output_path": str(out)}

    def h_vid(node, deps):
        with lock:
            calls.append(node["id"])
        out = tmp_path / f"{node['scene_id']}.mp4"
        out.write_bytes(b"mp4")
        return {"ok": True, "output_path": str(out)}

    summary = eng.run("demo", {"image": h_img, "video": h_vid}, gpu_slots=1, cpu_slots=2)
    assert summary["status"] == "done" and state["max"] == 1
    # All GPU images run before GPU videos (prevents mflux/FastMetal reload thrash)
    assert max(i for i, c in enumerate(calls) if c.startswith("image:")) < min(i for i, c in enumerate(calls) if c.startswith("video:"))

    # Resume with unchanged inputs skips everything
    calls.clear()
    eng.create_or_resume("demo", scenes, needs_images=True, needs_video=True)
    eng.run("demo", {"image": h_img, "video": h_vid}, gpu_slots=1, cpu_slots=2)
    assert calls == []

    # Invalidate single scene -> regenerates ONLY that scene
    eng.invalidate_scene("demo", "sc-3")
    eng.run("demo", {"image": h_img, "video": h_vid}, gpu_slots=1, cpu_slots=2)
    assert calls == ["image:sc-3", "video:sc-3"]


def test_phase3_strict_stream_copy_and_hierarchical_batching(tmp_path: Path):
    ff = montage._ffmpeg()
    clips = []
    for i, col in enumerate(("red", "blue", "green")):
        c = tmp_path / f"c{i}.mp4"
        subprocess.run(
            [ff, "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={col}:s=320x180:r=24:d=0.4",
             "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-video_track_timescale", "24576", str(c)],
            check=True,
        )
        clips.append(str(c))
    assert montage.check_stream_copy_compatible(ff, clips, target_width=320, target_height=180, target_fps=24)["compatible"] is True
    ok = montage.assemble(clips, tmp_path / "copy.mp4", width=320, height=180, fps=24)
    assert ok["stream_copied"] is True

    # Mismatched resolution rejected
    diff = tmp_path / "diff.mp4"
    subprocess.run(
        [ff, "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=yellow:s=640x360:r=24:d=0.4",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(diff)],
        check=True,
    )
    fallback = montage.assemble([clips[0], str(diff)], tmp_path / "re.mp4", width=320, height=180, fps=24)
    assert fallback["stream_copied"] is False and fallback["stream_copy_reasons"]

    # Audio presence mismatch rejected
    aud = tmp_path / "aud.mp4"
    subprocess.run(
        [ff, "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=320x180:r=24:d=0.4",
         "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=0.4", "-shortest",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(aud)],
        check=True,
    )
    assert montage.check_stream_copy_compatible(ff, [clips[0], str(aud)])["compatible"] is False

    # Hierarchical re-encode batching
    hier = montage.assemble(clips + clips[:2], tmp_path / "hier.mp4", width=320, height=180, fps=24, allow_stream_copy=False, batch_size=2)
    assert hier["hierarchical_chunks"] == 3


# ── Phases 4 & 5: CONTINUITY ULTRA & SMART AI ENGINE ─────────────────────────
def test_phase4_reference_library_and_visual_inspection_pack(tmp_path: Path):
    assert len(REFERENCE_CATEGORIES) == 11
    ref_img = tmp_path / "ref.png"
    gen_img = tmp_path / "gen.png"
    Image.new("RGB", (160, 90), (20, 140, 220)).save(ref_img)
    Image.new("RGB", (160, 90), (24, 138, 216)).save(gen_img)

    lib = ReferenceLibrary(tmp_path / "home")
    entry = lib.upsert(name="SITEVORYX Phone", category="product", project_id="pub",
                       description="Matte black phone", image_path=ref_img)
    assert entry["palette_hex"] and Path(entry["image_path"]).is_file()
    pkt = lib.build_continuity_packet("pub", scene={"prompt": "Product on marble"})
    assert pkt["requires_edit_mode"] is True

    pack = continuity.build_visual_inspection_pack(
        "pub",
        [{"scene_id": "sc-1", "category": "product", "reference_image": str(ref_img), "generated_image": str(gen_img)}],
        tmp_path / "packs",
    )
    assert Path(pack["sheet_path"]).is_file()
    html_txt = Path(pack["html_path"]).read_text(encoding="utf-8")
    assert "Inspection visuelle obligatoire" in html_txt
    cu = continuity.check_continuity_ultra({"scenes": [{"scene_id": "sc-1", "prompt": "phone", "image_path": str(gen_img)}]}, reference_entries=[entry])
    assert cu["human_inspection_required"] is True
    assert continuity.record_visual_review(tmp_path / "home", "pub", "sc-1", verdict="approved")["sc-1"]["verdict"] == "approved"


def test_phase5_mlx_video_registered_and_smart_pipeline_honest():
    assert "mlx_video" in [e.name for e in all_engines()]
    statuses = [
        {"name": "fastmetal", "installed": True, "running": True, "models": ["FastMetal-5B"]},
        {"name": "mlx_video", "installed": False, "running": False, "models": []},
        {"name": "ffmpeg_motion", "installed": True, "running": True, "models": []},
    ]
    # Strict I2V on Mac without mlx_video must NOT pick T2V-only FastMetal, and must mark is_ai_video=False
    sp_i2v = smart_select_pipeline(
        profile={"family": "mac_apple_silicon", "ram_gb": 16, "gpu": {}},
        statuses_list=statuses, mode="cinema", require_continuity=True, has_reference_images=True,
    )
    assert sp_i2v["video_engine"] == "ffmpeg_motion" and sp_i2v["is_ai_video"] is False
    assert sp_i2v["native_resolution_locked"] is True and sp_i2v["use_parallel_dag"] is True
    # High-end workstation / Mac Ultra never capped
    assert classify_hardware_tier({"family": "mac_apple_silicon", "ram_gb": 128, "gpu": {}}) == "mac_ultra"
    assert classify_hardware_tier({"family": "workstation", "ram_gb": 64, "gpu": {"nvidia_vram_gb": 24}}) == "nvidia_workstation_24gb_plus"


# ── Phase 6 & 7: LIVE PRODUCTION, MULTILINGUAL, API & UI PROTECTION ──────────
def test_phase6_honest_eta_and_live_banner(tmp_path: Path):
    assert BANNER_TEXT_FR == "CRÉATION EN COURS — VOIR MA VIDÉO ET SA PROGRESSION"
    assert compute_honest_eta([15.0], 5)[0] is None
    assert compute_honest_eta([1.0, 200.0], 5)[0] is None
    eta, ok, _ = compute_honest_eta([40.0, 10.0, 10.0, 10.0], 3)
    assert ok and eta == 30.0

    html = (REPO / "webapp" / "index.html").read_text(encoding="utf-8")
    assert 'id="nx-live-banner"' in html
    assert BANNER_TEXT_FR in html

    client = TestClient(create_app(home=tmp_path, test_hosts=True))
    assert client.get("/api/vyrola/live").json()["active"] is False
    client.post("/api/vyrola/live/job1/start", json={"title": "Clip", "total_scenes": 4})
    assert client.get("/api/vyrola/live").json()["active"] is True
    client.post("/api/vyrola/live/job1/cancel")
    assert client.get("/api/vyrola/live").json()["active"] is False


def test_phase7_multilingual_12_langs_and_unicode_hashtags(tmp_path: Path):
    rep = multilingual.audit_locales()
    assert rep["active_count"] == 12
    assert len(i18n.languages()) == 12
    layers = multilingual.language_layers({"ui": "fr", "narration": "en", "hashtags": "ja"})
    assert layers["layers"]["ui"] == "fr" and layers["layers"]["narration"] == "en" and layers["layers"]["hashtags"] == "ja"
    tags = publish_copy._dedupe_hashtags(["#تصوير", "#動画", "#뮤직", "#视频", "#łódź", "#vyrola"], 10)
    assert set(tags) == {"#تصوير", "#動画", "#뮤직", "#视频", "#łódź"}
    assert len(publish_copy.LANG_NAMES) == 12
    assert len(multilingual.voice_compatibility_matrix()) == 12

    client = TestClient(create_app(home=tmp_path, test_hosts=True))
    r_ar = client.get("/api/vyrola/i18n?lang=ar").json()
    assert r_ar["lang"] == "ar" and r_ar["dir"] == "rtl"
    r_ml = client.get("/api/vyrola/multilingual").json()
    assert r_ml["audit"]["active_count"] == 12
