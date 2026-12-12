# VYROLA MUSIC VIDEO STUDIO — Delivery Report

**Branch:** `arena/1e4d2037-vyrola-music-video-studio` (branched from `main` @ `936e5a0`)
**Version:** Vyrola layer 1.0.0 on Mondo engines 1.12.6 · Apache License 2.0 (unchanged)
**Date:** 2026-12-12

> **Branch note:** the request asked for a branch named `vyrola-experimental`.
> This workspace works on one fixed session branch (`arena/1e4d2037-vyrola-music-video-studio`)
> which cannot be renamed or swapped; all work is committed there and opened as a
> pull request. Everything else in the delivery is as requested.

---

## 1. Modifications made

### New engine layer — `mmv/vyrola/` (additive, existing engines untouched)
| Module | Role |
|--------|------|
| `emotion.py` | Real emotion analysis on top of the Mondo analyzer: Krumhansl-Schmuckler key/mode, brightness/dynamics/texture, valence/arousal heuristic (documented as heuristic), per-section moods, bilingual lyric sentiment. |
| `singers.py` | Permanent virtual-singer library (JSON + up to 9 reference images per singer), identity-anchor prompt block injected into every scene (face/look preservation + continuity). |
| `scenario.py` | Automatic cinematic scenario: beat-aligned scenes, narrative arc roles (opening → … → climax/outro), shot scales & camera moves by energy, timed-lyric excerpts, per-scene regeneration, optional local Ollama enrichment with deterministic fallback. |
| `estimates.py` | Pre-generation estimation: passages/shots/jobs/frames, wall-time (labelled ESTIMATE), peak model memory vs detected RAM (cross-platform), possible external costs from the existing render catalog + settings price estimates. Pure arithmetic — nothing is ever charged. |
| `export.py` | MP4 export presets **9:16 · 16:9 · 1:1 · 4:5** at **Full HD and 4K**, studio CRF-6 encode, scale/pad + `setsar=1`. |
| `ollama.py` | Local Ollama auto-detection and connection (`MMV_OLLAMA_URL`/`OLLAMA_HOST`), model listing, small-model preference for 16 GB machines, free local generation. |
| `diagnostics.py` | Automatic diagnostics: platform/Apple Silicon/RAM/disk, FFmpeg/FFprobe, Ollama, ComfyUI, GPU (nvidia-smi / MPS), package presence, bilingual suggested actions. CLI: `python -m mmv.vyrola.diagnostics [--json] [--report PATH]`. |
| `engine_matrix.py` | Mac M2 16 GB / Windows 11 engine matrix with explicit evidence levels (`verified` / `expected` / `not_recommended` / `paid_api`) — served in the UI and API. |
| `i18n.py` | FR/EN string map (73 keys × 2, parity enforced by tests) served at `/api/vyrola/i18n`. |

### Server — `webapp/vyrola_routes.py` (installed in `create_app`)
18 additive `/api/vyrola/...` routes (singers CRUD + reference images, analysis with
digest cache, scenario + per-scene re-roll + listing, estimates, diagnostics,
Ollama status/generate, export presets + source listing) plus `/vyrola.css`.
`webapp/mondo_web.py` gained only the project-panel literal (`singers`, `scenario`)
and one `install_vyrola_routes(app, store)` call.

### Interface — Ultra Premium (bleu nuit · bleu électrique · bleu néon)
- `webapp/vyrola.css`: full theme layer (dark default, light preserved) with neon
  accents, glow buttons, gradient surfaces, timeline/scene/estimate/matrix styling.
- `webapp/index.html`: Vyrola branding, **FR/EN toggle**, renumbered sidebar
  (12 sections), two new panels: **Virtual Singers** (02) and
  **Scenario & Timeline** (03 — analysis, scenario, waveform + scene timeline,
  per-scene regeneration, diagnostics, engine matrix), an
  **“Estimate before generating”** strip on the main action bar, and an
  **Export MP4** card in Finished Videos.
- `webapp/js/i18n.js`, `singers.js`, `scenario.js`, `vyrola.js` — new modules.
- Bilingual coverage: header, sidebar, operation bar and all Vyrola panels are
  fully FR/EN; legacy deep panels fall back to their embedded English text.

### Installation & launchers
- **`Vyrola Studio.command`** (macOS double-click): diagnostics → start → browser.
- **`Vyrola Studio.bat`** (Windows 11 double-click): diagnostics → `start.ps1` → browser.
- `pyproject.toml`: new console script `vyrola-studio-doctor`.
- Existing `install.sh` / `install.ps1` / `start.*` / `stop.*` preserved as-is.

### Tests (46 new, all passing)
`tests/test_vyrola_{emotion,singers,scenario,estimates,export,ollama,i18n,api}.py` +
`tests/vyrola_fixtures.py` (real synthesized audio/video fixtures). Highlights:
real librosa analysis on synthesized WAV, real FFmpeg exports in all four shapes
(and a 4K class), full HTTP lifecycle against the real FastAPI app, path-traversal
rejection on export.

### Documentation
`docs/VYROLA.md` (feature→engine map, API routes, install), `docs/VYROLA_ENGINES.md`
(honest hardware matrix + physical-Mac checklist), `docs/VYROLA_FIRST_TEST.md`
(first real test report), this report.

---

## 2. First real test (15-second clip) — results

Executed here with `tools/vyrola_first_test.py` (reproducible; report:
[docs/VYROLA_FIRST_TEST.md](docs/VYROLA_FIRST_TEST.md)):

| Step | Status |
|------|--------|
| 15 s test song (real WAV, 120 BPM, chords + kick + formant lead) | ✅ real |
| Beat/downbeat/section/energy analysis (Mondo engine) — 30 beats, 2 sections | ✅ real |
| Emotion layer — key A minor, mood mapped, lyric sentiment | ✅ real |
| Virtual singer cast (Aurora Vale) with identity anchors | ✅ real |
| Cinematic scenario — 3 scenes, arc opening → climax → outro | ✅ real |
| Storyboard frames (355 @ 1920×1080) | ⚙️ placeholder (watermarked synthetic cards) |
| 15 s master MP4 assembled with original audio (CRF-6) | ✅ real |
| Exports 9:16, 16:9, 1:1, 4:5 @ Full HD (verified dimensions) | ✅ real |
| Pre-generation estimate & waveform peaks | ✅ real |
| Webapp smoke (server, UI assets, FR strings, API) | ✅ real |
| Photorealistic scene generation (video model) | 🖥️ requires physical Mac / GPU |
| Singing lip-sync pass | 🖥️ requires physical Mac / GPU |
| Ollama enrichment round-trip | 🖥️ requires local Ollama (deterministic fallback ran) |

**Test suite:** 46/46 Vyrola tests pass. Full suite: the branch matches the base
commit failure-for-failure in this sandbox (107 pre-existing failures — missing
torch/transformers/ffprobe/GPU/network), i.e. **no regression**; the two UI
contract tests affected by the new sidebar panels were updated to cover them.

---

## 3. Operational features (real, in this environment)

- ✅ MP3/WAV import (Mondo upload API)
- ✅ Permanent virtual singers library (create/edit/delete/reference images, persistent)
- ✅ Reference images per singer (≤ 9), identity anchors for face consistency
- ✅ Automatic rhythm/beat/section/energy analysis (real librosa pipeline)
- ✅ Automatic emotion analysis + lyric sentiment (real signal computation)
- ✅ Automatic cinematic scenario + storyboard (deterministic, seed-stable)
- ✅ Per-scene regeneration (re-roll staging & prompt per scene)
- ✅ Timeline with audio waveform + scene blocks (FFmpeg peaks → canvas)
- ✅ Montage synchronized to the music (existing Mondo planner + assembly)
- ✅ Multi-clip queue (existing production queue)
- ✅ Export MP4 9:16 / 16:9 / 1:1 / 4:5, Full HD & 4K presets (CRF-6)
- ✅ Automatic project save (existing autosave)
- ✅ Pre-generation resource & cost estimation (arithmetic, honest labels)
- ✅ Ollama local auto-detection/connection (probe verified in tests; server not present here)
- ✅ Automatic diagnostics + dependency detection + bilingual report
- ✅ FR/EN interface (chrome + all Vyrola panels)
- ✅ macOS & Windows launchers with double-click + diagnostics
- ✅ No shop / no payment / no subscription / no commercial licensing — nothing added

## 4. Limitations (remaining)

1. **Photorealistic video generation and singing lip-sync are not executable in
   this sandbox** (CPU-only, no model weights, no GPU/MPS). The engines exist in
   the stack (ComfyUI graphs, `mmv/lipsync.py`); their Mac M2 status is honestly
   `expected`/`not_recommended` in `docs/VYROLA_ENGINES.md` until the physical-Mac
   checklist passes. **H3-local is explicitly not recommended on 16 GB M2.**
2. **FR translation covers the Vyrola chrome and workflow panels**; very deep
   legacy Mondo panels (vocabulary editor internals, OAP dialogs) remain in
   English with graceful fallback.
3. **Ollama enrichment** is implemented and tested against a mocked server; the
   sandbox has no Ollama instance, so the deterministic generator was used in the
   first test (this is the designed fallback).
4. **Lyric emotion** is a transparent bilingual lexicon heuristic, not a trained
   model; `analysis.lyrics_timed` accepts simple LRC timing.
5. **Scene video thumbnails** in the timeline show role/energy/mood blocks; image
   thumbnails require rendered frames from a real production run.
6. **ffprobe** was unavailable in the sandbox (ffmpeg is present); video metadata
   probes degrade gracefully.
7. The 4K export path is verified (2160×2160 produced in tests); 4K **generation**
   depends on the chosen backend's supported resolutions (existing catalog).

## 5. Reproduce everything

```bash
bash install.sh                     # or install.ps1 on Windows
python -m mmv.vyrola.diagnostics    # automatic diagnostics
python tools/vyrola_first_test.py   # the 15-second first real test
python -m pytest tests/test_vyrola_*.py -q
bash start.sh                       # or double-click "Vyrola Studio.command" / ".bat"
```

Nothing in this delivery triggers any expense: external engines require the
user's own API keys and explicit approval after a displayed estimate.
