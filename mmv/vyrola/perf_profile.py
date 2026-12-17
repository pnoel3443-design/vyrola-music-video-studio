"""Persistent per-machine measured performance profile.

Stores ONLY real measured timings under ``<home>/vyrola/perf-profile.json``.
Strictly separates:
- ``new_prompt`` (or cold/uncached) vs ``cached_prompt``
- Stage timings: ``text_encode_seconds``, ``dit_load_seconds``, ``denoise_seconds``,
  ``decode_seconds``, ``rife_seconds``, ``montage_seconds``, ``wall_clock_seconds``
- Memory indicators: ``peak_mlx_gib`` (MLX active GPU buffer only, NOT total RAM)
  and ``peak_rss_mb`` (Python host process RSS)

Never fabricates timings when no real sample has been recorded.
"""
from __future__ import annotations

import platform
import time
from pathlib import Path
from typing import Any

from mmv.storage import read_json, write_json

_MAX_SAMPLES_PER_BUCKET = 30
_NUMERIC_KEYS = (
    "text_encode_seconds",
    "dit_load_seconds",
    "denoise_seconds",
    "decode_seconds",
    "rife_seconds",
    "render_seconds",
    "montage_seconds",
    "export_seconds",
    "wall_clock_seconds",
    "total_seconds",
    "peak_mlx_gib",
    "peak_rss_mb",
)


def _profile_path(home: str | Path) -> Path:
    return Path(home) / "vyrola" / "perf-profile.json"


def _empty_profile() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "machine": {
            "system": platform.system(),
            "machine": platform.machine(),
            "release": platform.release(),
        },
        "updated_at": None,
        "buckets": {},
        "total_samples": 0,
        "policy_fr": "Seules des mesures réelles effectuées sur cette machine sont enregistrées. "
                     "Les exécutions 'new_prompt' (cache froid) et 'cached_prompt' (cache chaud) ne sont jamais mélangées.",
        "policy_en": "Only real measurements recorded on this machine are stored. "
                     "'new_prompt' and 'cached_prompt' runs are never mixed.",
    }


def _bucket_key(engine: str, resolution: str, mode: str, run_kind: str, model_key: str = "") -> str:
    parts = [
        (engine or "unknown").lower(),
        (model_key or "default").lower(),
        (resolution or "auto").lower(),
        (mode or "auto").lower(),
        (run_kind or "unknown").lower(),
    ]
    return "|".join(parts)


def record_measurement(
    home: str | Path,
    engine: str,
    measured: dict[str, Any] | None,
    *,
    resolution: str = "",
    mode: str = "auto",
) -> dict[str, Any]:
    """Append one real measured sample and refresh bucket aggregates (median/min/max)."""
    if not measured or not isinstance(measured, dict):
        return get_profile(home)
    path = _profile_path(home)
    profile = read_json(path)
    if not isinstance(profile, dict) or profile.get("schema_version") != 1:
        profile = _empty_profile()

    run_kind = str(measured.get("run_kind") or (
        "cached_prompt" if measured.get("prompt_cache_hit") is True else
        "new_prompt" if measured.get("prompt_cache_hit") is False else "standard"
    ))
    model_key = str(measured.get("model_key") or "")
    bkey = _bucket_key(engine, resolution or str(measured.get("output_resolution") or ""), mode, run_kind, model_key)

    sample: dict[str, Any] = {"ts": round(time.time(), 1)}
    for k in _NUMERIC_KEYS:
        val = measured.get(k)
        if isinstance(val, (int, float)):
            sample[k] = round(float(val), 3)
    if len(sample) <= 1:
        return profile

    bucket = profile["buckets"].setdefault(bkey, {
        "engine": engine,
        "model_key": model_key,
        "resolution": resolution or str(measured.get("output_resolution") or ""),
        "mode": mode,
        "run_kind": run_kind,
        "samples": [],
        "summary": {},
    })
    bucket["samples"].append(sample)
    bucket["samples"] = bucket["samples"][-_MAX_SAMPLES_PER_BUCKET:]
    bucket["summary"] = _summarize(bucket["samples"])
    profile["updated_at"] = sample["ts"]
    profile["total_samples"] = sum(len(b.get("samples") or []) for b in profile["buckets"].values())
    write_json(path, profile)
    return profile


def _summarize(samples: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"count": len(samples)}
    for k in _NUMERIC_KEYS:
        vals = sorted(float(s[k]) for s in samples if isinstance(s.get(k), (int, float)))
        if not vals:
            continue
        mid = len(vals) // 2
        median = vals[mid] if len(vals) % 2 == 1 else (vals[mid - 1] + vals[mid]) / 2.0
        out[k] = {
            "median": round(median, 3),
            "min": round(vals[0], 3),
            "max": round(vals[-1], 3),
        }
    return out


def get_profile(home: str | Path) -> dict[str, Any]:
    path = _profile_path(home)
    data = read_json(path)
    if isinstance(data, dict) and data.get("schema_version") == 1:
        return data
    return _empty_profile()


def estimate_scene_seconds(
    home: str | Path,
    engine: str,
    *,
    resolution: str = "",
    mode: str = "auto",
    run_kind: str = "new_prompt",
    model_key: str = "",
) -> dict[str, Any]:
    """Return an honest ETA based strictly on recorded samples (never invented)."""
    profile = get_profile(home)
    bkey = _bucket_key(engine, resolution, mode, run_kind, model_key)
    bucket = (profile.get("buckets") or {}).get(bkey)
    if not bucket or not (bucket.get("summary") or {}).get("count"):
        # Try matching same engine + run_kind across resolutions if exact bucket empty.
        for b in (profile.get("buckets") or {}).values():
            if b.get("engine") == engine and b.get("run_kind") == run_kind and (b.get("summary") or {}).get("count"):
                bucket = b
                break
    if not bucket:
        return {
            "measured": False,
            "samples": 0,
            "median_seconds": None,
            "range_seconds": None,
            "note_fr": "Aucune mesure enregistrée sur cette machine pour cette configuration (pas d'estimation inventée).",
            "note_en": "No recorded measurement on this machine for this configuration (no fabricated estimate).",
        }
    summary = bucket["summary"]
    wall = summary.get("wall_clock_seconds") or summary.get("total_seconds") or summary.get("render_seconds")
    if not wall:
        return {"measured": False, "samples": summary.get("count", 0), "median_seconds": None, "range_seconds": None}
    med = float(wall["median"])
    lo = max(0.1, round(min(float(wall["min"]), med * 0.75), 1))
    hi = round(max(float(wall["max"]), med * 1.35), 1)
    return {
        "measured": True,
        "samples": summary["count"],
        "run_kind": bucket["run_kind"],
        "resolution": bucket["resolution"],
        "median_seconds": round(med, 1),
        "range_seconds": [lo, hi],
        "note_fr": f"Basé sur {summary['count']} mesure(s) réelle(s) ({bucket['run_kind']}, {bucket['resolution']}).",
        "note_en": f"Based on {summary['count']} real sample(s) ({bucket['run_kind']}, {bucket['resolution']}).",
    }
