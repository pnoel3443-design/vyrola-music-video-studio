"""Video engine adapter contract (Phase 4 — Magic Engine Universal).

One abstract contract, one adapter per engine, zero engine code inside VYROLA:

- ``phosphene``  — local HTTP API of Phosphene (Apple Silicon, MLX, MIT app).
- ``wangp``      — WanGP bridge (Windows/NVIDIA/AMD, Community License 2.0).
- ``ffmpeg_motion`` — real FFmpeg camera-motion animation of still images
  (honest fallback: never presented as AI motion generation).

Every adapter reports real detections only; an engine that is not installed or
not running is labelled with the honest status set and never fakes output.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# The 7 honest status labels (Phase 2) reused everywhere.
STATUS_LABELS = {
    "installed_tested": {"en": "installed & tested", "fr": "installé et testé"},
    "installed_untested": {"en": "installed, not tested", "fr": "installé mais non testé"},
    "theoretical": {"en": "compatible in theory", "fr": "compatible en théorie"},
    "not_installed": {"en": "not installed", "fr": "non installé"},
    "not_recommended": {"en": "not recommended", "fr": "non recommandé"},
    "incompatible": {"en": "incompatible", "fr": "incompatible"},
    "paid_external": {"en": "external paid service", "fr": "service externe payant"},
}


@dataclass
class EngineStatus:
    name: str
    label: str                       # human name shown in the UI
    status: str                      # one of STATUS_LABELS
    installed: bool = False
    running: bool = False
    version: str = ""
    url: str = ""                    # local endpoint when running
    models: list = field(default_factory=list)
    license_note_en: str = ""
    license_note_fr: str = ""
    disclosure_en: str = ""          # engines with integration disclosure terms
    disclosure_fr: str = ""
    detail_en: str = ""
    detail_fr: str = ""

    def as_dict(self) -> dict:
        return {key: value for key, value in self.__dict__.items()}


@dataclass
class GenerationRequest:
    prompt: str
    start_image: str = ""            # path to a still (Magic Image Direct)
    end_image: str = ""              # optional end frame when the engine supports it
    seconds: float = 5.0
    resolution: str = "768p"
    aspect: str = ""                 # optional "16:9" | "9:16" | "1:1" | "4:5"
    width: int = 0                   # optional explicit target width (overrides resolution preset)
    height: int = 0                  # optional explicit target height
    quality: str = "balanced"        # fast | balanced | ultra
    mode: str = "auto"               # express | turbo | premium | cinema | auto
    fps: int = 24
    seed: int = 0
    motion: str = ""                 # Magic Motion description
    audio: str = ""                  # optional soundtrack path for engines with audio
    output: str = ""                 # requested output path (mp4)
    engine_options: dict = field(default_factory=dict)  # optional expert overrides

    def as_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class GenerationResult:
    ok: bool
    engine: str = ""
    job_id: str = ""
    outputs: list = field(default_factory=list)
    motion_kind: str = "ai"          # "ai" | "camera_animation" | "storyboard_card" | ""
    seconds: float = 0.0
    resolution: str = ""
    measured: dict = field(default_factory=dict)   # real measurements only
    cache_hit: bool | None = None    # True = cached prompt embed, False = new/cold, None = N/A
    warnings: list = field(default_factory=list)
    message_en: str = ""
    message_fr: str = ""

    def as_dict(self) -> dict:
        return dict(self.__dict__)


class VideoEngine:
    """Adapter contract. Implementations must never fabricate results."""

    name = "base"
    label = "Base"

    def detect(self) -> EngineStatus:
        raise NotImplementedError

    def capabilities(self) -> dict:
        """{start_end_frames, extend, audio, lip_sync, max_seconds, batch, pause}"""
        return {}

    def is_compatible(self, profile: dict | None = None) -> tuple[bool, str]:
        """Return (compatible, reason). Must reflect real OS/arch/hardware."""
        st = self.detect()
        return st.status != "incompatible", st.detail_en

    def load(self) -> dict:
        """Prepare/load the engine on demand (no-op for out-of-process adapters)."""
        return {"ok": True, "engine": self.name, "loaded": True}

    def unload(self) -> dict:
        """Release memory/models when another heavy engine needs the machine."""
        return {"ok": True, "engine": self.name, "unloaded": True}

    def progress(self, job_id: str) -> dict:
        """Return real job progress or {'state': 'unknown'} (never fake progress)."""
        return {"state": "unknown", "job_id": job_id}

    def generate(self, request: GenerationRequest) -> GenerationResult:
        raise NotImplementedError

    def stop(self, job_id: str) -> bool:
        return False

    def set_paused(self, paused: bool) -> bool:
        return False

    def install_instructions(self) -> dict:
        """Honest install instructions & requirements (no unrequested downloads)."""
        return {"engine": self.name, "automatic": False, "commands": [], "note_en": "", "note_fr": ""}
