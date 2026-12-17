"""FastMetal-QAD adapter — Hao AI Lab FastVideo native Apple Silicon MLX runtime.

Verified against ``hao-ai-lab/FastVideo`` v0.2.1 (Dec 2026):
- Runs **natively on Apple Silicon (macOS 14+ arm64)** via Metal / MLX.
- PyPI ``fastvideo[mlx]`` does NOT include the MLX example scripts — requires a
  cloned ``FastVideo`` repo installed into an isolated Python 3.12 venv with
  ``uv pip install -e ".[mlx]"`` (or ``pip install -e ".[mlx]"``).
- Checked-in MLX examples are **T2V-only** (I2V/TI2V stay on CUDA or Phosphene).
- CUDA ``FastWan-QAD`` checkpoints are explicitly refused on MLX.
- Memory-safe: never offers ``14B`` on Macs with < 32 GB unified memory.
- Licences: FastVideo source Apache-2.0; MLX, vendored TAEHV & MLX RIFE MIT;
  verify each ``FastVideo/FastMetal-*-QAD`` Hugging Face card before commercial packaging.
"""
from __future__ import annotations

import os
import platform
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from .base import EngineStatus, GenerationRequest, GenerationResult, VideoEngine

LICENSE_EN = ("FastVideo: Apache-2.0. MLX, TAEHV & MLX RIFE: MIT. "
              "FastMetal-QAD weights distilled from Wan2.1/2.2 (verify HF card before commercial packaging).")
LICENSE_FR = ("FastVideo : Apache-2.0. MLX, TAEHV et MLX RIFE : MIT. "
              "Poids FastMetal-QAD distillés de Wan2.1/2.2 (vérifier la carte HF avant distribution commerciale).")

SUPPORTED_MODELS = {
    "fastmetal_1_3b": {
        "repo": "FastVideo/FastMetal-1.3B-QAD",
        "script": "mlx_wan_prompt_to_video.py",
        "min_ram_gb": 16.0,
        "default_size": (832, 480),
        "fps": 16,
        "frames": 81,
        "steps": 3,
        "flow_shift": 8.0,
        "approx_dit_gb": 1.4,
        "license": "Apache-2.0 (verify HF card)",
        "note_fr": "FastMetal 1.3B QAD (480p T2V, Mac Apple Silicon 16 Go+).",
        "note_en": "FastMetal 1.3B QAD (480p T2V, Apple Silicon 16 GB+).",
    },
    "fastmetal_5b": {
        "repo": "FastVideo/FastMetal-5B-QAD",
        "script": "mlx_wan22_generate.py",
        "min_ram_gb": 16.0,
        "default_size": (1280, 704),
        "fps": 24,
        "frames": 121,
        "steps": 3,
        "flow_shift": 5.0,
        "approx_dit_gb": 4.9,
        "license": "Apache-2.0 (verify HF card)",
        "note_fr": "FastMetal 5B QAD (704p T2V, Mac Apple Silicon 16 Go+, option --fast-factor RIFE).",
        "note_en": "FastMetal 5B QAD (704p T2V, Apple Silicon 16 GB+, optional --fast-factor RIFE).",
    },
    "fastmetal_14b": {
        "repo": "FastVideo/FastMetal-14B-QAD",
        "script": "mlx_wan_prompt_to_video.py",
        "min_ram_gb": 36.0,
        "default_size": (832, 480),
        "fps": 16,
        "frames": 81,
        "steps": 3,
        "flow_shift": 8.0,
        "approx_dit_gb": 14.0,
        "license": "Apache-2.0 (verify HF card)",
        "note_fr": "FastMetal 14B QAD (480p T2V haute qualité, Mac Apple Silicon 36 Go+ requis).",
        "note_en": "FastMetal 14B QAD (480p T2V high quality, Apple Silicon 36 GB+ required).",
    },
}

_LOCK = threading.Lock()
_JOBS: dict[str, dict] = {}


def _is_apple_silicon() -> bool:
    return sys.platform == "darwin" and platform.machine() == "arm64"


def _macos_major() -> int:
    if sys.platform != "darwin":
        return 0
    try:
        ver = platform.mac_ver()[0]
        return int(ver.split(".", 1)[0]) if ver else 0
    except ValueError:
        return 0


def find_repo() -> Path | None:
    explicit = os.environ.get("VYROLA_FASTVIDEO_REPO", "").strip()
    candidates = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    candidates.extend([
        Path.home() / "vyrola-engines" / "FastVideo",
        Path.home() / "vyrola-engines" / "fastvideo",
        Path.home() / "FastVideo",
    ])
    for root in candidates:
        if root.is_dir() and (find_script(root, "mlx_wan_prompt_to_video.py") or find_script(root, "mlx_wan22_generate.py")):
            return root
    return None


def find_script(repo: Path | None, filename: str) -> Path | None:
    if not repo or not repo.is_dir():
        return None
    for rel in (
        Path("examples/inference/mlx") / filename,
        Path("examples/inference") / filename,
        Path("examples/mlx") / filename,
        Path("examples") / filename,
        Path(filename),
    ):
        cand = repo / rel
        if cand.is_file():
            return cand
    matches = list(repo.rglob(filename))
    return matches[0] if matches else None


def find_venv_python(repo: Path | None = None) -> Path | None:
    explicit = os.environ.get("VYROLA_FASTVIDEO_MLX_VENV", "").strip() or os.environ.get("VYROLA_FASTVIDEO_VENV", "").strip()
    candidates: list[Path] = []
    if explicit:
        p = Path(explicit).expanduser()
        candidates.extend([p / "bin" / "python", p])
    if repo:
        candidates.append(repo / ".venv" / "bin" / "python")
    for base in (
        Path.home() / "vyrola-engines" / "fastmetal" / ".venv",
        Path.home() / "vyrola-engines" / "FastVideo" / ".venv",
        Path.home() / ".local" / "share" / "vyrola" / "venvs" / "fastmetal",
    ):
        candidates.append(base / "bin" / "python")
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def find_local_models() -> list[str]:
    roots = [
        os.environ.get("VYROLA_FASTMETAL_MODELS", "").strip(),
        str(Path.home() / "vyrola-engines" / "models" / "fastmetal"),
        str(Path.home() / "FastVideo" / "models"),
    ]
    found: list[str] = []
    for raw in roots:
        if not raw:
            continue
        root = Path(raw).expanduser()
        if not root.is_dir():
            continue
        for entry in sorted(root.iterdir()):
            if entry.is_dir() and "fastmetal" in entry.name.lower() and entry.name not in found:
                found.append(entry.name)
    return found


def pick_model_for_ram(ram_gb: float, quality: str = "balanced") -> str:
    if quality == "ultra" and ram_gb >= 32:
        return "fastmetal_14b"
    if quality in ("balanced", "ultra") and ram_gb >= 15:
        return "fastmetal_5b"
    return "fastmetal_1_3b"


class FastMetalEngine(VideoEngine):
    name = "fastmetal"
    label = "FastMetal-QAD (Apple Silicon, MLX)"

    def detect(self) -> EngineStatus:
        if not _is_apple_silicon():
            return EngineStatus(
                name=self.name, label=self.label, status="incompatible",
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en="FastMetal runs natively on Apple Silicon Macs (macOS 14+ arm64) only.",
                detail_fr="FastMetal fonctionne nativement sur Mac Apple Silicon (macOS 14+ arm64) uniquement.",
            )
        major = _macos_major()
        if major and major < 14:
            return EngineStatus(
                name=self.name, label=self.label, status="incompatible",
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en=f"macOS 14+ is required for MLX (detected macOS {major}).",
                detail_fr=f"macOS 14+ est requis pour MLX (macOS {major} détecté).",
            )
        from mmv.nexora.resources import total_ram_gb
        ram = total_ram_gb()
        if ram and ram < 15:
            return EngineStatus(
                name=self.name, label=self.label, status="not_recommended",
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en=f"FastMetal requires at least 16 GB unified memory (detected {ram:.0f} GB).",
                detail_fr=f"FastMetal nécessite au moins 16 Go de mémoire unifiée ({ram:.0f} Go détectés).",
            )
        repo = find_repo()
        py = find_venv_python(repo)
        models = find_local_models()
        if not repo or not py:
            return EngineStatus(
                name=self.name, label=self.label, status="theoretical",
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en=(f"Apple Silicon Mac ({ram:.0f} GB) compatible with FastMetal-QAD. "
                           "Clone FastVideo and run `uv pip install -e \".[mlx]\"` inside an isolated venv."),
                detail_fr=(f"Mac Apple Silicon ({ram:.0f} Go) compatible avec FastMetal-QAD. "
                           "Clonez FastVideo et lancez `uv pip install -e \".[mlx]\"` dans un venv isolé."),
            )
        try:
            check = subprocess.run([str(py), "-c", "import mlx, fastvideo; print(getattr(fastvideo,'__version__',''))"],
                                   capture_output=True, text=True, timeout=10)
            if check.returncode != 0:
                return EngineStatus(
                    name=self.name, label=self.label, status="not_installed",
                    license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                    detail_en="FastVideo repo found, but `mlx` or `fastvideo` is not importable in its venv.",
                    detail_fr="Dépôt FastVideo trouvé, mais `mlx` ou `fastvideo` n'est pas importable dans son venv.",
                )
            version = check.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            version = ""
        return EngineStatus(
            name=self.name, label=self.label, status="installed_untested",
            installed=True, running=True, version=version, url=str(repo),
            models=models, license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
            detail_en=f"FastMetal MLX ready ({repo.name}, {ram:.0f} GB unified). Local models: {len(models)}. T2V-only.",
            detail_fr=f"FastMetal MLX prêt ({repo.name}, {ram:.0f} Go unifiés). Modèles locaux : {len(models)}. T2V uniquement.",
        )

    def capabilities(self) -> dict:
        return {
            "t2v": True, "i2v": False, "start_end_frames": False, "extend": False,
            "audio": False, "lip_sync": False, "max_seconds": 10, "batch": False,
            "pause": False, "quantized": ["int8_qad"],
            "models": list(SUPPORTED_MODELS.keys()),
            "t2v_only_note_en": "Checked-in FastMetal MLX scripts support text-to-video only (no image-to-video).",
            "t2v_only_note_fr": "Les scripts FastMetal MLX officiels gèrent uniquement le texte-vers-vidéo (pas d'image-vers-vidéo).",
        }

    def install_instructions(self) -> dict:
        return {
            "engine": self.name,
            "automatic": False,
            "isolated_repo": str(Path.home() / "vyrola-engines" / "FastVideo"),
            "commands": [
                "mkdir -p ~/vyrola-engines && cd ~/vyrola-engines",
                "git clone https://github.com/hao-ai-lab/FastVideo.git && cd FastVideo",
                "uv venv --python 3.12 .venv && source .venv/bin/activate",
                "uv pip install -e '.[mlx]'",
                "# 1.3B (16 GB+ Mac, ~1.4 GB DiT): hf download FastVideo/FastMetal-1.3B-QAD --local-dir ~/vyrola-engines/models/fastmetal/FastMetal-1.3B-QAD",
                "# 5B (16 GB+ Mac, ~4.9 GB DiT):   hf download FastVideo/FastMetal-5B-QAD --local-dir ~/vyrola-engines/models/fastmetal/FastMetal-5B-QAD",
            ],
            "note_en": "Note: PyPI `fastvideo[mlx]` omits cookbook scripts; editable clone install is required. FFmpeg must also be installed (`brew install ffmpeg`).",
            "note_fr": "Note : le paquet PyPI `fastvideo[mlx]` n'inclut pas les scripts d'exemple ; l'installation clonée en mode éditable est requise. FFmpeg doit aussi être installé (`brew install ffmpeg`).",
        }

    def build_command(self, request: GenerationRequest, *, model_root: str,
                      model_key: str = "fastmetal_1_3b",
                      python_exe: str = "python", script_path: str = "",
                      fast_rife: bool = False, fast_factor: int = 2) -> list[str]:
        """Build the exact MLX script invocation (unit-testable on any OS)."""
        if "fastwan" in Path(model_root).name.lower():
            raise ValueError(
                "CUDA FastWan checkpoints cannot run on FastMetal MLX — use a FastMetal-*-QAD checkpoint instead."
            )
        spec = SUPPORTED_MODELS.get(model_key, SUPPORTED_MODELS["fastmetal_1_3b"])
        width, height = spec["default_size"]
        fps = int(request.fps or spec["fps"])
        raw_frames = max(9, int(round(float(request.seconds or 5.0) * fps)))
        num_frames = int(round((raw_frames - 1) / 4) * 4) + 1
        out_path = str(Path(request.output or "fastmetal-out.mp4").resolve())
        script = script_path or spec["script"]

        if spec["script"] == "mlx_wan22_generate.py":
            cmd = [
                python_exe, script,
                "--model-root", model_root,
                "--prompt", request.prompt,
                "--height", str(height),
                "--width", str(width),
                "--fps", str(fps),
                "--flow-shift", str(spec["flow_shift"]),
                "--output-path", out_path,
            ]
            if request.seed:
                cmd += ["--seed", str(int(request.seed))]
            if fast_rife:
                cmd += ["--fast-factor", str(max(2, int(fast_factor)))]
        else:
            cmd = [
                python_exe, script,
                "--model-root", model_root,
                "--prompt", request.prompt,
                "--height", str(height),
                "--width", str(width),
                "--num-frames", str(num_frames),
                "--num-inference-steps", str(spec["steps"]),
                "--flow-shift", str(spec["flow_shift"]),
                "--fps", str(fps),
                "--output-path", out_path,
            ]
            if request.seed:
                cmd += ["--seed", str(int(request.seed))]
            if fast_rife:
                cmd += ["--fast", "--fast-factor", str(max(2, int(fast_factor)))]
        return cmd

    def _resolve_model_root(self, model_key: str) -> str:
        explicit = os.environ.get("VYROLA_FASTMETAL_MODEL", "").strip()
        if explicit and Path(explicit).is_dir():
            return explicit
        base = Path(os.environ.get("VYROLA_FASTMETAL_MODELS",
                                   str(Path.home() / "vyrola-engines" / "models" / "fastmetal"))).expanduser()
        spec = SUPPORTED_MODELS.get(model_key, SUPPORTED_MODELS["fastmetal_1_3b"])
        slug = spec["repo"].split("/")[-1]
        if (base / slug).is_dir():
            return str(base / slug)
        if base.is_dir():
            for entry in sorted(base.iterdir()):
                if entry.is_dir() and "fastmetal" in entry.name.lower():
                    return str(entry)
        return ""

    def generate(self, request: GenerationRequest, *, model_key: str = "",
                 fast_rife: bool = False, timeout: float = 3600.0) -> GenerationResult:
        status = self.detect()
        if not status.installed:
            return GenerationResult(ok=False, engine=self.name,
                                    message_en=status.detail_en, message_fr=status.detail_fr)
        if request.start_image and request.start_image.strip():
            return GenerationResult(
                ok=False, engine=self.name,
                message_en=("FastMetal MLX checked-in scripts support text-to-video only. "
                            "Remove the source image, or use Phosphene / FFmpeg camera motion for image-to-video."),
                message_fr=("Les scripts FastMetal MLX officiels ne gèrent que le texte-vers-vidéo. "
                            "Retirez l'image source, ou utilisez Phosphene / FFmpeg pour animer une image."),
            )
        from mmv.nexora.resources import total_ram_gb
        ram = total_ram_gb()
        chosen_key = model_key or pick_model_for_ram(ram, request.quality)
        spec = SUPPORTED_MODELS.get(chosen_key, SUPPORTED_MODELS["fastmetal_1_3b"])
        if ram and ram < spec["min_ram_gb"] - 1.0:
            return GenerationResult(
                ok=False, engine=self.name,
                message_en=f"{chosen_key} requires {spec['min_ram_gb']:.0f} GB unified memory (detected {ram:.0f} GB).",
                message_fr=f"{chosen_key} nécessite {spec['min_ram_gb']:.0f} Go de mémoire unifiée ({ram:.0f} Go détectés).",
            )
        repo = find_repo()
        py = find_venv_python(repo)
        script = find_script(repo, spec["script"])
        if not repo or not py or not script:
            return GenerationResult(
                ok=False, engine=self.name,
                message_en=f"Missing FastMetal script {spec['script']} — clone FastVideo with `uv pip install -e '.[mlx]'`.",
                message_fr=f"Script FastMetal {spec['script']} introuvable — clonez FastVideo avec `uv pip install -e '.[mlx]'`.",
            )
        model_root = self._resolve_model_root(chosen_key)
        if not model_root:
            return GenerationResult(
                ok=False, engine=self.name,
                message_en="No local FastMetal-QAD checkpoint found. Download one explicitly first (no auto-download).",
                message_fr="Aucun checkpoint FastMetal-QAD local trouvé. Téléchargez-en un explicitement d'abord (aucun téléchargement automatique).",
            )
        out_path = Path(request.output or (Path.cwd() / f"fastmetal-{uuid.uuid4().hex[:8]}.mp4"))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        request.output = str(out_path)
        cmd = self.build_command(request, model_root=model_root, model_key=chosen_key,
                                 python_exe=str(py), script_path=str(script),
                                 fast_rife=fast_rife or request.quality == "fast")
        job_id = f"fm-{uuid.uuid4().hex[:8]}"
        started = time.monotonic()
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, cwd=str(repo), start_new_session=True)
        with _LOCK:
            _JOBS[job_id] = {"proc": proc, "state": "running", "started": started}
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.stop(job_id)
            with _LOCK:
                _JOBS[job_id]["state"] = "failed"
            return GenerationResult(ok=False, engine=self.name, job_id=job_id,
                                    message_en=f"FastMetal timed out after {timeout:.0f}s.",
                                    message_fr=f"FastMetal a dépassé le délai de {timeout:.0f} s.")
        elapsed = round(time.monotonic() - started, 2)
        with _LOCK:
            was_cancelled = _JOBS.get(job_id, {}).get("state") == "cancelled"
        if was_cancelled:
            return GenerationResult(ok=False, engine=self.name, job_id=job_id,
                                    message_en="FastMetal generation cancelled.",
                                    message_fr="Génération FastMetal annulée.")
        if proc.returncode != 0 or not out_path.is_file():
            with _LOCK:
                _JOBS[job_id]["state"] = "failed"
            err = (stderr or stdout or f"exit {proc.returncode}").strip()[-400:]
            return GenerationResult(ok=False, engine=self.name, job_id=job_id,
                                    message_en=f"FastMetal failed: {err}",
                                    message_fr=f"Échec FastMetal : {err}")
        with _LOCK:
            _JOBS[job_id]["state"] = "done"
            _JOBS[job_id]["elapsed_sec"] = elapsed
            _JOBS[job_id]["output"] = str(out_path)
        return GenerationResult(
            ok=True, engine=self.name, job_id=job_id,
            outputs=[str(out_path)], motion_kind="ai",
            seconds=request.seconds, resolution=f"{spec['default_size'][0]}x{spec['default_size'][1]}",
            measured={"total_seconds": elapsed},
            message_en=f"Generated with FastMetal ({chosen_key}) in {elapsed}s.",
            message_fr=f"Généré avec FastMetal ({chosen_key}) en {elapsed} s.",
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
                    "note": "FastMetal CLI does not expose step percentage; elapsed time is real."}

    def stop(self, job_id: str) -> bool:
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
