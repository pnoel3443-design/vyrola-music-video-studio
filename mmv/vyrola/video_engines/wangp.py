"""WanGP adapter — Windows / NVIDIA / AMD local AI video (bridge process).

Contract (WanGP docs/API.md, Dec 2026): ``shared/api.py`` gives an in-process
``init(root=...) -> session`` with ``submit_task(settings)`` and structured
job events; jobs can also run through the WanGP web queue. VYROLA never
imports WanGP code in its own process: it runs a tiny JSON bridge inside the
WanGP Python environment (``mmv/vyrola/video_engines/wangp_bridge.py``).

Licence: **WanGP Community License 2.0** — free local use (home/work),
outputs can be sold (credit WanGP when you directly sell an output); no
selling/white-labeling/embedding WanGP in a paid product. Integration
disclosure required (honoured in the UI and this documentation).
Model weights keep their own licences.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .base import EngineStatus, GenerationRequest, GenerationResult, VideoEngine

DISCLOSURE_EN = "Video rendering provided by WanGP (DeepBeepMeep) when installed."
DISCLOSURE_FR = "Le rendu vidéo est fourni par WanGP (DeepBeepMeep) lorsqu'il est installé."
LICENSE_EN = ("WanGP Community License 2.0: free local use, outputs sellable with credit; "
              "no white-labeling or paid embedding. Model weights keep their own licences.")
LICENSE_FR = ("WanGP Community License 2.0 : usage local gratuit, sorties vendables avec crédit ; "
              "pas de rebranding ni d'intégration payante. Les poids des modèles gardent leurs licences.")

BRIDGE = Path(__file__).parent / "wangp_bridge.py"

COMMON_ROOTS = (
    r"C:\WanGP", r"C:\Wan2GP", r"D:\WanGP",
    "~/WanGP", "~/Wan2GP",
)


def _candidate_roots() -> list[Path]:
    roots: list[Path] = []
    explicit = os.environ.get("MMV_WANGP_ROOT", "").strip()
    if explicit:
        roots.append(Path(explicit).expanduser())
    for candidate in COMMON_ROOTS:
        roots.append(Path(candidate).expanduser())
    return [root for root in roots if root.is_dir()]


def _has_api(root: Path) -> bool:
    return (root / "shared" / "api.py").is_file()


class WanGPEngine(VideoEngine):
    name = "wangp"
    label = "WanGP (Windows / NVIDIA / AMD)"

    def find_root(self) -> Path | None:
        for root in _candidate_roots():
            if _has_api(root):
                return root
        return None

    def detect(self) -> EngineStatus:
        root = self.find_root()
        windows = (os.name == "nt")
        if not root:
            if windows:
                return EngineStatus(name=self.name, label=self.label, status="theoretical",
                                    license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                                    disclosure_en=DISCLOSURE_EN, disclosure_fr=DISCLOSURE_FR,
                                    detail_en=("WanGP is compatible with this Windows machine (NVIDIA GTX 10XX+ "
                                               "or AMD RDNA 2-4) but is not installed. Install it from the official "
                                               "GitHub repository; VYROLA never downloads engines or models itself."),
                                    detail_fr=("WanGP est compatible avec cette machine Windows (NVIDIA GTX 10XX+ "
                                               "ou AMD RDNA 2-4) mais n'est pas installé. Installez-le depuis le "
                                               "dépôt GitHub officiel ; VYROLA ne télécharge jamais les moteurs ni "
                                               "les modèles."))
            return EngineStatus(name=self.name, label=self.label, status="incompatible",
                                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                                detail_en="WanGP targets Windows (NVIDIA / AMD). Use Phosphene on Mac.",
                                detail_fr="WanGP vise Windows (NVIDIA / AMD). Utilisez Phosphene sur Mac.")
        version = ""
        version_file = root / "version.txt"
        if version_file.is_file():
            version = version_file.read_text(encoding="utf-8", errors="ignore").strip()[:40]
        models = []
        checkpoints = root / "models"
        weight_exts = {".safetensors", ".gguf", ".ckpt", ".pt", ".pth", ".bin"}
        if checkpoints.is_dir():
            models = [
                p.name for p in sorted(checkpoints.rglob("*"))
                if p.is_file() and p.suffix.lower() in weight_exts and p.stat().st_size > 0
            ][:30]
        has_weights = bool(models)
        return EngineStatus(name=self.name, label=self.label,
                            status="installed_untested" if has_weights else "not_installed",
                            installed=has_weights, running=False, version=version,
                            url=str(root), models=models,
                            license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                            disclosure_en=DISCLOSURE_EN, disclosure_fr=DISCLOSURE_FR,
                            detail_en=(f"WanGP found at {root} ({len(models)} weight file(s)). "
                                       "External install under WanGP Community License 2.0.") if has_weights else
                                      (f"WanGP found at {root}, but no model checkpoint files were detected in {checkpoints}."),
                            detail_fr=(f"WanGP détecté sur {root} ({len(models)} fichier(s) de poids). "
                                       "Installation externe sous WanGP Community License 2.0.") if has_weights else
                                      (f"WanGP détecté sur {root}, mais aucun fichier de poids n'a été détecté dans {checkpoints}."))

    def capabilities(self) -> dict:
        return {"start_end_frames": True, "extend": True, "audio": True, "lip_sync": False,
                "max_seconds": 60, "batch": True, "pause": False,
                "quantized": ["int8", "fp8", "gguf", "nvfp4", "nunchaku"]}

    def _interpreter(self, root: Path) -> str:
        """Prefer WanGP's own virtualenv/conda interpreter over system Python."""
        explicit = os.environ.get("MMV_WANGP_PYTHON", "").strip()
        if explicit and Path(explicit).is_file():
            return explicit
        candidates = [
            root / "venv" / "Scripts" / "python.exe",
            root / ".venv" / "Scripts" / "python.exe",
            root / "env" / "Scripts" / "python.exe",
            root / "python_embeded" / "python.exe",
            root / "venv" / "bin" / "python",
            root / ".venv" / "bin" / "python",
            root / "env" / "bin" / "python",
        ]
        for cand in candidates:
            if cand.is_file():
                return str(cand)
        return shutil.which("python") or shutil.which("python3") or sys.executable

    def _run_bridge(self, payload: dict, timeout: float) -> dict:
        root = self.find_root()
        if not root:
            raise ValueError("WanGP is not installed")
        interpreter = self._interpreter(root)
        completed = subprocess.run(
            [interpreter, str(BRIDGE), "--root", str(root), "--payload", json.dumps(payload)],
            capture_output=True, text=True, timeout=timeout)
        stdout = completed.stdout or ""
        # Parse the last VYROLA_JSON: sentinel line (WanGP libraries print banners to stdout).
        for line in reversed(stdout.splitlines()):
            line = line.strip()
            if line.startswith("VYROLA_JSON:"):
                try:
                    return json.loads(line[len("VYROLA_JSON:"):])
                except ValueError:
                    break
        try:
            return json.loads(stdout.strip().splitlines()[-1] if stdout.strip() else "{}")
        except ValueError:
            return {"ok": False, "error": (completed.stderr or stdout)[:400]}

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if not self.find_root():
            status = self.detect()
            return GenerationResult(ok=False, engine=self.name,
                                    message_en=status.detail_en, message_fr=status.detail_fr)
        settings = {
            "prompt": request.prompt,
            "duration_seconds": request.seconds,
            "force_fps": request.fps,
            "seed": request.seed or None,
        }
        opts = dict(request.engine_options or {})
        lora_path = str(opts.get("lora_path") or "").strip()
        if lora_path and Path(lora_path).is_file():
            lora_w = max(0.0, min(1.5, float(opts.get("lora_strength", 0.7))))
            if lora_w > 0.0:
                settings["activated_loras"] = [Path(lora_path).name]
                settings["loras_multipliers"] = f"{lora_w:.2f}"
        payload = {
            "action": "generate",
            "settings": settings,
            "start_image": request.start_image,
            "end_image": request.end_image,
            "output": request.output,
            "quality": request.quality,
        }
        try:
            data = self._run_bridge(payload, timeout=max(300.0, request.seconds * 60))
        except (ValueError, subprocess.SubprocessError) as exc:
            return GenerationResult(ok=False, engine=self.name,
                                    message_en=f"WanGP bridge failed: {exc}",
                                    message_fr=f"Échec du bridge WanGP : {exc}")
        if not data.get("ok"):
            return GenerationResult(ok=False, engine=self.name,
                                    message_en=str(data.get("error", "WanGP generation failed")),
                                    message_fr=str(data.get("error", "La génération WanGP a échoué")))
        return GenerationResult(ok=True, engine=self.name,
                                job_id=str(data.get("job_id", "")),
                                outputs=list(data.get("outputs", [])),
                                motion_kind="ai", seconds=request.seconds,
                                resolution=str(data.get("resolution", "")),
                                measured=dict(data.get("measured", {})),
                                message_en="Generated by WanGP.",
                                message_fr="Généré avec WanGP.")

    def stop(self, job_id: str) -> bool:
        try:
            data = self._run_bridge({"action": "stop", "job_id": job_id}, timeout=30.0)
            return bool(data.get("ok"))
        except (ValueError, subprocess.SubprocessError):
            return False
