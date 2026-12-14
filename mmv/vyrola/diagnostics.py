"""Hardware and dependency diagnostics for Vyrola Studio.

Real detection only: every field is measured on the running machine (Python,
ffmpeg, Ollama, ComfyUI, RAM, disk, GPU tooling). Reports are bilingual and end
with concrete suggested actions. Run from the command line:

    python -m mmv.vyrola.diagnostics --json
"""
from __future__ import annotations

import importlib.util
import json
import os
import platform
import shutil
import socket
import sys
import urllib.request
from pathlib import Path


def _http_ok(url: str, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return 200 <= response.status < 500
    except Exception:
        return False


def _ram_gb() -> float | None:
    from .estimates import total_ram_gb
    return total_ram_gb()


def _disk_free_gb(path: str | Path) -> float | None:
    try:
        return round(shutil.disk_usage(Path(path).expanduser()).free / 1024 ** 3, 1)
    except OSError:
        return None


def _gpu_report() -> dict:
    """NVIDIA / Apple Silicon detection — reported only when actually detected."""
    report = {"nvidia_smi": shutil.which("nvidia-smi"), "apple_silicon": False, "mps_available": None}
    if sys.platform == "darwin" and platform.machine() == "arm64":
        report["apple_silicon"] = True
    if report["nvidia_smi"]:
        import subprocess
        try:
            result = subprocess.run([report["nvidia_smi"], "--query-gpu=name,memory.total", "--format=csv,noheader"],
                                    capture_output=True, text=True, timeout=10)
            report["nvidia_gpus"] = result.stdout.strip().splitlines() if result.returncode == 0 else []
        except (OSError, subprocess.TimeoutExpired):
            report["nvidia_gpus"] = []
    if importlib.util.find_spec("torch"):
        try:
            import torch
            report["mps_available"] = bool(getattr(torch.backends, "mps", None) and torch.backends.mps.is_available())
        except Exception:
            report["mps_available"] = None
    return report


def _ffmpeg_version() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return ""
    import subprocess
    try:
        result = subprocess.run([ffmpeg, "-version"], capture_output=True, text=True, timeout=10)
        return result.stdout.splitlines()[0] if result.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def run_diagnostics(home: str | Path | None = None, *, settings: dict | None = None) -> dict:
    from .ollama import detect as detect_ollama

    settings = settings or {}
    home = Path(home).expanduser() if home else Path.home() / ".mondo-music-video"
    ollama = detect_ollama()
    comfy_url = settings.get("comfy_url", "http://127.0.0.1:8188")
    report = {
        "app": "Vyrola Music Video Studio",
        "platform": platform.system(),
        "platform_release": platform.release(),
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "python_executable": sys.executable,
        "ram_gb": _ram_gb(),
        "disk_free_gb": _disk_free_gb(home if home.exists() else Path.home()),
        "ffmpeg": shutil.which("ffmpeg"),
        "ffprobe": shutil.which("ffprobe"),
        "ffmpeg_version": _ffmpeg_version(),
        "gpu": _gpu_report(),
        "ollama": ollama,
        "comfyui": {"url": comfy_url, "reachable": _http_ok(comfy_url + "/system_stats") or _http_ok(comfy_url)},
        "packages": {
            name: bool(importlib.util.find_spec(name))
            for name in ("fastapi", "uvicorn", "librosa", "numpy", "PIL", "torch", "transformers", "oap")
        },
        "data_directory": str(home),
    }

    checks = []
    checks.append(("ffmpeg", bool(report["ffmpeg"]),
                   "FFmpeg detected — waveform, assembly and exports available." if report["ffmpeg"]
                   else "FFmpeg missing: install it (macOS: brew install ffmpeg / Windows: winget install ffmpeg) or add static-ffmpeg via pip."))
    checks.append(("ollama", ollama["available"],
                   f"Ollama connected at {ollama['url']} — free local writing available."
                   if ollama["available"] else
                   "Ollama not detected — scenario generation runs its built-in deterministic mode (no cost). Install from ollama.com to enable local LLM writing."))
    checks.append(("comfyui", report["comfyui"]["reachable"],
                   "ComfyUI reachable — local video rendering possible." if report["comfyui"]["reachable"]
                   else "ComfyUI not reachable — start it for local rendering, or use a cloud backend with your own API key."))
    ram = report["ram_gb"]
    checks.append(("memory", ram is not None and ram >= 8,
                   f"{ram:.0f} GB RAM detected." if ram else "RAM size could not be detected."))
    report["checks"] = [{"id": cid, "ok": ok, "message_en": msg} for cid, ok, msg in checks]
    report["suggested_actions"] = [
        {"en": "Run the studio doctor before a first render: python -m mmv.vyrola.diagnostics",
         "fr": "Lancez le diagnostic avant un premier rendu : python -m mmv.vyrola.diagnostics"},
        {"en": "Mac M2 16 GB: prefer the small local Ollama models and see docs/VYROLA_ENGINES.md for verified engine limits.",
         "fr": "Mac M2 16 Go : privilégiez les petits modèles Ollama locaux et consultez docs/VYROLA_ENGINES.md pour les limites vérifiées des moteurs."},
        {"en": "Nothing in the studio spends money by itself: external engines run only with your own keys and explicit approval.",
         "fr": "Rien dans le studio ne dépense d'argent automatiquement : les moteurs externes ne tournent qu'avec vos propres clés et votre approbation explicite."},
    ]
    return report


def format_report(report: dict) -> str:
    lines = ["VYROLA MUSIC VIDEO STUDIO — DIAGNOSTIC", "=" * 44]
    for key in ("platform", "platform_release", "architecture", "python", "ram_gb", "disk_free_gb",
                "ffmpeg", "ffprobe", "data_directory"):
        lines.append(f"{key:20}: {report.get(key)}")
    gpu = report.get("gpu", {})
    lines.append(f"{'gpu':20}: apple_silicon={gpu.get('apple_silicon')} mps={gpu.get('mps_available')} nvidia={gpu.get('nvidia_gpus', [])}")
    ollama = report.get("ollama", {})
    lines.append(f"{'ollama':20}: available={ollama.get('available')} url={ollama.get('url')} models={ollama.get('models')}")
    lines.append(f"{'comfyui':20}: {report.get('comfyui')}")
    lines.append("-" * 44)
    for check in report.get("checks", []):
        lines.append(f"[{'OK ' if check['ok'] else '---'}] {check['id']}: {check['message_en']}")
    lines.append("-" * 44)
    for action in report.get("suggested_actions", []):
        lines.append("* " + action["en"])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Vyrola Studio hardware and dependency diagnostics")
    parser.add_argument("--json", action="store_true", help="print the raw JSON report")
    parser.add_argument("--report", metavar="PATH", help="also write the report to PATH (.json or .txt)")
    args = parser.parse_args(argv)

    report = run_diagnostics()
    if args.report:
        path = Path(args.report)
        if path.suffix.lower() == ".json":
            path.write_text(json.dumps(report, indent=2))
        else:
            path.write_text(format_report(report))
        print(f"Report written to {path}")
    print(json.dumps(report, indent=2) if args.json else format_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
