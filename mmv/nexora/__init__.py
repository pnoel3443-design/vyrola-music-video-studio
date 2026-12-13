"""NEXORA MAGIC ENGINE — shared technology layer (Phase 5).

One modular engine core for VYROLA today and VIDEOLOOP later. GUI-free:
everything here is importable by any front-end. It aggregates the existing
adapters (no duplication): Ollama (texts), ComfyUI (images), Phosphene/LTX and
WanGP (video), FFmpeg (montage), local voices, subtitles, MAGIC SAFETY,
model registry and resource guards.
"""
from __future__ import annotations

from .engine import (NexoraEngine, aggregate_status, engine_registry, resource_report)
from .resources import check_memory_budget, one_heavy_engine_at_a_time

__all__ = [
    "NexoraEngine", "aggregate_status", "engine_registry", "resource_report",
    "check_memory_budget", "one_heavy_engine_at_a_time",
]
