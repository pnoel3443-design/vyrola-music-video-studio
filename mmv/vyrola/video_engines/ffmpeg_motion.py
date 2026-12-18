"""FFmpeg camera-motion animation — the honest no-engine renderer.

Renders REAL video files from still images with real camera movements
(zoom-in/out, pan left/right/up/down, gentle drift) plus optional audio
montage. The output is always labelled ``motion_kind="camera_animation"``:

**this is real frame animation (camera movement), NOT AI character motion.**
The UI repeats that label; AI motion (walk, gestures, slipping on stairs…)
requires a real engine (WanGP / Phosphene / ComfyUI) on the user's machine.
"""
from __future__ import annotations

import concurrent.futures
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable

from ..export import run_with_encoder_fallback
from .base import EngineStatus, GenerationRequest, GenerationResult, VideoEngine

MOTIONS = {
    "zoom_in": "zoompan=z='min(zoom+0.0015,1.5)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'",
    "zoom_out": "zoompan=z='max(1.5-0.0015*on,1.0)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'",
    "pan_right": "zoompan=z=1.25:d={frames}:x='(iw-iw/zoom)*on/{frames}':y='ih/2-(ih/zoom/2)'",
    "pan_left": "zoompan=z=1.25:d={frames}:x='(iw-iw/zoom)*(1-on/{frames})':y='ih/2-(ih/zoom/2)'",
    "pan_up": "zoompan=z=1.25:d={frames}:x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*(1-on/{frames})'",
    "drift": "zoompan=z='1.08+0.04*sin(on/{frames}*3.14159)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'",
    "static": "zoompan=z=1.0:d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'",
}

def render_storyboard_card(title: str, prompt: str, output_png: str | Path,
                           *, width: int = 1280, height: int = 720,
                           scene_number: int = 1) -> Path:
    """Create a clearly-labelled storyboard caption PNG when no reference image
    is supplied yet (used with FFmpeg camera motion — NOT AI video generation)."""
    import textwrap
    from PIL import Image, ImageDraw, ImageFont

    output_png = Path(output_png)
    output_png.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (width, height), (14, 5, 9))
    draw = ImageDraw.Draw(img)
    for step in range(40):
        alpha = max(0, 48 - step)
        step_h = max(1, height // 120)
        draw.rectangle([(0, step * step_h), (width, (step + 1) * step_h)],
                       fill=(14 + alpha, 5, 9 + alpha // 4))
    pad = max(24, min(width, height) // 20)
    draw.rectangle([(pad, pad), (width - pad, height - pad)], outline=(220, 20, 56), width=3)

    font_lg = font_sm = font_xs = None
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "C:/Windows/Fonts/arialbd.ttf",
    ):
        if Path(candidate).is_file():
            try:
                font_lg = ImageFont.truetype(candidate, max(22, min(width, height) // 18))
                font_sm = ImageFont.truetype(candidate, max(16, min(width, height) // 28))
                font_xs = ImageFont.truetype(candidate, max(13, min(width, height) // 36))
                break
            except Exception:
                pass
    if font_lg is None:
        font_lg = font_sm = font_xs = ImageFont.load_default()

    draw.text((pad * 2, pad * 2), f"VYROLA STORYBOARD — SCÈNE {scene_number}",
              fill=(255, 70, 102), font=font_xs)
    draw.text((pad * 2, pad * 2 + 40), (title or f"Scène {scene_number}").strip()[:64],
              fill=(250, 246, 247), font=font_lg)

    body = (prompt or "").strip()[:320]
    lines = textwrap.wrap(body, width=max(24, width // 22))[:7]
    y = height // 2 - (len(lines) * 14)
    for line in lines:
        draw.text((pad * 2, y), line, fill=(224, 212, 216), font=font_sm)
        y += max(26, min(width, height) // 22)

    draw.text((pad * 2, height - pad * 2 - 18),
              "Animatique FFmpeg (pas une vidéo IA) — importez une image ou un moteur IA",
              fill=(168, 128, 138), font=font_xs)
    img.save(output_png, "PNG")
    return output_png


CAMERA_LABELS = {
    "zoom_in": {"en": "slow zoom in", "fr": "zoom avant lent"},
    "zoom_out": {"en": "slow zoom out", "fr": "zoom arrière lent"},
    "pan_right": {"en": "pan to the right", "fr": "panoramique vers la droite"},
    "pan_left": {"en": "pan to the left", "fr": "panoramique vers la gauche"},
    "pan_up": {"en": "tilt up", "fr": "mouvement vers le haut"},
    "drift": {"en": "gentle floating drift", "fr": "léger mouvement flottant"},
    "static": {"en": "locked-off frame", "fr": "plan fixe"},
}


def _ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:                              # pragma: no cover
        raise ValueError("FFmpeg is required for camera-animation rendering.") from exc


def motion_from_description(description: str) -> str:
    """Map a simple Magic Motion sentence to a camera movement (deterministic)."""
    text = (description or "").lower()
    if "zoom in" in text or "avance" in text or "zoom avant" in text:
        return "zoom_in"
    if "zoom out" in text or "recule" in text or "zoom arrière" in text:
        return "zoom_out"
    if "right" in text or "droite" in text:
        return "pan_right"
    if "left" in text or "gauche" in text:
        return "pan_left"
    if "up" in text or "haut" in text or "lev" in text:
        return "pan_up"
    if "fixe" in text or "static" in text or "locked" in text:
        return "static"
    return "drift"


class FFmpegMotionEngine(VideoEngine):
    name = "ffmpeg_motion"
    label = "FFmpeg camera animation (not AI motion)"

    def detect(self) -> EngineStatus:
        try:
            ffmpeg = _ffmpeg()
        except ValueError:
            return EngineStatus(name=self.name, label=self.label, status="not_installed",
                                detail_en="FFmpeg missing.", detail_fr="FFmpeg manquant.")
        version = ""
        has_x264 = False
        try:
            probe = subprocess.run([ffmpeg, "-version"], capture_output=True, text=True, timeout=20)
            version = (probe.stdout.splitlines() or [""])[0][:60]
            enc = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=20)
            has_x264 = "libx264" in (enc.stdout or "")
        except (OSError, subprocess.SubprocessError):
            pass
        if not has_x264:
            return EngineStatus(name=self.name, label=self.label, status="installed_untested",
                                installed=True, running=False, version=version,
                                detail_en="FFmpeg found, but libx264 encoder was not detected.",
                                detail_fr="FFmpeg détecté, mais l'encodeur libx264 est absent.")
        return EngineStatus(name=self.name, label=self.label, status="installed_tested",
                            installed=True, running=True, version=version,
                            license_note_en="FFmpeg (LGPL/GPL) — free, local.",
                            license_note_fr="FFmpeg (LGPL/GPL) — gratuit, local.",
                            detail_en=("Real camera-motion animation of still images "
                                       "(zoom, pan, drift). NOT AI character motion."),
                            detail_fr=("Animation par mouvement de caméra réel d'images fixes "
                                       "(zoom, panoramique). PAS un mouvement IA du personnage."))

    def capabilities(self) -> dict:
        return {"start_end_frames": False, "extend": False, "audio": True,
                "lip_sync": False, "max_seconds": 600, "batch": True, "pause": False,
                "motion_kinds": sorted(MOTIONS)}

    def render_clip(self, image: str | Path, output: str | Path, *, seconds: float = 5.0,
                    motion: str = "drift", fps: int = 24, width: int = 1280, height: int = 720,
                    hardware: bool = True, quality_mode: str = "balanced", threads: int = 0,
                    timeout: int = 600) -> dict:
        """Render one camera-animated clip from one still image. Real FFmpeg run."""
        image, output = Path(image), Path(output)
        if not image.is_file():
            raise ValueError("Source image not found")
        if motion not in MOTIONS:
            motion = motion_from_description(motion)
        output.parent.mkdir(parents=True, exist_ok=True)
        frames = max(int(seconds * fps), fps)
        width = max(16, int(width) - (int(width) % 2))
        height = max(16, int(height) - (int(height) % 2))
        zoompan = MOTIONS[motion].format(frames=frames) + f":s={width}x{height}:fps={fps}"
        # Mild supersampling (capped) keeps pan/zoom crisp without wasting CPU on 4x overscale.
        ss = 1.5 if (width * height) <= (1280 * 720) else 1.15
        sw = max(width, int(round(width * ss)) // 2 * 2)
        sh = max(height, int(round(height * ss)) // 2 * 2)
        scale = (f"scale={sw}:{sh}:force_original_aspect_ratio=increase,"
                 f"crop={sw}:{sh},")
        vf = f"{scale}{zoompan},setsar=1,format=yuv420p"
        started = time.time()
        ffmpeg = _ffmpeg()
        t_args = ["-threads", str(int(threads))] if threads and int(threads) > 0 else []

        def _build(v_args: list[str]) -> list[str]:
            return [ffmpeg, "-nostdin", "-y", "-v", "error", *t_args,
                    "-i", str(image), "-vf", vf,
                    "-frames:v", str(frames), "-t", f"{seconds:.3f}",
                    *v_args, "-movflags", "+faststart", str(output)]

        completed, enc_name, is_hw = run_with_encoder_fallback(
            ffmpeg, _build, quality_mode=quality_mode, fast_preset=True,
            crf=18, hardware=hardware, timeout=timeout,
        )
        if completed.returncode != 0:
            raise ValueError(f"FFmpeg camera-animation failed: {completed.stderr.strip()[:300]}")
        elapsed = max(time.time() - started, 1e-3)
        return {"output": str(output), "seconds": seconds, "motion": motion,
                "motion_kind": "camera_animation",
                "is_ai_video": False,
                "encoder": enc_name,
                "hardware_accelerated": is_hw,
                "camera_label_en": CAMERA_LABELS[motion]["en"],
                "camera_label_fr": CAMERA_LABELS[motion]["fr"],
                "render_seconds": round(elapsed, 2),
                "fps": fps, "resolution": f"{width}x{height}",
                "measured": {"render_seconds": round(elapsed, 2),
                             "render_fps": round(frames / elapsed, 1)}}

    def render_clips_parallel(
        self,
        items: list[dict],
        *,
        max_workers: int = 0,
        hardware: bool = True,
        quality_mode: str = "balanced",
        on_done: Callable[[int, dict], None] | None = None,
        stop_event: threading.Event | None = None,
    ) -> list[dict]:
        """Render multiple still-image camera-motion clips concurrently across CPU cores.

        Never touches AI GPU slots; always labels outputs ``is_ai_video=False``.
        Each item expects ``image`` and ``output`` plus optional ``seconds``,
        ``motion``, ``fps``, ``width``, ``height``, ``scene_index``.
        """
        if not items:
            return []
        cpus = os.cpu_count() or 2
        workers = int(max_workers or 0)
        if workers <= 0:
            # zoompan is single-threaded, so up to 1 worker per core (capped at 6) saturates CPU cleanly.
            workers = min(6, max(1, cpus))
        workers = min(workers, len(items), max(1, cpus))
        per_threads = max(1, cpus // workers) if workers > 1 else 0
        results: list[dict | None] = [None] * len(items)

        def _one(pos: int, item: dict) -> tuple[int, dict]:
            if stop_event is not None and stop_event.is_set():
                return pos, {"ok": False, "cancelled": True, "scene_index": item.get("scene_index", pos)}
            res = self.render_clip(
                item["image"], item["output"],
                seconds=float(item.get("seconds", 4.0) or 4.0),
                motion=str(item.get("motion", "drift") or "drift"),
                fps=int(item.get("fps", 24) or 24),
                width=int(item.get("width", 1280) or 1280),
                height=int(item.get("height", 720) or 720),
                hardware=hardware, quality_mode=quality_mode,
                threads=per_threads,
            )
            res["ok"] = True
            res["scene_index"] = item.get("scene_index", pos)
            return pos, res

        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [pool.submit(_one, i, it) for i, it in enumerate(items)]
            for fut in concurrent.futures.as_completed(futs):
                pos, res = fut.result()
                results[pos] = res
                if on_done is not None and res.get("ok"):
                    on_done(pos, res)
        return [r or {"ok": False} for r in results]

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if not request.start_image:
            return GenerationResult(ok=False, engine=self.name,
                                    message_en="Camera animation needs a source image.",
                                    message_fr="L'animation caméra nécessite une image source.")
        width = int(request.width or 0)
        height = int(request.height or 0)
        if not width or not height:
            res = (request.resolution or "720p").lower()
            if "x" in res:
                try:
                    w_s, h_s = res.split("x", 1)
                    width, height = int(w_s), int(h_s)
                except ValueError:
                    width, height = 1280, 720
            else:
                aspect = request.aspect or "16:9"
                table = {
                    "16:9": {"480p": (854, 480), "720p": (1280, 720), "1080p": (1920, 1080)},
                    "9:16": {"480p": (480, 854), "720p": (720, 1280), "1080p": (1080, 1920)},
                    "1:1":  {"480p": (480, 480), "720p": (720, 720),  "1080p": (1080, 1080)},
                    "4:5":  {"480p": (480, 600), "720p": (720, 900),  "1080p": (1080, 1350)},
                }
                width, height = table.get(aspect, table["16:9"]).get(res, (1280, 720))
        try:
            data = self.render_clip(request.start_image, request.output or "clip.mp4",
                                    seconds=request.seconds, motion=request.motion or "drift",
                                    fps=request.fps, width=width, height=height,
                                    quality_mode=request.mode or "balanced")
        except ValueError as exc:
            return GenerationResult(ok=False, engine=self.name,
                                    message_en=str(exc), message_fr=str(exc))
        return GenerationResult(ok=True, engine=self.name,
                                outputs=[data["output"]], motion_kind="camera_animation",
                                seconds=data["seconds"], resolution=data["resolution"],
                                measured=data["measured"],
                                message_en=(f"Camera animation rendered ({data['camera_label_en']}) "
                                            "— real frames, not AI character motion."),
                                message_fr=(f"Animation caméra rendue ({data['camera_label_fr']}) "
                                            "— images réelles, pas un mouvement IA du personnage."))
