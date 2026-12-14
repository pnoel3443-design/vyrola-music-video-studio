"""FFmpeg camera-motion animation — the honest no-engine renderer.

Renders REAL video files from still images with real camera movements
(zoom-in/out, pan left/right/up/down, gentle drift) plus optional audio
montage. The output is always labelled ``motion_kind="camera_animation"``:

**this is real frame animation (camera movement), NOT AI character motion.**
The UI repeats that label; AI motion (walk, gestures, slipping on stairs…)
requires a real engine (WanGP / Phosphene / ComfyUI) on the user's machine.
"""
from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path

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
        try:
            probe = subprocess.run([ffmpeg, "-version"], capture_output=True, text=True, timeout=20)
            version = (probe.stdout.splitlines() or [""])[0][:60]
        except (OSError, subprocess.SubprocessError):
            pass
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
                    timeout: int = 600) -> dict:
        """Render one camera-animated clip from one still image. Real FFmpeg run."""
        image, output = Path(image), Path(output)
        if not image.is_file():
            raise ValueError("Source image not found")
        if motion not in MOTIONS:
            motion = motion_from_description(motion)
        output.parent.mkdir(parents=True, exist_ok=True)
        frames = max(int(seconds * fps), fps)
        zoompan = MOTIONS[motion].format(frames=frames)
        scale = (f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=decrease,"
                 f"pad={width * 2}:{height * 2}:(ow-iw)/2:(oh-ih)/2,")
        vf = f"{scale}{zoompan},scale={width}:{height},setsar=1,fps={fps}"
        started = time.time()
        command = [_ffmpeg(), "-nostdin", "-y", "-v", "error", "-loop", "1",
                   "-i", str(image), "-t", f"{seconds:.3f}", "-vf", vf,
                   "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                   "-pix_fmt", "yuv420p", str(output)]
        completed = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        if completed.returncode != 0:
            raise ValueError(f"FFmpeg camera-animation failed: {completed.stderr.strip()[:300]}")
        elapsed = max(time.time() - started, 1e-3)
        return {"output": str(output), "seconds": seconds, "motion": motion,
                "motion_kind": "camera_animation",
                "camera_label_en": CAMERA_LABELS[motion]["en"],
                "camera_label_fr": CAMERA_LABELS[motion]["fr"],
                "render_seconds": round(elapsed, 2),
                "fps": fps, "resolution": f"{width}x{height}",
                "measured": {"render_seconds": round(elapsed, 2),
                             "render_fps": round(frames / elapsed, 1)}}

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if not request.start_image:
            return GenerationResult(ok=False, engine=self.name,
                                    message_en="Camera animation needs a source image.",
                                    message_fr="L'animation caméra nécessite une image source.")
        try:
            data = self.render_clip(request.start_image, request.output or "clip.mp4",
                                    seconds=request.seconds, motion=request.motion or "drift",
                                    fps=request.fps)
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
