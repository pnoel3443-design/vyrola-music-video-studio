# Vyrola Music Video Studio — architecture & feature mapping

Vyrola transforms the Mondo Music Video studio into an automatic cinematic
music-video creation app. **The Mondo engines are preserved**: Vyrola is an
additive layer (`mmv/vyrola/`, `webapp/vyrola_routes.py`, `webapp/vyrola.css`,
`webapp/js/{i18n,singers,scenario,vyrola}.js`) on top of the existing analysis,
planning, rendering and assembly pipeline.

## Feature → engine map

| Vyrola feature | Engine actually used | Where |
|----------------|---------------------|-------|
| MP3 / WAV import | Mondo upload API (`/api/upload?kind=song`) | `webapp/mondo_web.py` |
| Permanent virtual singers | New persistent library (JSON + reference images) | `mmv/vyrola/singers.py` |
| Reference image import | Singer reference images (≤ 9) + Mondo actor references | `mmv/vyrola/singers.py`, `mmv/actors.py` |
| Rhythm analysis | Mondo analyzer (librosa beat/downbeat/section engine) | `mmv/engine/analyze.py` (reused) |
| Lyrics analysis | Timed-LRC parsing + bilingual sentiment lexicon | `mmv/vyrola/scenario.py`, `mmv/vyrola/emotion.py` |
| Emotion analysis | Signal features + Krumhansl-Schmuckler key/mode + valence/arousal heuristic | `mmv/vyrola/emotion.py` |
| Automatic scenario | Deterministic cinematic planner (+ optional local Ollama) | `mmv/vyrola/scenario.py` |
| Cinematic storyboard | Scenario scenes with roles, shot scales, camera moves, prompts | `mmv/vyrola/scenario.py` |
| Video scene generation | Mondo render backends (ComfyUI local H3 / Comfy SDK / cloud catalog) | `mmv/render.py`, `mmv/engine/` (unchanged) |
| Singing lip-sync | Mondo lipsync module + LivePortrait/SadTalker on ComfyUI | `mmv/lipsync.py` (unchanged) |
| Face & identity preservation | Identity anchor block in every scene prompt + reference images | `mmv/vyrola/singers.py` → scene prompts |
| Automatic continuity control | Continuity rules + constant identity/wardrobe block per scene | `mmv/vyrola/scenario.py` |
| Individual scene regeneration | Per-scene re-roll API + Mondo passage takes | `mmv/vyrola/scenario.py`, `mmv/takes.py` |
| Timeline (thumbnails + waveform) | FFmpeg waveform peaks + canvas timeline | `mmv/waveform.py` (reused), `webapp/js/scenario.js` |
| Auto montage synchronized | Mondo beat-aware planner + frame-exact final assembly | `mmv/pipeline.py`, `mmv/final_assembly.py` (reused) |
| Multi-clip queue | Mondo production queue | `mmv/production_queue.py` (reused) |
| Export MP4 9:16 / 16:9 / 1:1 / 4:5 | Vyrola export presets (CRF-6, studio quality) | `mmv/vyrola/export.py` |
| Full HD & 4K export | Same presets at `full_hd` / `4k` classes | `mmv/vyrola/export.py` |
| Automatic project save | Mondo autosave project state | `webapp/js/project.js` (reused) |
| Resource & cost estimation | Arithmetic estimator over the render catalog + settings price estimates | `mmv/vyrola/estimates.py` |
| Ollama auto-detect/connect | Local HTTP probe (`/api/version`, `/api/tags`, `/api/generate`) | `mmv/vyrola/ollama.py` |
| Diagnostics | Hardware/dependency doctor | `mmv/vyrola/diagnostics.py` |
| FR / EN interface | String map served at `/api/vyrola/i18n` + `data-i18n` application | `mmv/vyrola/i18n.py`, `webapp/js/i18n.js` |

## API routes (all additive)

- `GET /api/vyrola/i18n?lang=fr|en` — interface strings
- `GET /api/vyrola/status` — Ollama, singers count, engine matrix, export presets
- `GET /api/vyrola/engine-matrix?platform=mac|windows`
- `GET|POST /api/vyrola/singers`, `GET|PUT|DELETE /api/vyrola/singers/{id}`
- `POST|DELETE|GET /api/vyrola/singers/{id}/references[/{file}]`
- `POST /api/vyrola/analyze` — beat/energy/emotion analysis (cached by song digest)
- `POST /api/vyrola/scenario`, `POST /api/vyrola/scenario/scene`, `GET /api/vyrola/scenarios[/{id}]`
- `POST /api/vyrola/estimate` — time/memory/jobs/cost estimate (arithmetic only)
- `GET /api/vyrola/diagnostics`, `GET /api/vyrola/ollama`, `POST /api/vyrola/ollama/generate`
- `GET /api/vyrola/exports/sources`, `POST /api/vyrola/export`

## Interface design

Night blue / electric blue / neon cyan theme layer (`webapp/vyrola.css`) over the
existing studio, with a **FR / EN** toggle in the header (persisted in
`localStorage`). The Vyrola chrome (header, sidebar, operation bar, and the
Virtual Singers, Scenario & Timeline, Export panels) is fully bilingual via
`data-i18n` keys; deeper legacy Mondo panels keep their embedded English text
where no key exists — the language map falls back gracefully.

## Install & launch

- macOS: install with `bash install.sh`, then double-click **`Vyrola Studio.command`**
  (runs the automatic diagnostics, starts the studio, opens the browser).
- Windows 11: install with `install.ps1`, then double-click **`Vyrola Studio.bat`**.
- Diagnostics only: `python -m mmv.vyrola.diagnostics` (or `vyrola-studio-doctor`).
- The existing `start.command` / `start.sh` / `start.ps1` launchers keep working.

## Costs

Nothing in the Vyrola layer spends money. Local engines (librosa, FFmpeg,
Ollama, ComfyUI) are free. External renderers run only through the existing
Mondo approval flow with **your own API keys**, after an estimate is displayed.
There is no shop, no payment, no subscription and no commercial licensing.

## Honesty policy

See [VYROLA_ENGINES.md](VYROLA_ENGINES.md) for the hardware matrix and its
evidence levels, and [VYROLA_FIRST_TEST.md](VYROLA_FIRST_TEST.md) for the
first-test report where every step is classified ✅ real / ⚙️ placeholder /
🖥️ requires the physical Mac.
