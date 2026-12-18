"""mlx-video (Apple Silicon MLX I2V/T2V) optional adapter — detection-only by default.

Supports optional external ``mlx-video`` (e.g. ``Wan2.2-TI2V-5B`` Apache-2.0
weights quantized for MLX) as a true Apple Silicon image-to-video (I2V) engine,
complementing FastMetal MLX (which is T2V-only).

**Honest status:** This repository does NOT bundle ``mlx-video`` and it has NOT
been executed in this Linux sandbox. Until a user installs it externally and
runs a real generation on Apple Silicon, it reports ``not_installed`` (or
``installed_untested`` when found locally) and never claims verified speed.
"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
from pathlib import Path

from .base import EngineStatus, GenerationRequest, GenerationResult, VideoEngine


def _find_mlx_video_cli() -> str:
    found = shutil.which("mlx-video") or shutil.which("mlx_video")
    if found:
        return found
    for base in (
        Path.home() / "AI-ENGINES" / "mlx-video" / ".venv" / "bin",
        Path.home() / "AI-ENGINES" / "mlx-video" / "venv" / "bin",
        Path.home() / "vyrola-engines" / "mlx-video" / ".venv" / "bin",
        Path.home() / ".local" / "bin",
    ):
        for name in ("mlx-video", "mlx_video"):
            cand = base / name
            if cand.is_file() and os.access(cand, os.X_OK):
                return str(cand)
    return ""


def _find_local_models() -> list[str]:
    models: list[str] = []
    roots = [
        Path.home() / "AI-ENGINES" / "models" / "mlx-video",
        Path.home() / "vyrola-engines" / "models" / "mlx-video",
        Path.home() / ".cache" / "huggingface" / "hub",
    ]
    for root in roots:
        if not root.is_dir():
            continue
        try:
            for item in root.iterdir():
                low = item.name.lower()
                if any(tok in low for tok in ("wan2.2-ti2v", "wan22-ti2v", "wan-2.2-ti2v", "ltx-2")):
                    if "mlx" in low or root.name == "mlx-video":
                        models.append(item.name)
        except OSError:
            continue
    return sorted(set(models))


class MlxVideoEngine(VideoEngine):
    name = "mlx_video"
    label = "mlx-video (Apple Silicon MLX I2V — Wan 2.2 TI2V-5B)"
    supports_t2v = True
    supports_i2v = True

    def detect(self) -> EngineStatus:
        is_mac_arm = platform.system() == "Darwin" and platform.machine().lower() in ("arm64", "aarch64")
        if not is_mac_arm:
            return EngineStatus(
                name=self.name, label=self.label, status="incompatible",
                installed=False, running=False,
                license_note_en="Blaizzy/mlx-video wrapper is MIT (verified); Wan 2.2 weights are Apache-2.0.",
                license_note_fr="Le wrapper Blaizzy/mlx-video est sous licence MIT (vérifiée) ; les poids Wan 2.2 sont en Apache-2.0.",
                detail_en="Requires Apple Silicon macOS (M1/M2/M3/M4/M5).",
                detail_fr="Requiert macOS Apple Silicon (M1/M2/M3/M4/M5).",
            )
        cli = _find_mlx_video_cli()
        models = _find_local_models()
        if not cli:
            return EngineStatus(
                name=self.name, label=self.label, status="not_installed",
                installed=False, running=False, models=models,
                detail_en="External CLI 'mlx-video' not found. Optional install for true Apple Silicon MLX I2V (Wan2.2-TI2V-5B).",
                detail_fr="CLI externe 'mlx-video' introuvable. Installation optionnelle pour vraie I2V MLX sur Apple Silicon (Wan2.2-TI2V-5B).",
            )
        return EngineStatus(
            name=self.name, label=self.label, status="installed_untested",
            installed=True, running=False, models=models,
            detail_en=f"Detected CLI at {cli}. Local models: {len(models)}. Untested in VYROLA automated suite — verify on real clip.",
            detail_fr=f"CLI détectée : {cli}. Modèles locaux : {len(models)}. Non testé dans la suite VYROLA — à vérifier sur un vrai clip.",
        )

    def generate(self, request: GenerationRequest, *, timeout: float = 3600.0) -> GenerationResult:
        st = self.detect()
        if not st.installed:
            return GenerationResult(ok=False, engine=self.name, message_en=st.detail_en, message_fr=st.detail_fr)
        opts = dict(getattr(request, "engine_options", None) or {})
        if not opts.get("allow_experimental"):
            return GenerationResult(
                ok=False, engine=self.name,
                message_en="mlx-video adapter is currently experimental (not yet benchmarked on real Apple Silicon). Pass allow_experimental=True to invoke.",
                message_fr="L'adaptateur mlx-video est expérimental (non encore benchmarké sur Apple Silicon). Activez allow_experimental=True pour lancer.",
            )
        cli = _find_mlx_video_cli()
        try:
            help_out = subprocess.run([cli, "--help"], capture_output=True, text=True, timeout=15).stdout or ""
        except (OSError, subprocess.SubprocessError) as exc:
            return GenerationResult(ok=False, engine=self.name, message_en=str(exc), message_fr=str(exc))
        if "--prompt" not in help_out:
            return GenerationResult(
                ok=False, engine=self.name,
                message_en="Installed mlx-video CLI flags could not be verified via --help.",
                message_fr="Les options de la CLI mlx-video installée n'ont pas pu être vérifiées via --help.",
            )
        out = Path(request.output) if request.output else Path.cwd() / "mlx-video-out.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        model = str(opts.get("model") or (st.models[0] if st.models else "Wan-AI/Wan2.2-TI2V-5B"))
        cmd = [cli, "--prompt", request.prompt, "--output", str(out)]
        if "--model" in help_out:
            cmd += ["--model", model]
        if request.start_image and "--image" in help_out:
            cmd += ["--image", request.start_image]
        if "--width" in help_out and request.width:
            cmd += ["--width", str(request.width)]
        if "--height" in help_out and request.height:
            cmd += ["--height", str(request.height)]
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                              env={**os.environ, "HF_HUB_OFFLINE": "1"})
        if done.returncode != 0 or not out.is_file():
            msg = (done.stderr or done.stdout or "mlx-video failed").strip()[:400]
            return GenerationResult(ok=False, engine=self.name, message_en=msg, message_fr=msg)
        return GenerationResult(ok=True, engine=self.name, outputs=[str(out)],
                                motion_kind="ai", seconds=request.seconds,
                                message_en="Generated via mlx-video (experimental).",
                                message_fr="Généré via mlx-video (expérimental).")
