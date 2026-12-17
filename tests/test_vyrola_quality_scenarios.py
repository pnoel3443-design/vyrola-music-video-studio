"""End-to-end real-FFmpeg quality scenarios (export 4 formats, smart_crop, watermark, viral)."""
from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from mmv.vyrola import export as vy_export
from mmv.vyrola import prompt_optimizer, publish_copy, scenario, viral_recreate, watermark


def _make_test_video(path: Path, *, width: int = 640, height: int = 360, duration: float = 4.0,
                     with_cut: bool = False, subject_side: str = "center") -> Path:
    """Create a real valid MP4 with distinct visual edges using Pillow + FFmpeg (imageio-ffmpeg)."""
    exe = vy_export.resolve_ffmpeg()
    tmp_dir = path.parent / f".src-{path.stem}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    fps = 12
    total = int(duration * fps)
    for i in range(total):
        second_half = with_cut and i >= total // 2
        bg = (18, 28, 52) if not second_half else (195, 110, 40)
        im = Image.new("RGB", (width, height), bg)
        d = ImageDraw.Draw(im)
        cx = int(width * (0.2 if subject_side == "left" else 0.8 if subject_side == "right" else 0.5))
        cy = height // 2
        # High-contrast subject target for smart_crop saliency
        for r in range(60, 10, -10):
            col = (255, 255, 255) if (r // 10) % 2 == 0 else (255, 0, 60)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=4)
        im.save(tmp_dir / f"f{i:04d}.png")
    cmd = [
        exe, "-nostdin", "-y", "-v", "error",
        "-framerate", str(fps), "-i", str(tmp_dir / "f%04d.png"),
        "-f", "lavfi", "-t", str(duration), "-i", "anullsrc=r=44100:cl=stereo",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest", str(path),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return path


def test_scenario_1_four_aspect_exports_and_probe(tmp_path: Path):
    src = _make_test_video(tmp_path / "master.mp4", width=640, height=360, duration=2.0)
    expected = {"9:16": (480, 854), "16:9": (854, 480), "1:1": (480, 480), "4:5": (480, 600)}
    for aspect, (ew, eh) in expected.items():
        out = tmp_path / f"exp-{aspect.replace(':', 'x')}.mp4"
        res = vy_export.export_clip(src, out, aspect, "480p", fit="pad", fast_preset=True)
        assert res["ran"] is True and res["bytes"] > 1000
        assert res["probe"]["width"] == ew and res["probe"]["height"] == eh
        assert res["probe"]["has_video"] is True and res["probe"]["has_audio"] is True


def test_scenario_2_smart_crop_tracks_offcenter_subject(tmp_path: Path):
    src = _make_test_video(tmp_path / "left.mp4", width=640, height=360, duration=2.0, subject_side="left")
    fx, _fy = vy_export.detect_smart_crop_focus(src)
    assert fx < 0.35, f"Expected smart_crop focus on left side, got fx={fx}"
    out = tmp_path / "left-9x16.mp4"
    res = vy_export.export_clip(src, out, "9:16", "480p", fit="smart_crop", fast_preset=True)
    assert res["ran"] is True and res["probe"]["width"] == 480 and res["probe"]["height"] == 854


def test_scenario_3_watermark_five_modes_real_ffmpeg(tmp_path: Path):
    src = _make_test_video(tmp_path / "base.mp4", width=480, height=270, duration=3.0)
    logo = tmp_path / "logo.png"
    Image.new("RGBA", (128, 64), (255, 0, 60, 220)).save(logo)

    for mode in ("fixed", "dynamic", "random", "floating", "smart"):
        out = tmp_path / f"wm-{mode}.mp4"
        cfg = {
            "enabled": True,
            "mode": mode,
            "text": "@atelier" if mode != "fixed" else "",
            "logo_path": str(logo) if mode == "fixed" else None,
            "opacity": 0.75,
            "size_pct": 14,
            "interval_s": 1.0,
            "fast_preset": True,
        }
        res = watermark.apply_watermark(src, out, cfg)
        assert res["applied"] is True and res["bytes"] > 1000
        probe = vy_export.probe_media(out)
        assert probe["width"] == 480 and probe["height"] == 270 and probe["has_video"] is True


def test_scenario_4_export_with_embedded_watermark(tmp_path: Path):
    src = _make_test_video(tmp_path / "src.mp4", width=480, height=270, duration=2.0)
    out = tmp_path / "final.mp4"
    res = vy_export.export_clip(
        src, out, "16:9", "480p", fit="pad", fast_preset=True,
        watermark_config={"enabled": True, "text": "© 2026", "mode": "fixed", "position": "bottom_right"},
    )
    assert res["ran"] is True and res["watermark"]["applied"] is True
    assert res["probe"]["width"] == 854 and res["probe"]["height"] == 480


def test_scenario_5_viral_recreate_end_to_end_real_ffmpeg(tmp_path: Path):
    ref = _make_test_video(tmp_path / "viral-ref.mp4", width=360, height=640, duration=4.0, with_cut=True)
    analysis = viral_recreate.analyze_reference_video(ref, keyframes_dir=tmp_path / "kf", scene_threshold=0.25)
    assert analysis["aspect"] == "9:16"
    assert analysis["shot_count"] >= 2
    assert len(analysis["keyframes"]) >= 2
    recreated = viral_recreate.build_recreation_storyboard(
        analysis,
        original_topic="Une montre mécanique suisse posée sur de l'ardoise noire, sans texte, sans narration",
        rights_attested=True,
        language="fr",
    )
    assert recreated["original_work"] is True
    assert recreated["scenario"]["scene_count"] == analysis["shot_count"]
    assert all(s["narration"] == "" for s in recreated["scenario"]["scenes"])


def test_scenario_6_7_8_multidomain_briefs_and_copy():
    briefs = [
        ("product", "Un flacon de parfum en verre ambré sur du bois chaud, sans texte, sans logo", "fr", "instagram"),
        ("food", "Artisan espresso poured slowly into a ceramic cup, warm morning light, no narration", "en", "tiktok"),
        ("landscape", "Montagnes enneigées au lever du soleil, plan aérien lent, sans personne, sans texte", "fr", "youtube"),
    ]
    for expected_subj, brief, lang, plat in briefs:
        info = prompt_optimizer.detect_subject_and_constraints(brief)
        assert info["subject"] == expected_subj and info["has_humans"] is False
        scn = scenario.build_simple_scenario(title="Test", description=brief, duration_seconds=6.0, scene_seconds=3.0, language=lang)
        assert scn["scene_count"] == 2
        assert all("fictional adult" not in s["prompt"].lower() for s in scn["scenes"])
        cp = publish_copy.generate_publish_copy(brief=brief, platform=plat, language=lang, use_ollama=False)
        assert cp["title"] and cp["description"] and "#vyrola" not in cp["hashtags_text"].lower()
