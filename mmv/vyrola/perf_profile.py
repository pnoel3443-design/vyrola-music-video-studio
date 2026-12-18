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
    "text_encoder_load_seconds",
    "prompt_encode_seconds",
    "dit_load_seconds",
    "compile_seconds",
    "denoise_seconds",
    "decode_seconds",
    "vae_decode_seconds",
    "rife_seconds",
    "upscale_seconds",
    "disk_write_seconds",
    "render_seconds",
    "montage_seconds",
    "export_seconds",
    "wall_clock_seconds",
    "total_seconds",
    "peak_mlx_gib",
    "peak_rss_mb",
    "peak_swap_mb",
    "free_ram_pct",
    "num_frames",
)

UNIFIED_STAGE_KEYS = (
    "text_encoder_load", "prompt_encode", "dit_load", "compile",
    "denoise", "vae_decode", "rife", "upscale", "disk_write",
)


def normalize_stage_timings(raw: dict[str, Any] | None) -> dict[str, float]:
    """Normalize FastMetal/FastWan stage timing dicts into the 9 unified stage keys."""
    if not isinstance(raw, dict):
        return {}
    aliases = {
        "text_encoder_load": ("text_encoder_load", "text_encoder_load_seconds"),
        "prompt_encode": ("prompt_encode", "prompt_encode_seconds", "text_encode_seconds"),
        "dit_load": ("dit_load", "dit_load_seconds"),
        "compile": ("compile", "mlx_compile", "compile_seconds"),
        "denoise": ("denoise", "denoise_seconds"),
        "vae_decode": ("vae_decode", "vae_decode_seconds", "decode_seconds"),
        "rife": ("rife", "rife_seconds"),
        "upscale": ("upscale", "upscale_seconds"),
        "disk_write": ("disk_write", "disk_write_seconds"),
    }
    out: dict[str, float] = {}
    for target, keys in aliases.items():
        for k in keys:
            v = raw.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
                out[target] = round(float(v), 4)
                break
    return out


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


def _bucket_key(engine: str, resolution: str, mode: str, run_kind: str, model_key: str = "",
                *, frames: int | None = None, rife: bool | None = None, compile_dit: bool | None = None) -> str:
    parts = [
        (engine or "unknown").lower(),
        (model_key or "default").lower(),
        (resolution or "auto").lower(),
        (mode or "auto").lower(),
        (run_kind or "unknown").lower(),
    ]
    if frames:
        parts.append(f"f{int(frames)}")
    if rife is not None:
        parts.append("rife1" if rife else "rife0")
    if compile_dit is not None:
        parts.append("cmp1" if compile_dit else "cmp0")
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
    frames_val = int(measured["num_frames"]) if isinstance(measured.get("num_frames"), (int, float)) and measured["num_frames"] > 0 else None
    rife_val = bool(measured["rife_enabled"]) if "rife_enabled" in measured and measured["rife_enabled"] is not None else None
    cmp_val = bool(measured["compile_enabled"]) if "compile_enabled" in measured and measured["compile_enabled"] is not None else None
    bkey = _bucket_key(engine, resolution or str(measured.get("output_resolution") or ""), mode, run_kind, model_key,
                       frames=frames_val, rife=rife_val, compile_dit=cmp_val)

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
        "frames": frames_val,
        "rife_enabled": rife_val,
        "compile_enabled": cmp_val,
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
    from .video_engines.base import RUN_KIND_LABELS
    path = _profile_path(home)
    data = read_json(path)
    if not (isinstance(data, dict) and data.get("schema_version") == 1):
        data = _empty_profile()
    data["run_kind_labels"] = RUN_KIND_LABELS
    for b in (data.get("buckets") or {}).values():
        rk = b.get("run_kind", "unknown")
        lbl = RUN_KIND_LABELS.get(rk, {"fr": rk, "en": rk})
        b["run_kind_label_fr"] = lbl["fr"]
        b["run_kind_label_en"] = lbl["en"]
    return data


def estimate_scene_seconds(
    home: str | Path,
    engine: str,
    *,
    resolution: str = "",
    mode: str = "auto",
    run_kind: str = "new_prompt",
    model_key: str = "",
    frames: int | None = None,
    rife: bool | None = None,
    compile_dit: bool | None = None,
) -> dict[str, Any]:
    """Return an honest ETA based strictly on recorded samples (never invented)."""
    profile = get_profile(home)
    buckets = profile.get("buckets") or {}
    bkey = _bucket_key(engine, resolution, mode, run_kind, model_key,
                       frames=frames, rife=rife, compile_dit=compile_dit)
    bucket = buckets.get(bkey)
    if not bucket or not (bucket.get("summary") or {}).get("count"):
        # Fallback 1: exact base key (engine|model|res|mode|run_kind)
        base_key = _bucket_key(engine, resolution, mode, run_kind, model_key)
        bucket = buckets.get(base_key)
    if not bucket or not (bucket.get("summary") or {}).get("count"):
        # Fallback 2: same engine + model_key + run_kind
        for b in buckets.values():
            if (b.get("engine") == engine and b.get("run_kind") == run_kind
                    and (not model_key or b.get("model_key") == model_key)
                    and (b.get("summary") or {}).get("count")):
                bucket = b
                break
    if not bucket or not (bucket.get("summary") or {}).get("count"):
        # Fallback 3: same engine + run_kind across resolutions
        for b in buckets.values():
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
    count = int(summary["count"])
    from .video_engines.base import RUN_KIND_LABELS
    rk_labels = RUN_KIND_LABELS.get(bucket["run_kind"], {"fr": bucket["run_kind"], "en": bucket["run_kind"]})
    return {
        "measured": True,
        "samples": count,
        "enough_samples": count >= 2,
        "confidence": "high" if count >= 3 else ("medium" if count == 2 else "low"),
        "run_kind": bucket["run_kind"],
        "run_kind_label_fr": rk_labels["fr"],
        "run_kind_label_en": rk_labels["en"],
        "resolution": bucket["resolution"],
        "median_seconds": round(med, 1),
        "range_seconds": [lo, hi],
        "note_fr": f"Basé sur {count} mesure(s) réelle(s) ({rk_labels['fr']}, {bucket['resolution'] or 'auto'}).",
        "note_en": f"Based on {count} real sample(s) ({rk_labels['en']}, {bucket['resolution'] or 'auto'}).",
    }
