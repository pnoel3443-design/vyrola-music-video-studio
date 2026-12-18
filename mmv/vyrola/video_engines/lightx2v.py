"""LightX2V adapter — optional NVIDIA CUDA backend (Option 1B architecture prep).

Runtime:
- ``ModelTC/LightX2V`` — **Apache-2.0 license** (commercial use allowed).
- Supports few-step distilled inference, quantization (FP8 / INT8 / NVFP4 on Blackwell),
  caching and offloading for ``Wan 2.2`` (T2V & I2V).
- **Strictly optional — never installed or downloaded automatically.**
  Zero impact on macOS, AMD/Intel, or CPU-only machines.

Honesty note:
- Not tested on NVIDIA hardware inside this CPU-only Linux sandbox.
- On macOS, LightX2V's upstream desktop APP focuses on image models; for Mac video
  VYROLA routes to ``FastMetal`` (MLX, T2V) and ``stable-diffusion.cpp`` (I2V).
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .base import EngineStatus, GenerationRequest, GenerationResult, VideoEngine

LICENSE_EN = "ModelTC/LightX2V: Apache-2.0. Wan 2.2 weights & LightX2V distill models: Apache-2.0."
LICENSE_FR = "ModelTC/LightX2V : Apache-2.0. Poids Wan 2.2 et modèles distillés LightX2V : Apache-2.0."

_LOCK = threading.RLock()
_JOBS: dict[str, dict[str, Any]] = {}


def find_lightx2v_python() -> Path | None:
    """Locate an optional Python interpreter where ``lightx2v`` is installed."""
    explicit = os.environ.get("VYROLA_LIGHTX2V_PYTHON", "").strip()
    cands: list[Path] = [Path(explicit).expanduser()] if explicit else []
    home = Path.home()
    rel = ("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")
    cands.extend([
        home / "AI-ENGINES" / "lightx2v" / ".venv" / rel[0] / rel[1],
        home / "vyrola-engines" / "lightx2v" / ".venv" / rel[0] / rel[1],
    ])
    for py in cands:
        if not py.is_file():
            continue
        try:
            r = subprocess.run([str(py), "-c", "import lightx2v"], capture_output=True, timeout=8)
            if r.returncode == 0:
                return py
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def find_lightx2v_repo() -> Path | None:
    explicit = os.environ.get("VYROLA_LIGHTX2V_REPO", "").strip()
    cands = [Path(explicit).expanduser()] if explicit else []
    home = Path.home()
    cands.extend([home / "AI-ENGINES" / "lightx2v", home / "vyrola-engines" / "lightx2v"])
    for c in cands:
        if (c / "lightx2v").is_dir():
            return c
    return None


def find_local_models() -> list[dict[str, str]]:
    """Reuse existing Wan 2.2 / FastWan 2.2 checkpoints compatible with LightX2V."""
    explicit = os.environ.get("VYROLA_LIGHTX2V_MODELS", "").strip()
    roots = [Path(explicit).expanduser()] if explicit else []
    home = Path.home()
    roots.extend([
        home / "AI-ENGINES" / "models" / "lightx2v",
        home / "AI-ENGINES" / "models" / "wan",
        home / "AI-ENGINES" / "models" / "fastwan",
        home / "vyrola-engines" / "models" / "lightx2v",
    ])
    found: list[dict[str, str]] = []
    seen: set[str] = set()
    for r in roots:
        if not r.is_dir():
            continue
        for d in r.iterdir():
            if not d.is_dir():
                continue
            low = d.name.lower()
            if ("wan2.2" in low or "wan22" in low or "wan2.1" in low or "fastwan" in low) and any(d.iterdir()):
                rp = str(d.resolve())
                if rp not in seen:
                    seen.add(rp)
                    found.append({"name": d.name, "path": rp})
    return found


def _has_nvidia() -> bool:
    return shutil.which("nvidia-smi") is not None


class LightX2VEngine(VideoEngine):
    """Optional NVIDIA CUDA video adapter for ``ModelTC/LightX2V`` (Apache-2.0)."""

    name = "lightx2v"
    label = "LightX2V (NVIDIA RTX · optionnel)"

    def detect(self) -> EngineStatus:
        sys_name = platform.system()
        if sys_name == "Darwin":
            return EngineStatus(
                name=self.name, label=self.label, status="incompatible",
                installed=False, running=False, models=[],
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en="Optional NVIDIA CUDA backend (Option 1B). Use FastMetal or stable-diffusion.cpp on macOS.",
                detail_fr="Backend NVIDIA CUDA optionnel (Option 1B). Sur macOS, utilisez FastMetal ou stable-diffusion.cpp.",
            )
        nvidia = _has_nvidia()
        py = find_lightx2v_python() if nvidia else None
        models = find_local_models()
        if nvidia and py and models:
            return EngineStatus(
                name=self.name, label=self.label, status="installed_untested",
                installed=True, running=False, models=[m["name"] for m in models],
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en=f"LightX2V detected on NVIDIA ({len(models)} Wan model(s)); not yet verified in CI.",
                detail_fr=f"LightX2V détecté sur NVIDIA ({len(models)} modèle(s) Wan) ; non encore vérifié sur ce GPU.",
            )
        if not nvidia:
            return EngineStatus(
                name=self.name, label=self.label, status="incompatible",
                installed=False, running=False, models=[m["name"] for m in models],
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en="Requires an NVIDIA CUDA GPU (optional Option 1B backend).",
                detail_fr="Nécessite un GPU NVIDIA CUDA (backend optionnel Option 1B).",
            )
        return EngineStatus(
            name=self.name, label=self.label, status="not_installed",
            installed=False, running=False, models=[m["name"] for m in models],
            license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
            detail_en="Optional NVIDIA CUDA accelerator not installed (never installed automatically).",
            detail_fr="Accélérateur NVIDIA CUDA optionnel non installé (jamais installé automatiquement).",
        )

    def capabilities(self) -> dict:
        return {
            "text_to_video": True,
            "image_to_video": True,
            "start_end_frames": False,
            "negative_prompt": True,
            "quantization": ["fp8", "int8", "nvfp4"],
            "extend": False,
            "audio": False,
            "lip_sync": False,
            "max_seconds": 10,
            "batch": True,
            "pause": False,
            "optional": True,
            "option_phase": "1B",
        }

    def build_command(
        self,
        request: GenerationRequest,
        *,
        python_exe: str | Path,
        model_path: str | Path,
        config_json: str | Path,
        repo: str | Path | None = None,
    ) -> list[str]:
        is_i2v = bool(request.start_image and request.start_image.strip())
        opts = dict(request.engine_options or {})
        model_cls = str(opts.get("model_cls") or "wan2.2")
        task = "i2v" if is_i2v else "t2v"
        entry = [str(python_exe), str(Path(repo) / "lightx2v" / "infer.py")] if repo else [str(python_exe), "-m", "lightx2v.infer"]
        cmd = entry + [
            "--model_cls", model_cls,
            "--task", task,
            "--model_path", str(model_path),
            "--config_json", str(config_json),
            "--prompt", request.prompt or "cinematic scene",
            "--save_result_path", str(request.output),
        ]
        if is_i2v:
            cmd += ["--image_path", str(request.start_image.strip())]
        neg = str(opts.get("negative_prompt") or "").strip()
        if neg:
            cmd += ["--negative_prompt", neg]
        if request.seed:
            cmd += ["--seed", str(int(request.seed))]
        return cmd

    def generate(self, request: GenerationRequest, *, timeout: float = 3600.0) -> GenerationResult:
        py = find_lightx2v_python()
        models = find_local_models()
        if not py or not models or not _has_nvidia():
            return GenerationResult(
                ok=False, engine=self.name,
                message_fr="LightX2V (optionnel NVIDIA) n'est pas installé ou aucun modèle Wan 2.2 local n'est présent.",
                message_en="Optional NVIDIA backend LightX2V is not installed or no local Wan 2.2 checkpoint was found.",
            )
        opts = dict(request.engine_options or {})
        chosen = models[0]
        out_path = Path(request.output or (Path.cwd() / f"lightx2v-{uuid.uuid4().hex[:8]}.mp4"))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        request.output = str(out_path)
        cfg_data = {
            "infer_steps": int(opts.get("steps") or 4),
            "target_video_length": max(5, int(round(request.seconds * (request.fps or 24)))),
            "target_height": int(request.height or 480),
            "target_width": int(request.width or 832),
            "fps": int(request.fps or 24),
            "cpu_offload": bool(opts.get("offload_to_cpu", True)),
            "quant_scheme": str(opts.get("quantization") or "fp8"),
        }
        fd, cfg_path = tempfile.mkstemp(prefix="vyrola-lx2v-", suffix=".json")
        os.close(fd)
        Path(cfg_path).write_text(json.dumps(cfg_data), encoding="utf-8")
        cmd = self.build_command(request, python_exe=py, model_path=chosen["path"],
                                 config_json=cfg_path, repo=find_lightx2v_repo())
        job_id = f"lx2v-{uuid.uuid4().hex[:8]}"
        t0 = time.monotonic()
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, start_new_session=(os.name != "nt"))
            with _LOCK:
                _JOBS[job_id] = {"proc": proc, "state": "running"}
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.stop(job_id)
            return GenerationResult(ok=False, engine=self.name, job_id=job_id,
                                    message_fr=f"LightX2V a dépassé le délai de {timeout:.0f} s.",
                                    message_en=f"LightX2V timed out after {timeout:.0f}s.")
        finally:
            Path(cfg_path).unlink(missing_ok=True)
        elapsed = round(time.monotonic() - t0, 3)
        if proc.returncode != 0 or not out_path.is_file() or out_path.stat().st_size == 0:
            err = (stderr or stdout or f"exit {proc.returncode}").strip()[-500:]
            return GenerationResult(ok=False, engine=self.name, job_id=job_id,
                                    message_fr=f"Échec LightX2V : {err}",
                                    message_en=f"LightX2V failed: {err}")
        return GenerationResult(
            ok=True, engine=self.name, job_id=job_id, outputs=[str(out_path)],
            motion_kind="ai", seconds=request.seconds,
            resolution=f"{cfg_data['target_width']}x{cfg_data['target_height']}",
            measured={"wall_clock_seconds": elapsed, "model_key": chosen["name"],
                      "is_true_i2v": bool(request.start_image), "execution_mode": "lightx2v"},
            message_fr=f"Généré via LightX2V ({chosen['name']}) en {elapsed:.1f} s.",
            message_en=f"Generated via LightX2V ({chosen['name']}) in {elapsed:.1f}s.",
        )

    def stop(self, job_id: str) -> bool:
        with _LOCK:
            entry = _JOBS.get(job_id)
            proc = entry.get("proc") if entry else None
        if proc and proc.poll() is None:
            try:
                if os.name != "nt":
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                else:
                    proc.terminate()
                return True
            except OSError:
                return False
        return False

    def install_instructions(self) -> dict:
        return {
            "engine": self.name,
            "automatic": False,
            "optional": True,
            "license": LICENSE_FR,
            "commands": [
                "# Option 1B — uniquement pour Windows/Linux avec GPU NVIDIA CUDA (12 Go+ VRAM recommandé)",
                "git clone https://github.com/ModelTC/LightX2V ~/AI-ENGINES/lightx2v",
                "cd ~/AI-ENGINES/lightx2v && python -m venv .venv && .venv/bin/pip install -e .",
                "# Réutilise vos checkpoints Wan 2.2 (Apache-2.0) dans ~/AI-ENGINES/models/wan/",
            ],
            "note_fr": "Backend NVIDIA optionnel (Apache-2.0). Jamais installé ni téléchargé sans votre accord explicite.",
            "note_en": "Optional NVIDIA backend (Apache-2.0). Never installed or downloaded without explicit user approval.",
        }
