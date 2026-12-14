"""Vyrola Music Video Studio — cinematic music-video layer built on the Mondo engines.

This package is additive: it reuses the existing Mondo analysis, planning, rendering
and assembly engines (``mmv.engine``, ``mmv.pipeline``, ``mmv.final_assembly`` …) and
adds the Vyrola studio features:

- bilingual interface strings (French / English),
- music emotion analysis on top of :mod:`mmv.engine.analyze`,
- a permanent virtual-singer library,
- automatic cinematic scenario generation (deterministic core, optional local Ollama),
- pre-generation resource and cost estimation (arithmetic only — nothing is spent),
- aspect-ratio export presets (9:16, 16:9, 1:1, 4:5 — Full HD and 4K),
- hardware diagnostics and a Mac M2 / Windows 11 engine compatibility matrix.

Nothing here triggers any purchase: external engines run only with the user's own
API keys and explicit approval, exactly as in the base studio.
"""

__all__ = ["emotion", "singers", "scenario", "estimates", "export", "ollama", "diagnostics", "engine_matrix", "i18n"]

VYROLA_VERSION = "1.0.0"
