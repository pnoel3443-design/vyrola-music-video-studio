"""FastWan adapter — Hao AI Lab FastVideo (FastWan2.1 / FastWan2.2 / FastWan-QAD / FP8).

Verified against ``hao-ai-lab/FastVideo`` v0.2.1 (Dec 2026):
- Official GPU installation supports **Linux or Windows WSL2** with Python
  3.10–3.12 and CUDA 12.6 or 13.0 (NOT bare native Windows).
- FastVideo pins ``torch==2.12.0`` and ``transformers>=5.15.0`` (conflicting
  with VYROLA's main venv), so this adapter ALWAYS invokes an **isolated venv**
  (``VYROLA_FASTVIDEO_VENV`` or ``~/vyrola-engines/fastvideo/.venv``).
- Excludes ``FastH3`` (MiniMax H3 territorial restrictions) and
  ``Lucy Edit Dev`` (non-commercial).
- Never triggers automatic heavy downloads and never fabricates benchmark data.
"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from .base import EngineStatus, GenerationRequest, GenerationResult, VideoEngine

LICENSE_EN = ("FastVideo code: Apache-2.0. TAEHV decoder: MIT. Wan/FastWan weights: Apache-2.0 "
              "(verify each Hugging Face checkpoint card before commercial packaging).")
LICENSE_FR = ("Code FastVideo : Apache-2.0. Décodeur TAEHV : MIT. Poids Wan/FastWan : Apache-2.0 "
              "(vérifier la carte Hugging Face de chaque checkpoint avant distribution commerciale).")

SUPPORTED_MODELS = {
    "fastwan21_1_3b": {
        "repo": "FastVideo/FastWan2.1-T2V-1.3B-Diffusers",
        "kind": "t2v",
        "min_vram_gb": 12.0,
        "default_res": (832, 480),
        "default_fps": 16,
        "default_frames": 81,
        "license": "Apache-2.0",
        "note_fr": "FastWan 2.1 1.3B distillé (480p T2V, CUDA).",
        "note_en": "FastWan 2.1 1.3B distilled (480p T2V, CUDA).",
    },
    "fastwan22_5b": {
        "repo": "FastVideo/FastWan2.2-TI2V-5B-FullAttn-Diffusers",
        "kind": "ti2v",
        "min_vram_gb": 16.0,
        "default_res": (1280, 704),
        "default_fps": 24,
        "default_frames": 121,
        "license": "Apache-2.0",
        "note_fr": "FastWan 2.2 5B (704p T2V/I2V, CUDA).",
        "note_en": "FastWan 2.2 5B (704p T2V/I2V, CUDA).",
    },
    "fastwan_qad_fp8_1_3b": {
        "repo": "FastVideo/FastWan-QAD-FP8-1.3B",
        "kind": "t2v",
        "min_vram_gb": 12.0,
        "min_sm": 89,   # Ada/Hopper+; falls back to bf16 dequant on older GPUs
        "default_res": (832, 480),
        "default_fps": 16,
        "default_frames": 81,
        "license": "Apache-2.0 (verify HF card)",
        "attention_backend": "SAGE_ATTN",
        "note_fr": "FastWan-QAD FP8 1.3B (Ada/Hopper sm89+, repli bf16 sur GPU plus anciens, TAEHV optionnel).",
        "note_en": "FastWan-QAD FP8 1.3B (Ada/Hopper sm89+, bf16 fallback on older GPUs, optional TAEHV).",
    },
    "fastwan_qad_1_3b": {
        "repo": "FastVideo/FastWan-QAD-1.3B",
        "kind": "t2v",
        "min_vram_gb": 16.0,
        "min_sm": 100,  # Blackwell NVFP4
        "default_res": (832, 480),
        "default_fps": 16,
        "default_frames": 81,
        "license": "Apache-2.0 (verify HF card)",
        "attention_backend": "ATTN_QAT_INFER",
        "note_fr": "FastWan-QAD 1.3B NVFP4 (NVIDIA Blackwell RTX 50xx+).",
        "note_en": "FastWan-QAD 1.3B NVFP4 (NVIDIA Blackwell RTX 50xx+).",
    },
}

_LOCK = threading.Lock()
_JOBS: dict[str, dict] = {}


def _is_linux() -> bool:
    return sys.platform.startswith("linux")


def inspect_nvidia_gpu() -> dict:
    """Detailed NVIDIA GPU probe (name, VRAM total/free, compute_cap, driver, CUDA, FP8/BF16)."""
    import re
    smi = shutil.which("nvidia-smi")
    info = {
        "has_nvidia": False, "nvidia_smi": smi or "", "gpus": [],
        "vram_gb": 0.0, "free_vram_gb": 0.0, "compute_sm": 0,
        "driver_version": "", "cuda_version": "",
        "supports_fp8": False, "supports_bf16": False,
        "is_wsl": False,
    }
    try:
        info["is_wsl"] = "microsoft" in Path("/proc/version").read_text(errors="ignore").lower()
    except OSError:
        pass
    if not smi:
        return info
    try:
        res = subprocess.run(
            [smi, "--query-gpu=name,memory.total,memory.free,compute_cap,driver_version",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=6,
        )
        if res.returncode != 0:
            return info
        for line in res.stdout.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 2:
                continue
            name = parts[0]
            try:
                tot = round(float(parts[1]) / 1024.0, 1)
                free = round(float(parts[2]) / 1024.0, 1) if len(parts) > 2 else 0.0
            except ValueError:
                tot, free = 0.0, 0.0
            sm = 0
            if len(parts) > 3 and "." in parts[3]:
                try:
                    maj, mn = parts[3].split(".", 1)
                    sm = int(maj) * 10 + int(mn)
                except ValueError:
                    pass
            drv = parts[4] if len(parts) > 4 else ""
            info["gpus"].append({"name": name, "vram_gb": tot, "free_vram_gb": free, "compute_sm": sm, "driver_version": drv})
            info["vram_gb"] = max(info["vram_gb"], tot)
            info["free_vram_gb"] = max(info["free_vram_gb"], free)
            info["compute_sm"] = max(info["compute_sm"], sm)
            if drv and not info["driver_version"]:
                info["driver_version"] = drv
        hdr = subprocess.run([smi], capture_output=True, text=True, timeout=5)
        m = re.search(r"CUDA Version:\s*([0-9]+(?:\.[0-9]+)?)", hdr.stdout or "")
        if m:
            info["cuda_version"] = m.group(1)
        info["has_nvidia"] = bool(info["gpus"])
        info["supports_fp8"] = info["compute_sm"] >= 89
        info["supports_bf16"] = info["compute_sm"] >= 80
    except (OSError, subprocess.SubprocessError):
        pass
    return info


def parse_fastwan_stage_timings(log_text: str) -> dict[str, float]:
    """Parse per-stage durations (seconds) from FastVideo CUDA stdout/stderr logs."""
    from .fastmetal import parse_stage_timings
    return parse_stage_timings(log_text)


def plan_fastwan_run(request: GenerationRequest, *, vram_gb: float = 0.0, compute_sm: int = 0,
                     model_key: str = "") -> dict:
    """Adaptive NVIDIA FastWan execution plan (TURBO never throttles PREMIUM/CINEMA)."""
    mode = (request.mode or "auto").strip().lower()
    opts = dict(request.engine_options or {})
    compact_vram = 0 < vram_gb < 16.0
    if model_key and model_key in SUPPORTED_MODELS:
        chosen = model_key
    elif mode in ("express", "turbo") or request.quality == "fast" or compact_vram:
        chosen = "fastwan_qad_fp8_1_3b" if (compute_sm >= 89 and "fastwan_qad_fp8_1_3b" in SUPPORTED_MODELS) else "fastwan21_1_3b"
    else:
        chosen = "fastwan22_5b" if ("fastwan22_5b" in SUPPORTED_MODELS and (vram_gb == 0 or vram_gb >= 16.0)) else "fastwan21_1_3b"
    spec = SUPPORTED_MODELS.get(chosen, SUPPORTED_MODELS["fastwan21_1_3b"])
    if mode in ("express", "turbo") and compact_vram:
        width, height = (352, 640) if request.aspect == "9:16" else (640, 352)
    elif mode in ("express", "turbo"):
        width, height = (480, 832) if request.aspect == "9:16" else (640, 352)
    elif mode in ("premium", "cinema") or (request.resolution or "").lower() in ("720p", "704p", "hd"):
        width, height = spec["default_res"]
    else:
        width, height = spec["default_res"]
    red_fps = str(opts.get("reduced_fps_rife") or "").strip().lower()
    fps = int(opts.get("fps") or request.fps or spec["default_fps"])
    rife_factor = 1
    if mode not in ("premium", "cinema") and not opts.get("already_interpolated"):
        if red_fps == "12_to_24":
            fps, rife_factor = 12, 2
        elif red_fps == "6_to_24":
            fps, rife_factor = 6, 4
    num_frames = max(9, int(round(float(request.seconds or 5.0) * fps)))
    num_frames = int(round((num_frames - 1) / 4) * 4) + 1
    steps = int(opts.get("steps") or (3 if mode == "turbo" else (6 if mode in ("premium", "cinema") else 4)))
    precision = str(opts.get("precision") or "").lower()
    if precision not in ("fp8", "bf16", "fp16"):
        precision = "fp8" if compute_sm >= 89 else ("bf16" if compute_sm >= 80 else "fp16")
    return {
        "model_key": chosen, "width": width, "height": height, "fps": fps,
        "target_fps": fps * rife_factor, "rife_factor": rife_factor,
        "num_frames": num_frames, "steps": steps, "precision": precision,
        "use_fp8": precision == "fp8", "use_taehv": mode in ("express", "turbo", "auto") and mode != "cinema",
        "already_interpolated": bool(opts.get("already_interpolated", False)),
    }


def _has_nvidia() -> tuple[bool, float, int]:
    """Return (has_nvidia, max_vram_gb, max_compute_sm)."""
    smi = shutil.which("nvidia-smi")
    if not smi:
        return False, 0.0, 0
    try:
        res = subprocess.run(
            [smi, "--query-gpu=memory.total,compute_cap", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=6,
        )
        if res.returncode != 0:
            return False, 0.0, 0
        max_vram, max_sm = 0.0, 0
        for line in res.stdout.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if parts and parts[0]:
                try:
                    max_vram = max(max_vram, float(parts[0]) / 1024.0)
                except ValueError:
                    pass
            if len(parts) > 1 and "." in parts[1]:
                try:
                    maj, minor = parts[1].split(".", 1)
                    max_sm = max(max_sm, int(maj) * 10 + int(minor))
                except ValueError:
                    pass
        return True, round(max_vram, 1), max_sm
    except (OSError, subprocess.SubprocessError):
        return False, 0.0, 0


def _min_weight_bytes() -> int:
    return 1 if os.environ.get("VYROLA_ALLOW_TINY_WEIGHTS", "").strip() == "1" else 1024


def find_venv_python() -> Path | None:
    """Locate the isolated FastVideo Python interpreter (never VYROLA's main venv)."""
    explicit = os.environ.get("VYROLA_FASTVIDEO_VENV", "").strip()
    candidates: list[Path] = []
    if explicit:
        p = Path(explicit).expanduser()
        candidates.extend([p / "bin" / "python", p / "Scripts" / "python.exe", p])
    for base in (
        Path.home() / "AI-ENGINES" / "FastVideo" / ".venv",
        Path.home() / "AI-ENGINES" / "fastvideo" / ".venv",
        Path.home() / "vyrola-engines" / "fastvideo" / ".venv",
        Path.home() / ".local" / "share" / "vyrola" / "venvs" / "fastvideo",
        Path.home() / "FastVideo" / ".venv",
    ):
        candidates.extend([base / "bin" / "python", base / "Scripts" / "python.exe"])
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def find_fastvideo_cli() -> Path | None:
    py = find_venv_python()
    if py:
        cli = py.parent / ("fastvideo.exe" if os.name == "nt" else "fastvideo")
        if cli.is_file():
            return cli
    found = shutil.which("fastvideo")
    return Path(found) if found else None


def candidate_model_roots() -> list[Path]:
    roots: list[Path] = []
    explicit = os.environ.get("VYROLA_FASTVIDEO_MODELS", "").strip()
    if explicit:
        roots.append(Path(explicit).expanduser())
    home = Path.home()
    roots.extend([
        home / "AI-ENGINES" / "models" / "fastwan",
        home / "AI-ENGINES" / "models",
        home / "vyrola-engines" / "models" / "fastwan",
        home / "FastVideo" / "models",
    ])
    return roots


def _has_real_weights(path: Path) -> bool:
    if not path.is_dir():
        return False
    min_b = _min_weight_bytes()
    for p in path.rglob("*"):
        if p.is_file() and p.suffix.lower() in (".safetensors", ".bin", ".pth") and p.stat().st_size >= min_b:
            return True
    return False


def find_local_models() -> list[str]:
    found: list[str] = []
    explicit = os.environ.get("VYROLA_FASTWAN_MODEL", "").strip()
    if explicit:
        p = Path(explicit).expanduser()
        if _has_real_weights(p):
            found.append(p.name)
    for root in candidate_model_roots():
        if not root.is_dir():
            continue
        for entry in sorted(root.iterdir()):
            if entry.is_dir() and "fastwan" in entry.name.lower() and entry.name not in found:
                if _has_real_weights(entry):
                    found.append(entry.name)
    return found


class FastWanEngine(VideoEngine):
    name = "fastwan"
    label = "FastWan / FastVideo (CUDA, Linux / WSL2)"

    def detect(self) -> EngineStatus:
        cli = find_fastvideo_cli()
        py = find_venv_python()
        has_gpu, vram_gb, sm = _has_nvidia()
        models = find_local_models()

        if os.name == "nt":
            return EngineStatus(
                name=self.name, label=self.label, status="incompatible",
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en=("FastVideo requires Linux or Windows WSL2 with CUDA 12.6/13.0 "
                           "(not bare native Windows). Use WSL2 or WanGP on Windows."),
                detail_fr=("FastVideo exige Linux ou Windows WSL2 avec CUDA 12.6/13.0 "
                           "(pas Windows natif). Utilisez WSL2 ou WanGP sur Windows."),
            )
        if platform.system() == "Darwin":
            return EngineStatus(
                name=self.name, label=self.label, status="incompatible",
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en="FastWan requires NVIDIA CUDA. On Apple Silicon Mac, use FastMetal (MLX) instead.",
                detail_fr="FastWan nécessite NVIDIA CUDA. Sur Mac Apple Silicon, utilisez FastMetal (MLX).",
            )
        if not has_gpu:
            return EngineStatus(
                name=self.name, label=self.label, status="incompatible",
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en="No NVIDIA GPU detected (nvidia-smi absent or no CUDA device).",
                detail_fr="Aucun GPU NVIDIA détecté (nvidia-smi absent ou aucun périphérique CUDA).",
            )
        if cli is None or py is None:
            return EngineStatus(
                name=self.name, label=self.label, status="theoretical",
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en=(f"NVIDIA GPU detected ({vram_gb} GB VRAM, sm{sm}). "
                           "FastVideo isolated venv not installed yet — install via Magic Smart Install."),
                detail_fr=(f"GPU NVIDIA détecté ({vram_gb} Go VRAM, sm{sm}). "
                           "Le venv isolé FastVideo n'est pas encore installé — utilisez Magic Smart Install."),
            )
        version = ""
        try:
            out = subprocess.run([str(py), "-c", "import fastvideo; print(getattr(fastvideo,'__version__',''))"],
                                 capture_output=True, text=True, timeout=10)
            if out.returncode != 0:
                return EngineStatus(
                    name=self.name, label=self.label, status="not_installed",
                    license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                    detail_en="FastVideo venv found, but 'fastvideo' package is not importable.",
                    detail_fr="Venv FastVideo trouvé, mais le paquet 'fastvideo' n'est pas importable.",
                )
            version = out.stdout.strip()
        except (OSError, subprocess.SubprocessError) as exc:
            return EngineStatus(
                name=self.name, label=self.label, status="not_installed",
                installed=False, running=False, url=str(cli), models=models,
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en=f"FastVideo venv import probe failed: {exc}",
                detail_fr=f"Échec de la vérification d'import du venv FastVideo : {exc}",
            )
        if not models:
            return EngineStatus(
                name=self.name, label=self.label, status="not_installed",
                installed=False, running=False, version=version, url=str(cli),
                models=[], license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en=(f"FastVideo {version} runtime found ({vram_gb} GB VRAM, sm{sm}), "
                           "but NO verified local FastWan checkpoint weights were detected."),
                detail_fr=(f"Runtime FastVideo {version} trouvé ({vram_gb} Go VRAM, sm{sm}), "
                           "mais AUCUN checkpoint FastWan local vérifié n'a été détecté."),
            )
        return EngineStatus(
            name=self.name, label=self.label, status="installed_untested",
            installed=True, running=True, version=version, url=str(cli),
            models=models, license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
            detail_en=f"FastVideo {version} ready in isolated venv ({vram_gb} GB VRAM, sm{sm}). Verified models: {', '.join(models)}.",
            detail_fr=f"FastVideo {version} prêt dans son venv isolé ({vram_gb} Go VRAM, sm{sm}). Modèles vérifiés : {', '.join(models)}.",
        )

    def capabilities(self) -> dict:
        return {
            "t2v": True, "i2v": True, "start_end_frames": False, "extend": False,
            "audio": False, "lip_sync": False, "max_seconds": 10, "batch": False,
            "pause": False, "quantized": ["fp8", "nvfp4", "bf16"],
            "models": list(SUPPORTED_MODELS.keys()),
        }

    def install_instructions(self) -> dict:
        return {
            "engine": self.name,
            "automatic": False,
            "isolated_venv": str(Path.home() / "vyrola-engines" / "fastvideo" / ".venv"),
            "commands": [
                "mkdir -p ~/vyrola-engines/fastvideo && cd ~/vyrola-engines/fastvideo",
                "python3.12 -m venv .venv && source .venv/bin/activate",
                "pip install --upgrade pip && pip install fastvideo fastvideo-kernels",
                "# Optional TAEHV decoder: hf download madebyollin/taehv taew2_1.pth --local-dir ~/vyrola-engines/models/taehv",
                "# Example model (Apache-2.0): hf download FastVideo/FastWan2.1-T2V-1.3B-Diffusers --local-dir ~/vyrola-engines/models/fastwan/FastWan2.1-T2V-1.3B-Diffusers",
            ],
            "note_en": "Requires Linux or Windows WSL2 with Python 3.10–3.12 and CUDA 12.6/13.0. Always kept in a separate venv.",
            "note_fr": "Exige Linux ou Windows WSL2 avec Python 3.10–3.12 et CUDA 12.6/13.0. Toujours isolé dans un venv dédié.",
        }

    def build_command(self, request: GenerationRequest, *, model_path: str,
                      model_key: str = "fastwan21_1_3b",
                      taehv_path: str = "", use_fp8: bool = False) -> tuple[list[str], dict]:
        """Build the exact ``fastvideo generate`` command (also unit-testable without GPU)."""
        cli = str(find_fastvideo_cli() or "fastvideo")
        spec = SUPPORTED_MODELS.get(model_key, SUPPORTED_MODELS["fastwan21_1_3b"])
        fps = int(request.fps or spec["default_fps"])
        width, height = spec["default_res"]
        if (request.resolution or "").lower() in ("480p", "sd"):
            width, height = 832, 480
        elif (request.resolution or "").lower() in ("720p", "704p", "hd") and spec["min_vram_gb"] >= 16:
            width, height = 1280, 704
        num_frames = max(9, int(round(float(request.seconds or 5.0) * fps)))
        # Wan expects num_frames % 4 == 1 (81 frames for 5s @ 16fps)
        num_frames = int(round((num_frames - 1) / 4) * 4) + 1
        out_path = str(Path(request.output or "fastwan-out.mp4").resolve())
        steps = 4 if request.quality == "fast" else (6 if request.quality == "ultra" else 4)

        cmd = [
            cli, "generate",
            "--model-path", model_path,
            "--prompt", request.prompt,
            "--width", str(width),
            "--height", str(height),
            "--num-frames", str(num_frames),
            "--fps", str(fps),
            "--num-inference-steps", str(steps),
            "--output-path", out_path,
        ]
        if request.seed:
            cmd += ["--seed", str(int(request.seed))]
        if request.start_image and Path(request.start_image).is_file():
            if spec.get("kind") != "ti2v":
                raise ValueError(
                    f"FastWan model '{model_key}' is T2V-only and does not accept --image-path. "
                    "Use fastwan22_5b (TI2V) for image-to-video."
                )
            cmd += ["--image-path", str(Path(request.start_image).resolve())]
        if taehv_path and Path(taehv_path).is_file():
            cmd += ["--taehv-checkpoint", str(Path(taehv_path).resolve())]
        opts = dict(request.engine_options or {})
        lora_path = str(opts.get("lora_path") or "").strip()
        if lora_path and Path(lora_path).is_file():
            lora_w = max(0.0, min(1.5, float(opts.get("lora_strength", 0.7))))
            if lora_w > 0.0:
                cmd += ["--lora-path", str(Path(lora_path).resolve()), "--lora-strength", f"{lora_w:.2f}"]

        env = dict(os.environ)
        if model_path and Path(model_path).is_dir():
            env.setdefault("HF_HUB_OFFLINE", "1")
            env.setdefault("TRANSFORMERS_OFFLINE", "1")
        backend = spec.get("attention_backend")
        if backend:
            env.setdefault("FASTVIDEO_ATTENTION_BACKEND", backend)
        if use_fp8:
            env.setdefault("FASTVIDEO_ATTENTION_BACKEND", "SAGE_ATTN")
        return cmd, env

    def _resolve_model_path(self, model_key: str) -> str:
        explicit = os.environ.get("VYROLA_FASTWAN_MODEL", "").strip()
        if explicit:
            p = Path(explicit).expanduser()
            if _has_real_weights(p):
                return str(p)
        spec = SUPPORTED_MODELS.get(model_key, SUPPORTED_MODELS["fastwan21_1_3b"])
        slug = spec["repo"].split("/")[-1].lower()
        fallback = ""
        for base in candidate_model_roots():
            if not base.is_dir():
                continue
            for entry in sorted(base.iterdir()):
                if not entry.is_dir() or "fastwan" not in entry.name.lower():
                    continue
                if not _has_real_weights(entry):
                    continue
                if entry.name.lower() == slug or slug in entry.name.lower():
                    return str(entry)
                if not fallback:
                    fallback = str(entry)
        return fallback

    def generate(self, request: GenerationRequest, *, model_key: str = "fastwan21_1_3b",
                 timeout: float = 1800.0) -> GenerationResult:
        status = self.detect()
        if not status.installed:
            return GenerationResult(ok=False, engine=self.name,
                                    message_en=status.detail_en, message_fr=status.detail_fr)
        model_path = self._resolve_model_path(model_key)
        if not model_path:
            return GenerationResult(
                ok=False, engine=self.name,
                message_en="No local FastWan model checkpoint found. Download one explicitly first (no auto-download).",
                message_fr="Aucun checkpoint FastWan local trouvé. Téléchargez-en un explicitement d'abord (aucun téléchargement automatique).",
            )
        out_path = Path(request.output or (Path.cwd() / f"fastwan-{uuid.uuid4().hex[:8]}.mp4"))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        request.output = str(out_path)
        cmd, env = self.build_command(request, model_path=model_path, model_key=model_key,
                                      taehv_path=os.environ.get("VYROLA_TAEHV_PATH", ""))
        job_id = f"fw-{uuid.uuid4().hex[:8]}"
        started = time.monotonic()
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, env=env, start_new_session=True)
        with _LOCK:
            _JOBS[job_id] = {"proc": proc, "state": "running", "started": started}
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.stop(job_id)
            with _LOCK:
                _JOBS[job_id]["state"] = "failed"
            return GenerationResult(ok=False, engine=self.name, job_id=job_id,
                                    message_en=f"FastWan timed out after {timeout:.0f}s.",
                                    message_fr=f"FastWan a dépassé le délai de {timeout:.0f} s.")
        elapsed = round(time.monotonic() - started, 2)
        with _LOCK:
            was_cancelled = _JOBS.get(job_id, {}).get("state") == "cancelled"
        if was_cancelled:
            return GenerationResult(ok=False, engine=self.name, job_id=job_id,
                                    message_en="FastWan generation cancelled.",
                                    message_fr="Génération FastWan annulée.")
        if proc.returncode != 0 or not out_path.is_file():
            with _LOCK:
                _JOBS[job_id]["state"] = "failed"
            err = (stderr or stdout or f"exit {proc.returncode}").strip()[-400:]
            return GenerationResult(ok=False, engine=self.name, job_id=job_id,
                                    message_en=f"FastWan failed: {err}",
                                    message_fr=f"Échec FastWan : {err}")
        stages = parse_fastwan_stage_timings(f"{stdout or ''}\n{stderr or ''}")
        with _LOCK:
            _JOBS[job_id]["state"] = "done"
            _JOBS[job_id]["elapsed_sec"] = elapsed
            _JOBS[job_id]["output"] = str(out_path)
            _JOBS[job_id]["stage_timings"] = stages
        measured_payload = {"total_seconds": elapsed, "stage_timings": stages}
        measured_payload.update({f"{k}_seconds": v for k, v in stages.items()})
        return GenerationResult(
            ok=True, engine=self.name, job_id=job_id,
            outputs=[str(out_path)], motion_kind="ai",
            seconds=request.seconds, resolution=request.resolution,
            measured=measured_payload,
            message_en=f"Generated with FastWan in {elapsed}s.",
            message_fr=f"Généré avec FastWan en {elapsed} s.",
        )

    def progress(self, job_id: str) -> dict:
        with _LOCK:
            entry = _JOBS.get(job_id)
            if not entry:
                return {"state": "unknown", "job_id": job_id}
            state = entry["state"]
            elapsed = round(time.monotonic() - entry["started"], 1) if state == "running" else entry.get("elapsed_sec", 0.0)
            return {"state": state, "job_id": job_id, "elapsed_sec": elapsed,
                    "pct": None if state == "running" else (100 if state == "done" else None),
                    "note": "FastVideo CLI does not expose step percentage; elapsed time is real."}

    def stop(self, job_id: str) -> bool:
        import signal
        with _LOCK:
            entry = _JOBS.get(job_id)
            if not entry:
                return False
            proc = entry.get("proc")
            entry["state"] = "cancelled"
        if proc and proc.poll() is None:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                return True
            except OSError:
                try:
                    proc.terminate()
                    return True
                except OSError:
                    return False
        return False
