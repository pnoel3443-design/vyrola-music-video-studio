"""Regression tests for VYROLA ULTIMATE — Final Premium UI Redesign."""
from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from mmv.vyrola import prompt_optimizer
from webapp.mondo_web import create_app

ROOT = Path(__file__).resolve().parents[1]


def _read_web() -> tuple[str, str, str, str]:
    html = (ROOT / "webapp" / "index.html").read_text(encoding="utf-8")
    home_html = html[: html.index('<div id="nx-studio" hidden>')]
    css = (ROOT / "webapp" / "nexora.css").read_text(encoding="utf-8")
    js = (ROOT / "webapp" / "js" / "home.js").read_text(encoding="utf-8")
    return html, home_html, css, js


def test_identity_spelling_and_no_credits_or_fake_stats():
    html, home_html, css, js = _read_web()
    # Exact official branding & zero typos
    assert "VYROLA ULTIMATE" in home_html
    assert "AI VIDEO STUDIO" in home_html
    assert "POWERED BY" in home_html
    assert "NEXORA MAGIC AI ENGINE" in home_html
    assert "Décrivez. Générez. Regardez. Publiez." in js
    for blob in (home_html, css, js):
        assert "vylora" not in blob.lower()
        assert "virola" not in blob.lower()

    # Zero billing credits, account stub, or mockup fake stats inside #nx-app
    for forbidden in ("crédit", "credit", "Mon compte", "APERÇU FICTIF", "12.5K", "nx-hero-art"):
        assert forbidden.lower() not in home_html.lower(), f"forbidden in #nx-app: {forbidden}"

    # Single <header> in entire document (inside #nx-studio) & single notice before #nx-studio
    assert len(re.findall(r"<header\b", html)) == 1
    assert len(re.findall(r"</header>", html)) == 1
    assert html.count('id="notice"') == 1
    assert html.index('id="notice"') < html.index('id="nx-studio"')


def test_layout_sidebar_topbar_stepper_and_step1_controls():
    _, home_html, _, _ = _read_web()

    # 9 sidebar items + 4 bottom items (13 total)
    for label in (
        "Accueil", "Nouvelle création", "Mes projets", "Storyboards", "Médias",
        "Modèles et styles", "Montage Timeline", "Historique", "Paramètres",
        "Aide et ressources", "Système local", "Licence définitive", "Studio Pro",
    ):
        assert label in home_html, f"missing sidebar label: {label}"

    # Never hardcode "Système prêt" or fake saved timestamp anywhere inside #nx-app before backend probe
    assert "Système prêt" not in home_html
    assert "(16:53)" not in home_html
    assert "5 scènes" not in home_html

    # Topbar: Studio breadcrumb, project title, save state, plain-language status pill (no engine names)
    topbar_m = re.search(r'<div class="nx-topbar".*?<!-- 4-Step', home_html, re.S)
    assert topbar_m, "missing topbar block"
    topbar = topbar_m.group(0)
    assert "Studio" in topbar
    for tid in ("nx-project-title", "nx-save-state", "nx-engine-pill", "nx-lang-toggle", "nx-help-btn", "nx-notif-btn", "nx-settings-btn"):
        assert tid in topbar
    for tech in ("FastMetal", "FastWan", "Phosphene", "WanGP", "FFmpeg", "Ollama"):
        assert tech not in topbar, f"technical engine name leaked into topbar: {tech}"
    # Never hardcode "Système prêt" before backend probe
    assert "Système prêt" not in topbar

    # 4-step flow & proportionate CTAs
    for step_lbl in ("Votre idée", "Storyboard", "Validation", "Création"):
        assert step_lbl in home_html
    for cta in ("Générer mon storyboard", "Valider mon storyboard", "Créer ma vidéo", "Exporter ma vidéo"):
        assert cta in home_html

    # Step 1 prompt, MAGIC PROMPT, imports, 11 popular ideas, collapsed expert panel
    assert "Décrivez votre idée. VYROLA imagine votre storyboard et vous accompagne jusqu'à la vidéo finale." in home_html
    assert "MAGIC PROMPT" in home_html
    for idea in (
        "TikTok", "Reels", "YouTube", "Publicité", "Produit", "Story",
        "Clip musical", "Recette de cuisine", "Court-métrage", "Documentaire", "Vidéo humour",
    ):
        assert idea in home_html, f"missing idea pill: {idea}"
    assert '<details class="nx-expert" id="nx-expert-panel">' in home_html
    assert '<details class="nx-expert" id="nx-expert-panel" open' not in home_html

    # Multi-device preview idle state, 4 selectors, welcome illustration, hidden transport bar & safe zone
    assert "APERÇU MULTI-APPAREILS" in home_html
    assert "Votre création apparaîtra ici." in home_html
    assert "/assets/vyrola/preview-welcome.webp" in home_html
    assert "ILLUSTRATION D'ACCUEIL" in home_html
    assert "Exemples d'inspiration" in home_html
    assert "Non générés" in home_html
    for dev, aspect, label in (
        ("phone", "9:16", "Smartphone"),
        ("tablet", "4:5", "Tablette"),
        ("desktop", "16:9", "Ordinateur"),
        ("square", "1:1", "Carré"),
    ):
        assert f'data-device="{dev}"' in home_html
        assert f'data-preview-aspect="{aspect}"' in home_html
        assert label in home_html
    for pid in (
        "nx-device-stage", "nx-prompt-expand", "nx-poster-art", "nx-poster-reset",
        "nx-export-mismatch", "nx-strip-label", "nx-strip-tag", "nx-live-pills",
        "nx-tr-play", "nx-tr-stop", "nx-scrub", "nx-play-time", "nx-tr-mute", "nx-tr-vol", "nx-tr-fs",
    ):
        assert pid in home_html
    assert re.search(r'<div class="nx-transport" id="nx-transport"[^>]*\bhidden\b', home_html)
    assert '<div class="nx-safezone" id="nx-safezone" hidden' in home_html


def test_css_and_js_integrity():
    html, home_html, css, js = _read_web()
    defined_vars = set(re.findall(r"(--nx-[a-z0-9-]+)\s*:", css))
    used_vars = set(re.findall(r"var\((--nx-[a-z0-9-]+)\)", css + home_html + js))
    assert not (used_vars - defined_vars)
    assert css.count("{") == css.count("}")
    assert css.count("(") == css.count(")")
    assert "hero-studio.webp" not in css
    assert "object-fit: contain" in css
    assert "prefers-reduced-motion" in css
    # Luminous official palette tokens present (not reverted to flat dark monochrome)
    for color in ("#FF003C", "#FF1744", "#A855F7", "#2979FF", "#00D9FF", "#00E5A0", "#FFD700"):
        assert color.lower() in css.lower(), f"missing palette color in nexora.css: {color}"
    assert "#ff0033" in css.lower()

    js_ids = set(re.findall(r'\$\(["\']#(nx-[a-zA-Z0-9_-]+)["\']\)', js))
    html_ids = set(re.findall(r'id="(nx-[a-zA-Z0-9_-]+)"', html))
    assert not (js_ids - html_ids), f"dangling IDs in home.js: {sorted(js_ids - html_ids)}"

    # Device preview switch must NEVER silently mutate the project's export format
    assert re.search(
        r'\[data-preview-aspect\].*?setPreviewDevice\([^)]*syncFormat:\s*false',
        js,
        re.S,
    )
    # Transport bar hides itself when disabled
    assert "if (tr) tr.hidden = !enabled;" in js
    # No duplicate IDs inside #nx-app and zero collisions with untouched #nx-studio tail
    studio_html = html[html.index('<div id="nx-studio" hidden>'):]
    home_ids = re.findall(r'\bid="([^"]+)"', home_html)
    studio_ids = set(re.findall(r'\bid="([^"]+)"', studio_html))
    dups = sorted({i for i in home_ids if home_ids.count(i) > 1})
    assert not dups, f"duplicate HTML IDs in #nx-app: {dups}"
    assert not (set(home_ids) & studio_ids), f"ID collision with #nx-studio: {sorted(set(home_ids) & studio_ids)}"

    # Known fixed regressions stay fixed
    assert ".slice(0, 120)" not in js
    assert "from_index" not in js
    assert "to_index" not in js
    assert 'method: "HEAD"' not in js
    assert 'Range: "bytes=0-0"' in js


def test_prompt_optimizer_ollama_preserves_brands_without_nameerror(monkeypatch):
    seen_prompts: list[str] = []

    def _fake_ollama(model: str, prompt: str, **kwargs) -> str:
        seen_prompts.append(prompt)
        return "Sleek macro shot of a laptop displaying SITEVORIX in crisp studio light."

    import mmv.vyrola.ollama as ollama_mod
    monkeypatch.setattr(ollama_mod, "generate", _fake_ollama)

    res = prompt_optimizer.optimize_prompt(
        "Publicité SITEVORYX « Votre site web pro en 24h »",
        engine="fastmetal",
        use_ollama=True,
        ollama_model="test-model",
    )
    assert res["generator"] == "ollama:test-model"
    assert seen_prompts and "Preserve exact spelling" in seen_prompts[0]
    assert "SITEVORYX" in seen_prompts[0]
    assert "SITEVORYX" in res["prompt"]


def test_api_storyboard_duration_move_montage_srt_and_export_probe(tmp_path: Path):
    app = create_app(home=tmp_path, test_hosts=True)
    client = TestClient(app)

    # Static assets (8 original + 7 new local assets)
    assert client.get("/").status_code == 200
    assert client.get("/nexora.css").status_code == 200
    assert client.get("/js/home.js").status_code == 200
    for asset in (
        "cat-cinema.webp", "cat-cuisine.webp", "cat-doc.webp", "cat-humour.webp",
        "cat-music.webp", "cat-pub.webp", "hero-studio.webp", "nexora-chip.webp",
        "logo-vyrola.svg", "preview-welcome.webp", "preview-welcome-thumb.webp",
        "insp-nature.webp", "insp-coast.webp", "insp-city.webp", "insp-travel.webp",
    ):
        resp = client.get(f"/assets/vyrola/{asset}")
        assert resp.status_code == 200, f"asset {asset} returned {resp.status_code}"
        assert len(resp.content) > 200, f"asset {asset} unexpectedly empty"
    svg_text = (ROOT / "assets" / "vyrola" / "logo-vyrola.svg").read_text(encoding="utf-8")
    assert "VYROLA" in svg_text and "ULTIMATE" in svg_text and "AI VIDEO STUDIO" in svg_text

    # Create scenario (2 scenes)
    sc = client.post("/api/vyrola/scenario/simple", json={
        "title": "Test Redesign",
        "description": "Publicité SITEVORYX lumineuse",
        "project_type": "pub",
        "duration_seconds": 10,
        "scene_seconds": 5,
        "language": "fr",
        "use_ollama": False,
    })
    assert sc.status_code == 200, sc.text
    sid = sc.json()["id"]

    # Edit scene 0 duration -> reflows end_second
    ed = client.post("/api/vyrola/scenario/scene/edit", json={
        "scenario_id": sid, "index": 0, "duration": 6.5, "action": "Plan d'ouverture SITEVORYX",
    })
    assert ed.status_code == 200, ed.text
    s0 = ed.json()["scenario"]["scenes"][0]
    assert abs((s0["end_second"] - s0["start_second"]) - 6.5) < 0.05

    # Move, duplicate, delete with SceneMoveBody (offset)
    mv = client.post("/api/vyrola/scenario/scene/move", json={"scenario_id": sid, "index": 0, "offset": 1})
    assert mv.status_code == 200, mv.text
    assert mv.json()["scenario"]["scenes"][1]["action"] == "Plan d'ouverture SITEVORYX"

    dup = client.post("/api/vyrola/scenario/scene/duplicate", json={"scenario_id": sid, "index": 0, "offset": 0})
    assert dup.status_code == 200, dup.text
    count_after_dup = len(dup.json()["scenario"]["scenes"])
    assert count_after_dup == len(sc.json()["scenario"]["scenes"]) + 1

    dl = client.post("/api/vyrola/scenario/scene/delete", json={"scenario_id": sid, "index": 0, "offset": 0})
    assert dl.status_code == 200, dl.text
    assert len(dl.json()["scenario"]["scenes"]) == count_after_dup - 1

    # Add scene via split (SceneRegenBody)
    add = client.post("/api/vyrola/scenario/scene/add", json={"scenario_id": sid, "index": 0})
    assert add.status_code == 200, add.text

    # Render 1 short FFmpeg card clip, assemble montage with subtitles, verify .srt & 206 export probe
    rnd = client.post("/api/vyrola/scene/render", json={
        "project_id": "ui-smoke", "scene_index": 0, "title": "SITEVORYX",
        "prompt": "Clean studio opening", "seconds": 1.0, "fps": 12,
        "width": 360, "height": 640, "aspect": "9:16",
        "engine": "ffmpeg_motion", "mode": "express", "quality": "fast",
    })
    assert rnd.status_code == 200, rnd.text
    rel_out = rnd.json()["relative_output"]

    mnt = client.post("/api/vyrola/montage", json={
        "project_id": "ui-smoke",
        "clips": [rel_out],
        "subtitles": [{"start": 0.0, "end": 1.0, "text": "SITEVORYX — Test"}],
        "width": 360, "height": 640, "fit": "pad",
    })
    assert mnt.status_code == 200, mnt.text
    mdata = mnt.json()
    assert mdata["bytes"] > 0
    assert mdata.get("subtitles_url")
    srt = client.get(mdata["subtitles_url"])
    assert srt.status_code == 200
    assert "SITEVORYX" in srt.text

    # Export with quality (not resolution) & verify Range 0-0 returns 206
    exp = client.post("/api/vyrola/export", json={
        "source": f"vyrola/exports/{mdata['output']}",
        "aspect": "9:16", "quality": "480p", "fit": "pad", "fps": 12,
        "attested": True, "dry_run": False,
    })
    assert exp.status_code == 200, exp.text
    edata = exp.json()
    assert edata["ran"] is True and edata["bytes"] > 0
    probe = client.get(edata["download_url"], headers={"Range": "bytes=0-0"})
    assert probe.status_code in (200, 206)
    assert len(probe.content) >= 1
