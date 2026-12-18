"""Engine compatibility matrix for Mac M2 (16 GB) and Windows 11.

Every entry carries an explicit evidence level — the studio never claims a
engine is compatible without proof:

- ``verified``         — actually executed and measured in our automated tests
  (CPU sandbox) or on the target machine, and recorded in the test report.
- ``expected``         — technically plausible (official project support or
  widely reported community use) but NOT yet verified on a physical Mac M2 16 GB;
  treat as unproven until the machine test passes.
- ``not_recommended``  — known to exceed 16 GB unified memory or lacking an
  Apple Silicon path; do not promise it.
- ``paid_api``         — works through an external provider with the user's own
  key; spend happens only with explicit user approval (estimates shown first).
"""
from __future__ import annotations

VERIFIED_HERE = "verified: ran in the automated CPU test suite (see docs/VYROLA_REPORT.md)"
EXPECTED_M2 = "expected: not yet verified on a physical Mac M2 16 GB — run the machine checklist"
NOT_RECOMMENDED = "not recommended on 16 GB unified memory without heavy quantization / offload"
PAID_API = "paid API: your own key, explicit approval and cost estimate required before any call"

MATRIX = [
    {
        "task": "analysis", "engine": "Mondo analyzer (librosa, CPU)",
        "mac_m2_16gb": "verified", "windows_11": "verified",
        "evidence": VERIFIED_HERE,
        "notes": "Beat/downbeat/section/energy analysis runs on CPU; verified on audio fixtures in tests/test_vyrola_*.py.",
    },
    {
        "task": "analysis", "engine": "Vyrola emotion layer (librosa features, CPU)",
        "mac_m2_16gb": "verified", "windows_11": "verified",
        "evidence": VERIFIED_HERE,
        "notes": "Key/mode, valence/arousal heuristic and lyric sentiment; deterministic, no model download.",
    },
    {
        "task": "scenario", "engine": "Vyrola deterministic scenario planner",
        "mac_m2_16gb": "verified", "windows_11": "verified",
        "evidence": VERIFIED_HERE,
        "notes": "Offline scene plan, storyboard beats and prompts; no network, no cost.",
    },
    {
        "task": "scenario", "engine": "Ollama local LLM (llama3.2:3b / qwen2.5:3b)",
        "mac_m2_16gb": "expected", "windows_11": "expected",
        "evidence": EXPECTED_M2,
        "notes": "3B–8B quantized models fit in 16 GB unified memory alongside the studio; detection and connection are automatic. Speed on M2 needs the physical-Mac test.",
    },
    {
        "task": "writing", "engine": "Mondo writer via llama.cpp server / OpenAI-compatible API",
        "mac_m2_16gb": "expected", "windows_11": "expected",
        "evidence": EXPECTED_M2,
        "notes": "Existing Mondo writer integration; local llama.cpp on Apple Silicon is reported to work, not verified here.",
    },
    {
        "task": "video", "engine": "Mondo local H3 graph (ComfyUI, MiniMax H3 ref-to-video)",
        "mac_m2_16gb": "not_recommended", "windows_11": "expected (24 GB+ CUDA)",
        "evidence": NOT_RECOMMENDED,
        "notes": "The bundled H3 workflow targets large CUDA VRAM; on 16 GB Apple Silicon it exceeds unified memory. Do not advertise it as an M2 feature.",
    },
    {
        "task": "video", "engine": "ComfyUI Wan 2.1/2.2 TI2V-1.3B (MPS)",
        "mac_m2_16gb": "expected", "windows_11": "expected (CUDA)",
        "evidence": EXPECTED_M2,
        "notes": "1.3B class image/text-to-video is the realistic local option for 16 GB; expect minutes per short clip on M2. Needs the physical-Mac benchmark before any claim.",
    },
    {
        "task": "video", "engine": "ComfyUI Wan 2.2 TI2V-5B (MPS)",
        "mac_m2_16gb": "not_recommended", "windows_11": "expected (CUDA 16 GB+)",
        "evidence": NOT_RECOMMENDED,
        "notes": "5B class needs quantization and still risks unified-memory pressure with the writer running.",
    },
    {
        "task": "video", "engine": "Cloud providers (WaveSpeed, Seedance, Wan 2.6 … via Mondo catalog)",
        "mac_m2_16gb": "paid_api", "windows_11": "paid_api",
        "evidence": PAID_API,
        "notes": "Real renderers with per-job rates in the Mondo catalog; the estimator shows the cost before you approve. No charge ever happens automatically.",
    },
    {
        "task": "lipsync", "engine": "LivePortrait (ComfyUI, MPS)",
        "mac_m2_16gb": "expected", "windows_11": "expected (CUDA)",
        "evidence": EXPECTED_M2,
        "notes": "Keeps the source face (identity-preserving by design); community MPS support exists, unverified on M2 16 GB here.",
    },
    {
        "task": "lipsync", "engine": "SadTalker",
        "mac_m2_16gb": "expected", "windows_11": "verified (CUDA expected)",
        "evidence": EXPECTED_M2,
        "notes": "Older but lighter; runs on CPU (slow) and is reported on MPS. Singing lip-sync quality is limited for fast lyrics.",
    },
    {
        "task": "lipsync", "engine": "LatentSync / MuseTalk",
        "mac_m2_16gb": "not_recommended", "windows_11": "expected (CUDA)",
        "evidence": NOT_RECOMMENDED,
        "notes": "CUDA-oriented projects without a maintained MPS path; keep them for Windows/Linux GPU machines.",
    },
    {
        "task": "assembly", "engine": "Mondo final assembly (FFmpeg, CPU)",
        "mac_m2_16gb": "verified", "windows_11": "verified",
        "evidence": VERIFIED_HERE,
        "notes": "Frame-exact trim/join + original audio restore + CRF-6 encode; exercised by the 15-second first-test pipeline and export tests.",
    },
    {
        "task": "export", "engine": "Vyrola export presets (9:16, 16:9, 1:1, 4:5 · FHD/4K)",
        "mac_m2_16gb": "verified", "windows_11": "verified",
        "evidence": VERIFIED_HERE,
        "notes": "FFmpeg scale/pad to every delivery shape at the studio's CRF-6 quality; real exports produced in tests and in the first test report.",
    },
    {
        "task": "image", "engine": "MFLUX FLUX.2-klein-4B (persistent worker, 4-bit MLX, Apache-2.0)",
        "mac_m2_16gb": "verified_cli (39.66 s / 71.39 s float16 baseline)", "windows_11": "not_recommended (macOS MLX)",
        "evidence": EXPECTED_M2,
        "notes": "Persistent worker eliminates ~5 s reload; float16 already used in M2 baseline. Experimental Flux2KVCache OFF by default. PREMIUM/CINEMA keep native resolution.",
    },
    {
        "task": "image", "engine": "stable-diffusion.cpp / sd-cli (MIT, optional external CLI)",
        "mac_m2_16gb": "experimental (Metal 3D-conv VAE slower than mflux)", "windows_11": "expected (CUDA/Vulkan)",
        "evidence": EXPECTED_M2,
        "notes": "Detection-only optional backend; prefer mflux on Apple Silicon and CUDA on Windows/Linux.",
    },
    {
        "task": "video_i2v", "engine": "mlx-video Wan 2.2 TI2V-5B (Apple Silicon MLX, optional external)",
        "mac_m2_16gb": "not_tested (experimental adapter)", "windows_11": "not_recommended (macOS MLX)",
        "evidence": EXPECTED_M2,
        "notes": "Wan 2.2 weights Apache-2.0; verify wrapper license. Complements T2V-only FastMetal MLX. Not tested on hardware yet.",
    },
    {
        "task": "video_t2v", "engine": "FastMetal-QAD (FastVideo MLX, persistent worker + Lot A fallback)",
        "mac_m2_16gb": "recommended (1.3B/5B INT8 QAD, T2V-only, no LoRA)", "windows_11": "not_applicable (macOS MLX)",
        "evidence": EXPECTED_M2,
        "notes": "Apache-2.0 weights; TAEHV/rife-mlx MIT. No --lora support in quantized QAD weights.",
    },
    {
        "task": "video_ti2v", "engine": "FastWan / FastVideo CUDA (Linux / Windows WSL2)",
        "mac_m2_16gb": "not_applicable (CUDA only)", "windows_11": "recommended_wsl2 (NVIDIA >= 8 GB; FP8 on sm>=89)",
        "evidence": EXPECTED_M2,
        "notes": "Apache-2.0. Requires WSL2 on Windows 11. Supports 1.3B, 5B, --lora-path.",
    },
    {
        "task": "video_ti2v", "engine": "stable-diffusion.cpp (FastWan 2.2 TI2V-5B GGUF, I2V)",
        "mac_m2_16gb": "optional (Metal, not benchmarked here)", "windows_11": "recommended_native (CUDA/Vulkan, no WSL2 needed)",
        "evidence": EXPECTED_M2,
        "notes": "MIT binary, Apache-2.0 weights. Supports --lora-model-dir + <lora:name:w>.",
    },
    {
        "task": "video_ti2v", "engine": "WanGP / Wan2GP (native Windows bridge, external)",
        "mac_m2_16gb": "not_applicable", "windows_11": "optional_native (personal/non-hosted use only)",
        "evidence": EXPECTED_M2,
        "notes": "WanGP Community License 2.0 — bans paid wrapping/hosted service. Supports activated_loras.",
    },
    {
        "task": "video_t2v", "engine": "LightX2V (CUDA optional, FP8/INT8/NVFP4)",
        "mac_m2_16gb": "not_applicable", "windows_11": "optional_wsl2_or_native (not tested here)",
        "evidence": EXPECTED_M2,
        "notes": "Apache-2.0 code. Kept optional behind universal_engine selector.",
    },
]


def matrix() -> list[dict]:
    return [dict(entry) for entry in MATRIX]


def for_platform(platform: str) -> list[dict]:
    key = "mac_m2_16gb" if platform.lower().startswith("mac") else "windows_11"
    return [{**entry, "status": entry[key]} for entry in MATRIX]
