"""Pre-generation resource and cost estimation.

Pure arithmetic over the request and the existing render catalog
(:data:`mmv.render.CATALOG`) plus configurable per-call price estimates from
Settings. Nothing here calls a paid service or spends money — it only predicts,
so the user can review before approving any generation.
"""
from __future__ import annotations

import os
import shutil
import sys

# Calibration tables. Time factors are documented estimates (seconds per output
# second) labelled ESTIMATE everywhere they surface — never presented as guarantees.
LOCAL_TIME_SECONDS_PER_OUTPUT_SECOND = {
    "local_h3": 240.0,      # H3 ref-to-video on a 24 GB CUDA GPU; far slower on smaller hardware
    "comfy_sdk_h3": 240.0,
}
API_TIME_SECONDS_PER_OUTPUT_SECOND = {
    "wavespeed": 25.0, "seedance_2": 30.0, "seedance_2_5": 30.0, "wan_2_6": 30.0,
}
# Rough peak memory footprints (GB) for honest 16 GB Mac guidance. Estimates only.
MODEL_MEMORY_GB = {
    "local_h3": 28.0, "comfy_sdk_h3": 28.0,
    "writer_small_llm": 5.0, "lipsync_liveportrait": 4.0, "lipsync_sadtalker": 6.0,
}
FPS = 24


def total_ram_gb() -> float | None:
    """Total system RAM in GB (cross-platform, no third-party dependency)."""
    try:
        if sys.platform == "win32":
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return round(stat.ullTotalPhys / 1024 ** 3, 1)
        else:
            pages = os.sysconf("SC_PHYS_PAGES")
            page_size = os.sysconf("SC_PAGE_SIZE")
            return round(pages * page_size / 1024 ** 3, 1)
    except (OSError, ValueError, AttributeError):
        return None
    return None


def estimate(
    duration_seconds: float,
    *,
    backend: str = "local_h3",
    resolution: str = "768p",
    aspect: str = "16:9",
    quality: str = "full_hd",
    writer_calls: int = 1,
    vision_calls: int = 0,
    lipsync: bool = False,
    upscales: int = 0,
    settings: dict | None = None,
) -> dict:
    """Estimate jobs, wall time, memory and possible external costs before generation."""
    from ..render import CATALOG

    if duration_seconds <= 0:
        raise ValueError("duration_seconds must be positive")
    if backend not in CATALOG:
        raise ValueError("Unknown backend — see the render catalog")
    settings = settings or {}

    seconds = float(duration_seconds)
    passages = max(1, round(seconds / 22.0))            # planner target section length
    shots = max(1, round(seconds / 4.0))                # ~4 s average shot
    frames = round(seconds * FPS)
    render_jobs = shots                                # one render job per planned shot

    # Wall time estimate -------------------------------------------------
    table = LOCAL_TIME_SECONDS_PER_OUTPUT_SECOND if backend in LOCAL_TIME_SECONDS_PER_OUTPUT_SECOND else API_TIME_SECONDS_PER_OUTPUT_SECOND
    factor = table.get(backend, 30.0)
    if resolution in ("2k", "4k"):
        factor *= 2.2
    elif resolution == "1080p":
        factor *= 1.4
    elif resolution == "480p":
        factor *= 0.6
    render_seconds = seconds * factor
    if lipsync:
        render_seconds += seconds * 60.0               # lipsync pass estimate
    render_seconds += upscales * 90.0                  # upscale pass estimate
    minutes = round(render_seconds / 60.0, 1)

    # Memory estimate ----------------------------------------------------
    memory_needed = MODEL_MEMORY_GB.get(backend, 4.0)
    if lipsync:
        memory_needed += MODEL_MEMORY_GB["lipsync_liveportrait"]
    memory_needed += MODEL_MEMORY_GB["writer_small_llm"] * 0.6  # writer may run alongside
    ram = total_ram_gb()
    memory_warning = None
    if ram is not None and memory_needed > ram * 0.8:
        memory_warning = (
            f"Estimated peak model memory ~{memory_needed:.0f} GB exceeds 80% of the detected "
            f"{ram:.0f} GB RAM. Prefer a smaller local model, a cloud backend with your own key, "
            f"or a machine with more memory."
        )

    # Possible external costs (never charged here) ------------------------
    # CATALOG rates (WaveSpeed / Seedance / Wan 2.6) are billed PER OUTPUT SECOND
    # (see mmv/engine/backends/{seedance,wavespeed}.py::cost_for), NOT per shot.
    rates = CATALOG[backend].get("rates", {})
    per_second = float(rates.get(resolution, 0.0))
    render_cost = round(per_second * seconds, 2)
    writer_rate = float(settings.get("writer_call_estimate") or 0.0)
    vision_rate = float(settings.get("vision_call_estimate") or 0.0)
    writer_cost = round(writer_rate * writer_calls, 2)
    vision_cost = round(vision_rate * vision_calls, 2)
    total_cost = round(render_cost + writer_cost + vision_cost, 2)

    cost_note = None
    if total_cost > 0:
        cost_note = (
            f"Possible external charges up to ~{total_cost:.2f} (currency of your provider) if you "
            f"approve this run with your own API key. Local backends cost nothing. "
            f"Nothing is charged without your explicit approval."
        )

    return {
        "duration_seconds": round(seconds, 2),
        "backend": backend,
        "resolution": resolution,
        "aspect": aspect,
        "quality": quality,
        "passages_estimate": passages,
        "shots_estimate": shots,
        "render_jobs": render_jobs,
        "total_frames": frames,
        "time_estimate_minutes": minutes,
        "time_note": "ESTIMATE based on calibrated per-second factors; actual time varies with hardware and load.",
        "memory_estimate_gb": round(memory_needed, 1),
        "memory_detected_gb": ram,
        "memory_warning": memory_warning,
        "cost_estimate": {
            "render": render_cost, "rate_per_second": per_second, "rate_unit": "per_second",
            "writer": writer_cost, "vision": vision_cost,
            "total": total_cost, "note": cost_note or "Local run — estimated external cost 0.",
        },
    }
