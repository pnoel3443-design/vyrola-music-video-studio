"""Magic Hardware Detection & dependency diagnostics for VYROLA Studio.

Real detection only: OS, WSL2, CPU model & cores, total & free RAM, total & free
disk, GPU (NVIDIA + VRAM, AMD, Intel, Apple Silicon), accelerations (CUDA, ROCm,
MPS, MLX, Metal, DirectML), FFmpeg (system & imageio-ffmpeg fallback), Ollama,
ComfyUI, and Magic Smart RAM recommendations.

Run from the command line:

    python -m mmv.vyrola.diagnostics --json
"""
from __future__ import annotations

import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path


def _http_ok(url: str, timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return 200 <= response.status < 500
    except Exception:
        return False


def _ram_gb() -> float | None:
    from mmv.nexora.resources import total_ram_gb
    val = total_ram_gb()
    return val if val > 0 else None


def _free_ram_gb() -> float | None:
    from mmv.nexora.resources import free_ram_gb
    val = free_ram_gb()
    return val if val > 0 else None


def _disk_free_gb(path: str | Path) -> float | None:
    from mmv.nexora.resources import free_disk_gb
    val = free_disk_gb(path)
    return val if val > 0 else None


def _is_wsl() -> bool:
    if not sys.platform.startswith("linux"):
        return False
    try:
        ver = Path("/proc/version").read_text(encoding="utf-8", errors="ignore").lower()
        return "microsoft" in ver or "wsl" in ver
    except OSError:
        return False


def _cpu_report() -> dict:
    model = platform.processor() or ""
    if sys.platform == "darwin":
        try:
            model = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"],
                                            text=True, timeout=5).strip() or model
        except (OSError, subprocess.SubprocessError):
            pass
    elif sys.platform.startswith("linux") and not model:
        try:
            text = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"model name\s*:\s*(.+)", text)
            if m:
                model = m.group(1).strip()
        except OSError:
            pass
    return {
        "model": model or platform.machine(),
        "logical_cores": os.cpu_count() or 1,
        "architecture": platform.machine(),
    }


def _gpu_report() -> dict:
    """NVIDIA / AMD / Intel / Apple Silicon detection — measured only."""
    nvidia_smi = shutil.which("nvidia-smi")
    rocm_smi = shutil.which("rocm-smi")
    apple_silicon = bool(sys.platform == "darwin" and platform.machine() == "arm64")
    nvidia_gpus: list[str] = []
    nvidia_vram_gb = 0.0
    nvidia_free_vram_gb = 0.0
    amd_gpus: list[str] = []
    intel_gpus: list[str] = []

    if nvidia_smi:
        try:
            res = subprocess.run(
                [nvidia_smi, "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=8,
            )
            if res.returncode == 0:
                for line in res.stdout.strip().splitlines():
                    parts = [p.strip() for p in line.split(",")]
                    if len(parts) >= 3:
                        try:
                            tot_gb = round(float(parts[1]) / 1024, 1)
                            free_gb = round(float(parts[2]) / 1024, 1)
                            nvidia_vram_gb = max(nvidia_vram_gb, tot_gb)
                            nvidia_free_vram_gb = max(nvidia_free_vram_gb, free_gb)
                            nvidia_gpus.append(f"{parts[0]} ({tot_gb} GB VRAM)")
                        except ValueError:
                            nvidia_gpus.append(line.strip())
        except (OSError, subprocess.TimeoutExpired):
            pass

    if rocm_smi:
        try:
            res = subprocess.run([rocm_smi, "--showproductname"], capture_output=True, text=True, timeout=8)
            if res.returncode == 0:
                for line in res.stdout.splitlines():
                    if "card series" in line.lower() or "card model" in line.lower():
                        amd_gpus.append(line.split(":", 1)[-1].strip())
        except (OSError, subprocess.TimeoutExpired):
            pass

    if os.name == "nt":
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name"],
                capture_output=True, text=True, timeout=8,
            )
            if res.returncode == 0:
                for name in (ln.strip() for ln in res.stdout.splitlines() if ln.strip()):
                    low = name.lower()
                    if "amd" in low or "radeon" in low:
                        if name not in amd_gpus:
                            amd_gpus.append(name)
                    elif "intel" in low:
                        if name not in intel_gpus:
                            intel_gpus.append(name)
        except (OSError, subprocess.TimeoutExpired):
            pass

    if sys.platform.startswith("linux") and not amd_gpus and not intel_gpus:
        lspci = shutil.which("lspci")
        if lspci:
            try:
                out = subprocess.check_output([lspci], text=True, timeout=5)
                for line in out.splitlines():
                    low = line.lower()
                    if "vga" in low or "3d controller" in low or "display controller" in low:
                        desc = line.split(":", 2)[-1].strip()
                        if ("amd" in low or "radeon" in low) and desc not in amd_gpus:
                            amd_gpus.append(desc)
                        elif "intel" in low and desc not in intel_gpus:
                            intel_gpus.append(desc)
            except (OSError, subprocess.SubprocessError):
                pass

    mps_available: bool | None = None
    cuda_available: bool | None = None
    if importlib.util.find_spec("torch"):
        try:
            import torch
            mps_available = bool(getattr(torch.backends, "mps", None) and torch.backends.mps.is_available())
            cuda_available = bool(torch.cuda.is_available())
        except Exception:
            pass
    mlx_installed = bool(importlib.util.find_spec("mlx"))

    accelerations: list[str] = []
    if apple_silicon:
        accelerations.append("metal")
        if mps_available:
            accelerations.append("mps")
        if mlx_installed:
            accelerations.append("mlx")
    if nvidia_gpus or cuda_available:
        accelerations.append("cuda")
    if amd_gpus and rocm_smi:
        accelerations.append("rocm")
    if os.name == "nt" and (amd_gpus or intel_gpus or nvidia_gpus):
        accelerations.append("directml")
    if not accelerations:
        accelerations.append("cpu_only")

    try:
        from .video_engines.fastwan import inspect_nvidia_gpu
        nv_detail = inspect_nvidia_gpu()
    except Exception:
        nv_detail = {}

    return {
        "nvidia_smi": nvidia_smi,
        "nvidia_gpus": nvidia_gpus,
        "nvidia_vram_gb": nvidia_vram_gb,
        "nvidia_free_vram_gb": nvidia_free_vram_gb,
        "nvidia_driver_version": nv_detail.get("driver_version", ""),
        "nvidia_cuda_version": nv_detail.get("cuda_version", ""),
        "nvidia_compute_sm": nv_detail.get("compute_sm", 0),
        "nvidia_supports_fp8": bool(nv_detail.get("supports_fp8", False)),
        "nvidia_supports_bf16": bool(nv_detail.get("supports_bf16", False)),
        "rocm_smi": rocm_smi,
        "amd_gpus": amd_gpus,
        "amd_vram_gb": 0.0,
        "intel_gpus": intel_gpus,
        "apple_silicon": apple_silicon,
        "unified_memory": apple_silicon,
        "memory_architecture": "unified" if apple_silicon else ("discrete" if nvidia_vram_gb > 0 else "shared_cpu"),
        "mps_available": mps_available,
        "cuda_available": cuda_available,
        "mlx_installed": mlx_installed,
        "accelerations": accelerations,
    }


def _ffmpeg_info() -> tuple[str | None, str, str]:
    sys_ff = shutil.which("ffmpeg")
    exe = sys_ff
    source = "system"
    if not exe:
        try:
            import imageio_ffmpeg
            exe = imageio_ffmpeg.get_ffmpeg_exe()
            source = "imageio_ffmpeg"
        except Exception:
            return None, "", "missing"
    try:
        result = subprocess.run([exe, "-version"], capture_output=True, text=True, timeout=10)
        ver = result.stdout.splitlines()[0] if result.returncode == 0 else ""
        return exe, ver, source
    except (OSError, subprocess.TimeoutExpired):
        return exe, "", source


def _default_home() -> Path:
    try:
        from mmv.storage import default_home
        return Path(default_home())
    except Exception:
        return Path.home() / ".mondo-music-video"


def run_diagnostics(home: str | Path | None = None, *, settings: dict | None = None) -> dict:
    from .ollama import detect as detect_ollama
    from mmv.nexora.resources import memory_pressure, smart_ram_recommendation, total_disk_gb

    settings = settings or {}
    home_path = Path(home).expanduser() if home else _default_home()
    ollama = detect_ollama()
    comfy_url = settings.get("comfy_url", "http://127.0.0.1:8188")
    gpu = _gpu_report()
    ram = _ram_gb()
    free_ram = _free_ram_gb()
    mp = memory_pressure()
    if gpu.get("apple_silicon"):
        gpu["unified_memory_gb"] = ram or 0.0
    ff_exe, ff_ver, ff_source = _ffmpeg_info()
    disk_root = home_path if home_path.exists() else Path.home()
    smart_ram = smart_ram_recommendation(
        ram_gb=ram or 0.0,
        vram_gb=gpu.get("nvidia_vram_gb", 0.0),
        is_apple_silicon=bool(gpu.get("apple_silicon")),
        free_ram_pct=mp.get("free_ram_pct"),
        swap_used_mb=mp.get("swap_used_mb"),
    )
    from .platform_compat import check_path_safety, evaluate_nvidia_readiness
    nv_ready = evaluate_nvidia_readiness({
        "has_nvidia": bool(gpu.get("nvidia_gpus")),
        "vram_gb": gpu.get("nvidia_vram_gb", 0.0),
        "compute_sm": gpu.get("nvidia_compute_sm", 0),
        "driver_version": gpu.get("nvidia_driver_version", ""),
        "cuda_version": gpu.get("nvidia_cuda_version", ""),
        "is_wsl": _is_wsl(),
    })
    report = {
        "app": "Vyrola Music Video Studio",
        "platform": platform.system(),
        "platform_release": platform.release(),
        "architecture": platform.machine(),
        "is_wsl": _is_wsl(),
        "nvidia_readiness": nv_ready,
        "path_safety": check_path_safety(disk_root),
        "cpu": _cpu_report(),
        "python": platform.python_version(),
        "python_executable": sys.executable,
        "ram_gb": ram,
        "free_ram_gb": free_ram,
        "memory_architecture": gpu.get("memory_architecture", "shared_cpu"),
        "unified_memory_gb": ram if gpu.get("apple_silicon") else None,
        "memory_pressure": mp,
        "disk_free_gb": _disk_free_gb(disk_root),
        "disk_total_gb": total_disk_gb(disk_root),
        "ffmpeg": ff_exe,
        "ffmpeg_source": ff_source,
        "ffprobe": shutil.which("ffprobe"),
        "ffmpeg_version": ff_ver,
        "gpu": gpu,
        "smart_ram": smart_ram,
        "ollama": ollama,
        "comfyui": {"url": comfy_url, "reachable": _http_ok(comfy_url + "/system_stats", timeout=0.6)},
        "packages": {
            name: bool(importlib.util.find_spec(name))
            for name in ("fastapi", "uvicorn", "librosa", "numpy", "PIL", "torch", "transformers", "mlx", "oap")
        },
        "data_directory": str(home_path),
    }

    checks = [
        ("ffmpeg", bool(ff_exe),
         f"FFmpeg detected ({ff_source}) — waveform, assembly and exports available." if ff_exe
         else "FFmpeg missing: install it (macOS: brew install ffmpeg / Windows: winget install ffmpeg)."),
        ("ollama", ollama["available"],
         f"Ollama connected at {ollama['url']} — free local writing available." if ollama["available"]
         else "Ollama not detected — deterministic scenario mode active (no cost)."),
        ("comfyui", report["comfyui"]["reachable"],
         "ComfyUI reachable — optional local workflows available." if report["comfyui"]["reachable"]
         else "ComfyUI not reachable — optional external install."),
        ("memory", ram is not None and ram >= 8,
         f"{ram:.1f} GB RAM ({free_ram or '?'} GB free) — {smart_ram['note_en']}" if ram
         else "RAM size could not be detected."),
    ]
    # FastVideo / FastMetal isolated repo & checkpoint discovery (including ~/AI-ENGINES)
    fm_info: dict = {"repo": None, "venv_python": None, "models": [], "av_conflict": None}
    try:
        from .video_engines import fastmetal as _fm
        repo = _fm.find_repo()
        py = _fm.find_venv_python(repo)
        fm_info = {
            "repo": str(repo) if repo else None,
            "venv_python": str(py) if py else None,
            "models": _fm.scan_local_models(),
            "av_conflict": _fm.inspect_venv_av_conflict(py) if py else None,
        }
    except Exception:                                         # noqa: BLE001
        pass
    report["fastmetal"] = fm_info

    # Optional local image CLI (mflux), mlx_video & CLI helpers
    report["local_tools"] = {
        "mflux": bool(shutil.which("mflux-generate-flux2") or shutil.which("mflux-generate-z-image-turbo") or shutil.which("mflux-generate")),
        "mlx_video": bool(shutil.which("mlx_video") or shutil.which("mlx-video")),
        "hf_cli": bool(shutil.which("hf") or shutil.which("huggingface-cli")),
        "uv": bool(shutil.which("uv")),
        "ollama_cli": bool(shutil.which("ollama")),
    }

    report["checks"] = [{"id": cid, "ok": ok, "message_en": msg} for cid, ok, msg in checks]
    if fm_info.get("av_conflict") and fm_info["av_conflict"].get("both_installed"):
        report["checks"].append({
            "id": "fastvideo_av_duplicate",
            "ok": True,
            "warning": True,
            "message_en": fm_info["av_conflict"]["note_en"],
        })
    report["suggested_actions"] = [
        {"en": smart_ram["note_en"], "fr": smart_ram["note_fr"]},
        {"en": "Run the studio doctor before a first render: python -m mmv.vyrola.diagnostics",
         "fr": "Lancez le diagnostic avant un premier rendu : python -m mmv.vyrola.diagnostics"},
        {"en": "Nothing in the studio spends money by itself: external engines run only with your own keys and explicit approval.",
         "fr": "Rien dans le studio ne dépense d'argent automatiquement : les moteurs externes ne tournent qu'avec vos propres clés et votre approbation explicite."},
    ]
    return report


def format_report(report: dict) -> str:
    lines = ["VYROLA MUSIC VIDEO STUDIO — DIAGNOSTIC", "=" * 48]
    cpu = report.get("cpu") or {}
    lines.append(f"{'cpu':20}: {cpu.get('model')} ({cpu.get('logical_cores')} threads)")
    for key in ("platform", "platform_release", "architecture", "is_wsl", "python",
                "ram_gb", "free_ram_gb", "disk_free_gb", "disk_total_gb",
                "ffmpeg", "ffmpeg_source", "data_directory"):
        lines.append(f"{key:20}: {report.get(key)}")
    gpu = report.get("gpu", {})
    lines.append(f"{'gpu':20}: apple={gpu.get('apple_silicon')} nvidia={gpu.get('nvidia_gpus', [])} "
                 f"amd={gpu.get('amd_gpus', [])} intel={gpu.get('intel_gpus', [])} "
                 f"accel={gpu.get('accelerations', [])}")
    sr = report.get("smart_ram", {})
    lines.append(f"{'smart_ram':20}: tier={sr.get('tier')} max_res={sr.get('recommended_resolution')} "
                 f"auto_unload={sr.get('auto_unload')}")
    ollama = report.get("ollama", {})
    lines.append(f"{'ollama':20}: available={ollama.get('available')} url={ollama.get('url')} models={ollama.get('models')}")
    lines.append(f"{'comfyui':20}: {report.get('comfyui')}")
    lines.append("-" * 48)
    for check in report.get("checks", []):
        lines.append(f"[{'OK ' if check['ok'] else '---'}] {check['id']}: {check['message_en']}")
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
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(report, indent=2) if path.suffix.lower() == ".json" else format_report(report)
        path.write_text(text, encoding="utf-8")
    print(json.dumps(report, indent=2) if args.json else format_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
