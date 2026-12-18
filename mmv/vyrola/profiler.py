"""Real per-stage pipeline profiler for VYROLA ULTIMATE (Lot B).

Records genuine wall-clock durations, free RAM, swap usage, and run kind
(``cold``, ``warm``, ``successive``) for every creation stage without
fabricating timings or introducing external dependencies.

Persists one JSON file per run under ``<home>/vyrola/profiles/<run_id>.json``
and keeps an append-only JSONL summary under ``<home>/vyrola/profiles/runs.jsonl``
so users can compare cold vs. warm vs. successive Mac/Windows runs strictly
at identical parameters.
"""
from __future__ import annotations

import contextlib
import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Iterator

from mmv.nexora import resources as nx_res
from mmv.storage import identifier

KNOWN_STAGES: tuple[str, ...] = (
    "storyboard_analyze_idea",
    "storyboard_build_scenario",
    "storyboard_split_scenes",
    "storyboard_optimize_prompts",
    "storyboard_check_constraints",
    "storyboard_prepare",
    "model_load",
    "text_encoder_load",
    "prompt_encode",
    "dit_load",
    "mlx_compile",
    "denoise",
    "vae_decode",
    "rife",
    "memory_transfer",
    "disk_write",
    "montage_probe",
    "montage_audio",
    "montage_video",
    "montage_mux",
    "export",
    "watermark",
    "editorial",
    "continuity_pack",
    "other",
)

_LOCK = threading.RLock()
_SEEN_MODELS: set[str] = set()
_RUN_COUNTER = 0


_MODEL_COUNTS: dict[str, int] = {}


def classify_run_kind(model_key: str = "") -> str:
    """Return ``cold`` on first call for ``model_key`` in this process, ``warm`` on second, ``successive`` after."""
    global _RUN_COUNTER
    with _LOCK:
        _RUN_COUNTER += 1
        key = (model_key or "__default__").strip().lower()
        cnt = _MODEL_COUNTS.get(key, 0) + 1
        _MODEL_COUNTS[key] = cnt
        _SEEN_MODELS.add(key)
        if cnt == 1:
            return "cold"
        return "warm" if cnt == 2 else "successive"


def _sample_memory() -> dict[str, Any]:
    snap: dict[str, Any] = {}
    try:
        mp = nx_res.memory_pressure() or {}
        if "free_ram_gb" in mp:
            snap["free_ram_gb"] = round(float(mp["free_ram_gb"]), 3)
        elif hasattr(nx_res, "free_ram_gb"):
            fr = nx_res.free_ram_gb()
            if fr is not None:
                snap["free_ram_gb"] = round(float(fr), 3)
        if "swap_used_mb" in mp and mp["swap_used_mb"] is not None:
            snap["swap_used_mb"] = round(float(mp["swap_used_mb"]), 1)
        if "level" in mp:
            snap["pressure_level"] = str(mp["level"])
    except Exception:                                         # noqa: BLE001
        pass
    return snap


class StageProfiler:
    """Thread-safe collector for real stage timings of a single job."""

    def __init__(
        self,
        home: str | Path | None = None,
        *,
        run_id: str = "",
        project_id: str = "",
        kind: str = "production",
        model_key: str = "",
        run_kind: str = "",
        meta: dict[str, Any] | None = None,
    ) -> None:
        self.home = Path(home) if home else None
        raw_id = (run_id or f"{kind}-{uuid.uuid4().hex[:10]}").lower()
        safe = "".join(c if c.isalnum() or c in "_-" else "-" for c in raw_id)[:60].strip("-") or "run"
        self.run_id = identifier(safe)
        self.project_id = str(project_id or "")
        self.kind = str(kind or "production")
        self.model_key = str(model_key or "")
        self.run_kind = run_kind if run_kind in ("cold", "warm", "successive") else classify_run_kind(self.model_key)
        self.meta: dict[str, Any] = dict(meta or {})
        self.started_wall = time.time()
        self.started_mono = time.perf_counter()
        self.finished_wall: float | None = None
        self.spans: list[dict[str, Any]] = []
        self._lock = threading.RLock()
        self.mem_start = _sample_memory()
        self.mem_end: dict[str, Any] = {}

    @contextlib.contextmanager
    def span(self, stage: str, *, label: str = "", **extra: Any) -> Iterator[dict[str, Any]]:
        """Measure one real execution span and append it to ``self.spans``."""
        rec: dict[str, Any] = {
            "stage": str(stage or "other"),
            "label": str(label or stage or "other"),
            "started_offset_s": round(time.perf_counter() - self.started_mono, 4),
            "status": "ok",
            "meta": dict(extra),
        }
        mem_before = _sample_memory()
        t0 = time.perf_counter()
        try:
            yield rec
        except BaseException as exc:
            rec["status"] = "error"
            rec["error"] = f"{type(exc).__name__}: {exc}"[:240]
            raise
        finally:
            rec["duration_s"] = round(time.perf_counter() - t0, 4)
            mem_after = _sample_memory()
            if "swap_used_mb" in mem_before and "swap_used_mb" in mem_after:
                rec["swap_delta_mb"] = round(mem_after["swap_used_mb"] - mem_before["swap_used_mb"], 1)
            if "free_ram_gb" in mem_after:
                rec["free_ram_gb_after"] = mem_after["free_ram_gb"]
            with self._lock:
                self.spans.append(rec)

    def record(self, stage: str, duration_s: float, *, label: str = "", status: str = "ok", **extra: Any) -> None:
        """Record an already-measured external stage duration (e.g. parsed from FastMetal stdout)."""
        with self._lock:
            self.spans.append({
                "stage": str(stage or "other"),
                "label": str(label or stage or "other"),
                "started_offset_s": round(time.perf_counter() - self.started_mono, 4),
                "duration_s": round(max(0.0, float(duration_s)), 4),
                "status": str(status),
                "meta": dict(extra),
            })

    def summary(self) -> dict[str, Any]:
        with self._lock:
            spans = list(self.spans)
        by_stage: dict[str, float] = {}
        for s in spans:
            k = s["stage"]
            by_stage[k] = round(by_stage.get(k, 0.0) + float(s.get("duration_s", 0.0)), 4)
        total_s = round(time.perf_counter() - self.started_mono, 4)
        return {
            "run_id": self.run_id,
            "project_id": self.project_id,
            "kind": self.kind,
            "model_key": self.model_key,
            "run_kind": self.run_kind,
            "started_at": self.started_wall,
            "finished_at": self.finished_wall,
            "total_s": total_s,
            "by_stage_s": by_stage,
            "span_count": len(spans),
            "spans": spans,
            "memory_start": self.mem_start,
            "memory_end": self.mem_end,
            "meta": dict(self.meta),
            "source": "real_wall_clock",
        }

    def save(self) -> dict[str, Any]:
        self.finished_wall = time.time()
        self.mem_end = _sample_memory()
        data = self.summary()
        if self.home is None:
            return data
        pdir = self.home / "vyrola" / "profiles"
        pdir.mkdir(parents=True, exist_ok=True)
        out_path = pdir / f"{self.run_id}.json"
        out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        line = {k: data[k] for k in ("run_id", "project_id", "kind", "model_key", "run_kind", "started_at", "total_s", "by_stage_s", "span_count")}
        with _LOCK:
            with (pdir / "runs.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(line, ensure_ascii=False) + "\n")
        return data


def list_profiles(home: str | Path, *, limit: int = 50) -> list[dict[str, Any]]:
    pdir = Path(home) / "vyrola" / "profiles"
    jl = pdir / "runs.jsonl"
    if not jl.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for ln in jl.read_text(encoding="utf-8", errors="ignore").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            rows.append(json.loads(ln))
        except json.JSONDecodeError:
            continue
    return list(reversed(rows[-max(1, min(500, int(limit))):]))


def load_profile(home: str | Path, run_id: str) -> dict[str, Any] | None:
    safe = identifier(str(run_id).strip())
    p = Path(home) / "vyrola" / "profiles" / f"{safe}.json"
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
