# Vyrola engine compatibility — Mac M2 (16 GB) and Windows 11

**Rule of this document: no engine is claimed compatible without evidence.**
Every row states its evidence level, and the same table is served in the app
(`Scenario & Timeline → Engine compatibility`, `GET /api/vyrola/engine-matrix`).

Evidence levels:

| Level | Meaning |
|-------|---------|
| ✅ `verified` | Actually executed and measured in the automated test suite (CPU sandbox) or on the target machine — see [VYROLA_FIRST_TEST.md](VYROLA_FIRST_TEST.md) and `tests/test_vyrola_*.py`. |
| 🟠 `expected` | Technically plausible (official project support or widely reported community use) but **not yet verified on a physical Mac M2 16 GB**. Do not promise it before the machine checklist below passes. |
| 🔴 `not_recommended` | Known to exceed 16 GB unified memory or lacking an Apple Silicon path. |
| 💰 `paid_api` | Works through an external provider with **your own API key**; spend happens only with your explicit approval after a displayed estimate. |

## The matrix

| Task | Engine | Mac M2 16 GB | Windows 11 | Notes |
|------|--------|--------------|------------|-------|
| Analysis | Mondo analyzer (librosa, CPU) | ✅ verified | ✅ verified | Beats, downbeats, sections, energy — ran on real audio fixtures in the test suite. |
| Analysis | Vyrola emotion layer (librosa features) | ✅ verified | ✅ verified | Key/mode (Krumhansl-Schmuckler), valence/arousal heuristic, lyric sentiment. Deterministic, no downloads. |
| Scenario | Vyrola deterministic planner | ✅ verified | ✅ verified | Offline scene plan, storyboard beats, prompts with identity anchors. |
| Scenario | Ollama local LLM (llama3.2:3b, qwen2.5:3b) | 🟠 expected | 🟠 expected | 3B–8B quantized models fit 16 GB unified memory. Auto-detection is real; speed on M2 needs the physical-Mac pass. |
| Writing | Mondo writer via llama.cpp / OpenAI-compatible API | 🟠 expected | 🟠 expected | Existing Mondo integration; local llama.cpp on Apple Silicon is reported to work, unverified here. |
| Video | Mondo local H3 graph (ComfyUI, MiniMax H3 ref-to-video) | 🔴 not recommended | 🟠 expected (24 GB+ CUDA) | The bundled H3 workflow targets large CUDA VRAM. **Do not advertise H3-local on a 16 GB M2.** |
| Video | ComfyUI Wan 2.1 / 2.2 TI2V-**1.3B** (MPS) | 🟠 expected | 🟠 expected (CUDA) | The realistic local option for 16 GB. Expect minutes per short clip on M2. Needs the benchmark below before any claim. |
| Video | ComfyUI Wan 2.2 TI2V-5B (MPS) | 🔴 not recommended | 🟠 expected (CUDA 16 GB+) | 5B class needs quantization and still pressures unified memory alongside the writer. |
| Video | Cloud providers (WaveSpeed, Seedance, Wan 2.6 — Mondo catalog) | 💰 paid_api | 💰 paid_api | Real renderers, per-job rates shown by the estimator first. No charge ever happens automatically. |
| Lip-sync | LivePortrait (ComfyUI, MPS) | 🟠 expected | 🟠 expected (CUDA) | Identity-preserving by design (drives the source face). Community MPS support exists; unverified on M2 16 GB here. |
| Lip-sync | SadTalker | 🟠 expected | 🟠 expected | Lighter, older; runs on CPU (slow), reported on MPS. Singing lip-sync quality is limited on fast lyrics. |
| Lip-sync | LatentSync / MuseTalk | 🔴 not recommended | 🟠 expected (CUDA) | CUDA-oriented projects without a maintained MPS path. |
| Assembly | Mondo final assembly (FFmpeg, CPU) | ✅ verified | ✅ verified | Frame-exact trim/join + original audio + CRF-6 encode; exercised by the 15-second first test. |
| Export | Vyrola export presets (9:16 · 16:9 · 1:1 · 4:5, FHD/4K) | ✅ verified | ✅ verified | Real FFmpeg exports produced in `tests/test_vyrola_export.py` and the first test report. |
| Timeline | Waveform peaks + storyboard timeline (browser) | ✅ verified | ✅ verified | FFmpeg-computed peaks served to the canvas timeline. |

## Mac M2 16 GB — physical-machine checklist

Run this on the real Mac before upgrading any 🟠 `expected` row to ✅:

1. `python -m mmv.vyrola.diagnostics` — RAM, FFmpeg, Ollama, ComfyUI detection.
2. Ollama: `ollama pull llama3.2:3b` then generate a scenario in the app
   (free, local). Record tokens/s from the Ollama log.
3. ComfyUI on MPS: render one 3-second clip with Wan 2.1/2.2 TI2V-1.3B at
   480p. Record wall time and peak memory (Activity Monitor → Memory).
4. LivePortrait: drive one 3-second clip from a singer reference image.
5. Run `python tools/vyrola_first_test.py` and compare the report with
   [VYROLA_FIRST_TEST.md](VYROLA_FIRST_TEST.md).

Each step that passes is a real proof; move the row to `verified` **with the
measured numbers in the commit message**. Until then the app shows `expected`.

## Memory management on 16 GB

- The estimator (`estimate_before_generating`) warns when the estimated peak
  model memory exceeds 80 % of detected RAM — before anything is generated.
- Prefer one heavy model at a time: writer → video → lip-sync sequentially,
  never concurrently (the studio already serializes productions).
- On macOS, close other apps before video generation; unified memory is shared
  with the GPU and the OS.
- Windows 11: NVIDIA GPUs with 8 GB+ VRAM can run the same ComfyUI graphs;
  CPU fallbacks exist but are slow.

## Why some rows stay `expected`

This repository's automated tests run in a CPU-only Linux sandbox: no Apple
Silicon, no MPS, no CUDA GPU, and model weights are not bundled (multi-GB
downloads are a user decision). Anything GPU- or weights-dependent is therefore
honestly marked `expected` until measured on real hardware.
