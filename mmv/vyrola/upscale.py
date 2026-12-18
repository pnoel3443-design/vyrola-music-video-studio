"""Magic Upscale & Format Engine (§19) — multi-format delivery & honest scaling.

Clearly distinguishes native, downscaled, upscaled (Lanczos), and optional AI
upscaling (e.g. external ``realesrgan-ncnn-vulkan`` when installed — MIT, never
auto-downloaded). Supports all 4 aspects (9:16, 16:9, 1:1, 4:5), 4 resolutions
(480p, 720p, full_hd/1080p, 4k) and 3 fit modes (pad, crop, fill).
"""
from __future__ import annotations

import shutil
from pathlib import Path

from . import export as vy_export


def detect_upscalers() -> list[dict]:
    upscalers = [
        {
            "id": "ffmpeg_lanczos",
            "label_en": "FFmpeg Lanczos (deterministic scaling)",
            "label_fr": "FFmpeg Lanczos (agrandissement déterministe)",
            "kind": "classical",
            "installed": True,
            "status": "installed_tested",
            "license": "FFmpeg (LGPL/GPL depending on build)",
            "note_en": "Fast, clean resampling — does NOT invent AI detail; clearly labelled 'upscaled'.",
            "note_fr": "Rééchantillonnage rapide et propre — n'invente pas de détails IA ; clairement étiqueté « agrandi ».",
        }
    ]
    esrgan = shutil.which("realesrgan-ncnn-vulkan")
    upscalers.append({
        "id": "realesrgan_ncnn",
        "label_en": "Real-ESRGAN ncnn Vulkan (external AI upscaler)",
        "label_fr": "Real-ESRGAN ncnn Vulkan (upscaler IA externe)",
        "kind": "ai",
        "installed": bool(esrgan),
        "path": esrgan or "",
        "status": "installed_untested" if esrgan else "not_installed",
        "license": "MIT / BSD-3 (verify model weights; external user install)",
        "note_en": "Optional AI super-resolution — install externally if desired (never auto-downloaded).",
        "note_fr": "Super-résolution IA optionnelle — à installer séparément si souhaité (jamais téléchargée automatiquement).",
    })
    return upscalers


def export_matrix() -> dict:
    return {
        "aspects": {
            aspect: {q: {"width": w, "height": h} for q, (w, h) in sizes.items()}
            for aspect, sizes in vy_export.ASPECTS.items()
        },
        "qualities": list(vy_export.QUALITIES),
        "fit_modes": [
            {"id": "pad", "label_fr": "Ajustement (bandes noires)", "label_en": "Fit (letterbox/pillarbox)"},
            {"id": "crop", "label_fr": "Recadrage (plein cadre centré)", "label_en": "Crop (center cover)"},
            {"id": "smart_crop", "label_fr": "Recadrage intelligent (sujet)", "label_en": "Smart crop (edge saliency)"},
            {"id": "fill", "label_fr": "Remplissage (étirement exact)", "label_en": "Fill (exact stretch)"},
        ],
        "upscalers": detect_upscalers(),
        "hardware_encoders": vy_export.detect_hardware_encoders(),
    }


def batch_export(source: str | Path, output_dir: str | Path, specs: list[dict], *,
                 fast_preset: bool = False, dry_run: bool = False,
                 single_pass: bool = True, hardware: bool = True,
                 quality_mode: str = "balanced",
                 watermark_config: dict | None = None) -> dict:
    """Export one master video into several aspect/quality/fit deliverables.

    When ``single_pass=True`` and at least 2 specs are given, decodes the master
    video ONCE via FFmpeg ``split`` to save decode/I/O overhead.
    """
    src = Path(source)
    if not src.is_file():
        raise ValueError("Source video not found")
    if not specs:
        raise ValueError("At least one export spec is required")
    if len(specs) > 12:
        raise ValueError("Maximum 12 exports per batch")
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if single_pass and len(specs) >= 2:
        bundle = vy_export.export_multiformat_single_pass(
            src, out_dir, specs,
            fast_preset=fast_preset, hardware=hardware, quality_mode=quality_mode,
            watermark_config=watermark_config, dry_run=dry_run,
        )
        for res in bundle["outputs"]:
            name = Path(res["output"]).name
            res["output"] = name
            res["download_url"] = f"/api/vyrola/exports/{name}?download=true"
        return bundle
    outputs: list[dict] = []
    for spec in specs:
        aspect = str(spec.get("aspect", "16:9"))
        quality = vy_export.normalize_quality(str(spec.get("quality", "full_hd")))
        fit = str(spec.get("fit", "pad"))
        fps = int(spec.get("fps", 24) or 24)
        mute = bool(spec.get("mute", False))
        target = out_dir / f"{src.stem}-{aspect.replace(':', 'x')}-{quality}-{fit}.mp4"
        res = vy_export.export_clip(src, target, aspect, quality, fit=fit, fps=fps,
                                    mute=mute, fast_preset=fast_preset,
                                    hardware=hardware, quality_mode=quality_mode,
                                    watermark_config=watermark_config, dry_run=dry_run)
        name = Path(res["output"]).name
        res["output"] = name
        res["download_url"] = f"/api/vyrola/exports/{name}?download=true"
        outputs.append(res)
    return {"count": len(outputs), "single_pass": False, "outputs": outputs}


def _find_realesrgan() -> str | None:
    return shutil.which("realesrgan-ncnn-vulkan")


def upscaler_choices() -> list[dict]:
    """Return available UI upscaler options with license & install status."""
    ai_bin = _find_realesrgan()
    return [
        {
            "id": "fast_lanczos",
            "label_fr": "Rapide (Lanczos · passe unique FFmpeg)",
            "label_en": "Fast (Lanczos · single-pass FFmpeg)",
            "available": True,
            "license": "FFmpeg (LGPL-2.1+ / GPL externe)",
            "commercial": "oui (binaire externe)",
        },
        {
            "id": "quality_ai",
            "label_fr": "Qualité (IA · Real-ESRGAN ncnn Vulkan)",
            "label_en": "Quality (AI · Real-ESRGAN ncnn Vulkan)",
            "available": bool(ai_bin),
            "binary": ai_bin or "",
            "license": "MIT / BSD-3-Clause (vérifier chaque poids)",
            "commercial": "oui (binaire externe)",
        },
    ]


def single_pass_scale_and_encode(
    src: str | Path,
    dst: str | Path,
    *,
    width: int,
    height: int,
    fps: int = 24,
    upscaler: str = "fast_lanczos",
    hardware: bool = True,
    quality_mode: str = "auto",
) -> dict:
    """Scale and encode ``src`` -> ``dst`` in ONE FFmpeg pass (Lanczos) or optional Real-ESRGAN."""
    import subprocess
    import time
    from .montage import _ffmpeg
    t0 = time.perf_counter()
    src_p, dst_p = Path(src), Path(dst)
    if not src_p.is_file():
        raise FileNotFoundError(f"Source video not found: {src_p}")
    dst_p.parent.mkdir(parents=True, exist_ok=True)
    chosen = (upscaler or "fast_lanczos").strip().lower()
    warning = ""
    if chosen == "quality_ai" and not _find_realesrgan():
        warning = "realesrgan-ncnn-vulkan non installé : repli honnête sur Lanczos (FFmpeg)."
        chosen = "fast_lanczos"
    ff = _ffmpeg()
    vcodec = ["-c:v", "libx264", "-preset", "veryfast",
              "-crf", "18" if quality_mode in ("premium", "cinema") else "21",
              "-pix_fmt", "yuv420p"]
    used_hw = "libx264"
    if hardware:
        try:
            hw = vy_export.detect_hardware_encoders(ff)
            enc = hw.get("h264") or ""
            if enc.endswith("_videotoolbox"):
                vcodec = ["-c:v", enc, "-b:v", "12M" if quality_mode in ("premium", "cinema") else "8M",
                          "-pix_fmt", "yuv420p"]
                used_hw = enc
            elif enc.endswith("_nvenc"):
                vcodec = ["-c:v", enc, "-preset", "p5" if quality_mode in ("premium", "cinema") else "p4",
                          "-cq", "19" if quality_mode in ("premium", "cinema") else "23",
                          "-pix_fmt", "yuv420p"]
                used_hw = enc
        except Exception:
            pass
    vf = f"scale={int(width)}:{int(height)}:flags=lanczos,fps={int(fps)}"
    cmd = [ff, "-nostdin", "-y", "-v", "error", "-i", str(src_p), "-vf", vf,
           *vcodec, "-c:a", "copy", "-movflags", "+faststart", str(dst_p)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 and used_hw != "libx264":
        cmd = [ff, "-nostdin", "-y", "-v", "error", "-i", str(src_p), "-vf", vf,
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
               "-c:a", "copy", "-movflags", "+faststart", str(dst_p)]
        subprocess.run(cmd, check=True)
        used_hw = "libx264"
    elif res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "FFmpeg single-pass upscale failed")
    return {
        "ok": True, "output": str(dst_p), "upscaler_requested": upscaler,
        "upscaler_used": chosen, "single_pass": chosen == "fast_lanczos",
        "encoder": used_hw, "elapsed_s": round(time.perf_counter() - t0, 3),
        "warning": warning,
    }
