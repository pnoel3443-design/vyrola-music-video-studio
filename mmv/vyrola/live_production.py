"""MAGIC LIVE PRODUCTION — real-time production tracker, honest ETA & banner state.

Tracks active and recent multi-stage productions (storyboard/prompts, images,
videos, audio/voice, chapters, final assembly) persisted under
``home/vyrola/live/<job_id>.json`` so progress survives refreshes and drives:

1. The permanent red banner displayed beneath the main header on every page
   while a creation is running:
   ``CRÉATION EN COURS — VOIR MA VIDÉO ET SA PROGRESSION``
2. The live production drawer/panel (stage progress bars, elapsed time,
   **ETA only when reliable**, completed scenes count, progressive preview
   thumbnails/clips, cancel, resume, and per-scene regeneration trigger).

**ETA honesty rule:** ETA is returned as ``None`` (and ``eta_reliable=False``)
unless at least 2 comparable samples have completed in the active stage, the
cold-start outlier isn't dominating, and the sample standard deviation is not
wildly erratic (CV <= 1.2). Never display invented or misleading countdowns.
"""
from __future__ import annotations

import math
import statistics
import threading
import time
from pathlib import Path
from typing import Any

from mmv.storage import identifier, read_json, write_json

BANNER_TEXT_FR = "CRÉATION EN COURS — VOIR MA VIDÉO ET SA PROGRESSION"
BANNER_TEXT_EN = "CREATION IN PROGRESS — VIEW MY VIDEO AND ITS PROGRESS"

ACTIVE_STATES = ("queued", "running", "pausing")
TERMINAL_STATES = ("done", "failed", "partial_failed", "cancelled")

_LOCK = threading.RLock()


def compute_honest_eta(durations: list[float], remaining: int, *, min_samples: int = 2) -> tuple[float | None, bool, str]:
    """Return ``(eta_seconds, reliable, reason)`` — ``None`` whenever unreliable."""
    if remaining <= 0:
        return 0.0, True, "completed"
    clean = [float(d) for d in durations if isinstance(d, (int, float)) and math.isfinite(d) and d > 0.05]
    if len(clean) < min_samples:
        return None, False, f"insufficient_samples:{len(clean)}/{min_samples}"
    # Use recent median/trimmed mean if >= 3 samples to ignore cold-start warmups.
    window = clean[-8:]
    if len(window) >= 3:
        # Drop the single largest warmup outlier when evaluating steady-state rate.
        steady = sorted(window)[:-1]
    else:
        steady = window
    mean_v = statistics.fmean(steady)
    if mean_v <= 0.01:
        return None, False, "near_zero_mean"
    if len(steady) >= 2:
        sd = statistics.stdev(steady)
        if (sd / mean_v) > 1.2:
            return None, False, f"high_variance:cv={sd / mean_v:.2f}"
    med = statistics.median(steady)
    return round(med * remaining, 1), True, "steady_state_median"


def _live_dir(home: Path) -> Path:
    d = Path(home) / "vyrola" / "live"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _job_path(home: Path, job_id: str) -> Path:
    return _live_dir(home) / f"{identifier(job_id)}.json"


class LiveProductionStore:
    """Thread-safe persisted store for active & recent live productions."""

    def __init__(self, home: str | Path) -> None:
        self.home = Path(home)

    def start(
        self,
        job_id: str,
        *,
        project_id: str = "",
        title: str = "",
        mode: str = "auto",
        total_scenes: int = 0,
        stages: dict[str, dict[str, int]] | None = None,
        is_ai_video: bool = False,
        engine: str = "",
        prep_seconds: float = 0.0,
    ) -> dict[str, Any]:
        jid = identifier(str(job_id).strip())
        now = time.time()
        prep_s = max(0.0, float(prep_seconds or 0.0))
        entry: dict[str, Any] = {
            "job_id": jid,
            "project_id": project_id or jid,
            "title": (title or project_id or jid).strip(),
            "mode": mode,
            "engine": engine,
            "is_ai_video": bool(is_ai_video),
            "status": "running",
            "active": True,
            "phase": "storyboard",
            "message": "",
            "started_at": now - prep_s,
            "render_started_at": now,
            "prep_s": round(prep_s, 1),
            "updated_at": now,
            "finished_at": None,
            "total_scenes": max(0, int(total_scenes or 0)),
            "completed_scenes": 0,
            "stages": stages or {
                "storyboard": {"done": 0, "total": max(1, int(total_scenes or 0))},
                "images": {"done": 0, "total": int(total_scenes or 0)},
                "videos": {"done": 0, "total": int(total_scenes or 0)},
                "assembly": {"done": 0, "total": 1},
            },
            "stage_durations": {"images": [], "videos": [], "scenes": []},
            "previews": [],          # list of {"scene_id", "kind": "image"|"video", "path", "url", "label", "ts"}
            "final_output": "",
            "error": "",
        }
        with _LOCK:
            write_json(_job_path(self.home, jid), entry)
        return self._enrich(entry)

    def get(self, job_id: str) -> dict[str, Any] | None:
        with _LOCK:
            data = read_json(_job_path(self.home, job_id))
            return self._enrich(data) if isinstance(data, dict) else None

    def list_jobs(self, *, limit: int = 20) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        with _LOCK:
            for p in _live_dir(self.home).glob("*.json"):
                data = read_json(p)
                if isinstance(data, dict) and data.get("job_id"):
                    out.append(self._enrich(data))
        out.sort(key=lambda j: (0 if j.get("active") else 1, -float(j.get("updated_at") or 0.0)))
        return out[: max(1, limit)]

    def update(
        self,
        job_id: str,
        *,
        status: str | None = None,
        phase: str | None = None,
        message: str | None = None,
        completed_scenes: int | None = None,
        stage: str | None = None,
        stage_done: int | None = None,
        stage_total: int | None = None,
        stage_sample_s: float | None = None,
        preview: dict[str, Any] | None = None,
        final_output: str | None = None,
        error: str | None = None,
        engine: str | None = None,
        is_ai_video: bool | None = None,
        profile_run_id: str | None = None,
        stage_summary: dict[str, Any] | None = None,
        outputs_verified: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        jid = identifier(str(job_id).strip())
        with _LOCK:
            entry = read_json(_job_path(self.home, jid))
            if not isinstance(entry, dict):
                entry = self.start(jid)
            now = time.time()
            if status is not None:
                entry["status"] = status
                entry["active"] = status in ACTIVE_STATES
                if status in TERMINAL_STATES:
                    entry["finished_at"] = now
            if phase is not None:
                entry["phase"] = phase
            if message is not None:
                entry["message"] = message
            if completed_scenes is not None:
                entry["completed_scenes"] = max(0, int(completed_scenes))
            if engine is not None:
                entry["engine"] = engine
            if is_ai_video is not None:
                entry["is_ai_video"] = bool(is_ai_video)
            if stage is not None:
                bucket = entry.setdefault("stages", {}).setdefault(stage, {"done": 0, "total": 0})
                if stage_done is not None:
                    bucket["done"] = max(0, int(stage_done))
                if stage_total is not None:
                    bucket["total"] = max(0, int(stage_total))
                if stage_sample_s is not None and stage_sample_s > 0:
                    entry.setdefault("stage_durations", {}).setdefault(stage, []).append(round(float(stage_sample_s), 3))
            if preview is not None and (preview.get("path") or preview.get("url")):
                previews = entry.setdefault("previews", [])
                sid = str(preview.get("scene_id") or "")
                kind = str(preview.get("kind") or "image")
                # Replace prior preview for same scene+kind so list stays concise
                previews = [p for p in previews if not (sid and p.get("scene_id") == sid and p.get("kind") == kind)]
                previews.append({**preview, "ts": now})
                entry["previews"] = previews[-200:]
            if final_output is not None:
                entry["final_output"] = str(final_output)
            if error is not None:
                entry["error"] = str(error)
            if profile_run_id is not None:
                entry["profile_run_id"] = str(profile_run_id)
            if stage_summary is not None:
                entry["stage_summary"] = dict(stage_summary)
            if outputs_verified is not None:
                entry["outputs_verified"] = dict(outputs_verified)
            entry["updated_at"] = now
            write_json(_job_path(self.home, jid), entry)
            return self._enrich(entry)

    def sync_from_dag(
        self,
        job_id: str,
        dag_summary: dict[str, Any],
        *,
        title: str = "",
        sample_stage: str | None = None,
        sample_s: float | None = None,
        preview: dict[str, Any] | None = None,
        engine: str | None = None,
        is_ai_video: bool | None = None,
    ) -> dict[str, Any]:
        """Mirror a ``ParallelRenderEngine`` summary snapshot into live state."""
        by = dag_summary.get("by_stage") or {}
        st_map = {
            "running": "running", "pending": "queued", "done": "done",
            "failed": "failed", "partial_failed": "partial_failed", "cancelled": "cancelled",
        }
        status = st_map.get(str(dag_summary.get("status") or ""), "running")
        sb = by.get("prompt") or {"done": 0, "total": 0}
        im = by.get("image") or {"done": 0, "total": 0}
        vd = by.get("video") or {"done": 0, "total": 0}
        asm = by.get("assemble") or {"done": 0, "total": 0}
        if asm.get("running") or asm.get("done"):
            phase = "assembly"
        elif vd.get("running") or vd.get("done"):
            phase = "videos"
        elif im.get("running") or im.get("done"):
            phase = "images"
        else:
            phase = "storyboard"
        jid = identifier(str(job_id).strip())
        with _LOCK:
            entry = read_json(_job_path(self.home, jid))
            if not isinstance(entry, dict):
                entry = self.start(jid, project_id=dag_summary.get("project_id") or jid,
                                   title=title, mode=dag_summary.get("mode") or "auto",
                                   total_scenes=int(dag_summary.get("scene_count") or 0))
            entry["status"] = status
            entry["active"] = status in ACTIVE_STATES
            entry["phase"] = phase
            entry["total_scenes"] = int(dag_summary.get("scene_count") or entry.get("total_scenes") or 0)
            entry["completed_scenes"] = int(vd.get("done") or im.get("done") or 0)
            entry["stages"] = {
                "storyboard": {"done": int(sb.get("done", 0)), "total": int(sb.get("total", 0))},
                "images": {"done": int(im.get("done", 0)), "total": int(im.get("total", 0))},
                "videos": {"done": int(vd.get("done", 0)), "total": int(vd.get("total", 0))},
                "assembly": {"done": int(asm.get("done", 0)), "total": int(asm.get("total", 0))},
            }
            if engine is not None:
                entry["engine"] = engine
            if is_ai_video is not None:
                entry["is_ai_video"] = bool(is_ai_video)
            if sample_stage and sample_s is not None and sample_s > 0:
                entry.setdefault("stage_durations", {}).setdefault(sample_stage, []).append(round(float(sample_s), 3))
            if preview is not None and (preview.get("path") or preview.get("url")):
                previews = entry.setdefault("previews", [])
                sid = str(preview.get("scene_id") or "")
                kind = str(preview.get("kind") or "image")
                previews = [p for p in previews if not (sid and p.get("scene_id") == sid and p.get("kind") == kind)]
                previews.append({**preview, "ts": time.time()})
                entry["previews"] = previews[-200:]
            if dag_summary.get("final_output"):
                entry["final_output"] = str(dag_summary["final_output"])
            if status in TERMINAL_STATES and not entry.get("finished_at"):
                entry["finished_at"] = time.time()
            entry["updated_at"] = time.time()
            write_json(_job_path(self.home, jid), entry)
            return self._enrich(entry)

    def active_summary(self) -> dict[str, Any]:
        """Return banner + active production snapshot, merging FastMetal/legacy queue too."""
        jobs = self.list_jobs(limit=10)
        active_job = next((j for j in jobs if j.get("active")), None)
        if active_job:
            return {
                "active": True,
                "banner_fr": BANNER_TEXT_FR,
                "banner_en": BANNER_TEXT_EN,
                "job": active_job,
                "recent": jobs[:5],
            }
        # Also detect an active FastMetal job or legacy render queue job so the banner ALWAYS shows!
        try:
            from .video_engines import active_engine_progress
            eng = active_engine_progress()
            if eng and eng.get("active"):
                return {
                    "active": True,
                    "banner_fr": BANNER_TEXT_FR,
                    "banner_en": BANNER_TEXT_EN,
                    "job": {
                        "job_id": eng.get("job_id") or "engine-active",
                        "project_id": eng.get("job_id") or "",
                        "title": f"{eng.get('engine', 'engine')} ({eng.get('model_key', '')})".strip(),
                        "status": "running",
                        "active": True,
                        "phase": eng.get("phase") or "videos",
                        "elapsed_s": float(eng.get("elapsed_sec") or 0.0),
                        "eta_s": None,
                        "eta_reliable": False,
                        "eta_reason": "single_engine_run",
                        "progress": (float(eng["pct"]) / 100.0) if isinstance(eng.get("pct"), (int, float)) else None,
                        "engine": eng.get("engine") or "",
                        "is_ai_video": eng.get("engine") not in ("", "ffmpeg_motion"),
                        "total_scenes": 1,
                        "completed_scenes": 0,
                        "previews": [],
                    },
                    "recent": jobs[:5],
                }
        except Exception:                                     # noqa: BLE001
            pass
        return {
            "active": False,
            "banner_fr": BANNER_TEXT_FR,
            "banner_en": BANNER_TEXT_EN,
            "job": None,
            "recent": jobs[:5],
        }

    def _enrich(self, entry: dict[str, Any]) -> dict[str, Any]:
        out = dict(entry)
        started = float(out.get("started_at") or time.time())
        end_t = float(out.get("finished_at") or time.time())
        out["elapsed_s"] = round(max(0.0, end_t - started), 1)
        prep_s = round(max(0.0, float(out.get("prep_s") or 0.0)), 1)
        out["prep_s"] = prep_s
        r_start = float(out.get("render_started_at") or (started + prep_s))
        out["render_s"] = round(max(0.0, end_t - r_start), 1)
        stages = out.get("stages") or {}
        tot = sum(int(v.get("total") or 0) for v in stages.values())
        done = sum(int(v.get("done") or 0) for v in stages.values())
        out["progress"] = round(done / tot, 4) if tot > 0 else (1.0 if out.get("status") == "done" else 0.0)
        phase = str(out.get("phase") or "images")
        ph_bucket = stages.get(phase) or {}
        rem = max(0, int(ph_bucket.get("total") or 0) - int(ph_bucket.get("done") or 0))
        durs = (out.get("stage_durations") or {}).get(phase) or []
        eta_s, reliable, reason = compute_honest_eta(durs, rem)
        out["eta_s"] = eta_s if out.get("active") else None
        out["eta_reliable"] = bool(reliable and out.get("active"))
        out["eta_reason"] = reason
        return out
