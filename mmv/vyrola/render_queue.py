"""Magic Queue — persistent per-scene generation queue with real sequential worker.

Features:
- Thread-safe JSON persistence under ``home/vyrola/queue/<project_id>.json``.
- Strictly sequential background worker (one scene at a time, ordered by
  descending ``priority`` then ascending ``scene_index``).
- Pause, resume, cancel (single scene or all), retry failed scenes only.
- Preserves already-``done`` scenes on failure, retry, pause, or restart.
- ``prune=True`` in ``sync_scenes`` drops deleted scenes so no phantom jobs linger.
- ``recover_interrupted`` resets stale ``running`` jobs back to ``pending`` after a crash.
- Real progress only (``done_count / total`` — never simulated percentages).
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable

from mmv.storage import identifier, read_json, write_json

STATES = ("pending", "running", "done", "failed", "cancelled")

_FILE_LOCK = threading.RLock()
_WORKERS: dict[str, dict] = {}


def _queue_path(home: Path, project_id: str) -> Path:
    pid = identifier(str(project_id).strip())
    directory = Path(home) / "vyrola" / "queue"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"{pid}.json"


def _worker_key(home: Path, project_id: str) -> str:
    return f"{Path(home).resolve()}::{identifier(str(project_id).strip())}"


class RenderQueue:
    def __init__(self, home: str | Path):
        self.home = Path(home)

    def _load(self, project_id: str) -> dict:
        pid = identifier(str(project_id).strip())
        with _FILE_LOCK:
            data = read_json(_queue_path(self.home, pid)) or {}
            data.setdefault("project_id", pid)
            data.setdefault("jobs", [])
            data.setdefault("paused", False)
            return data

    def _save(self, data: dict) -> dict:
        with _FILE_LOCK:
            data["updated_at"] = time.time()
            write_json(_queue_path(self.home, data["project_id"]), data)
            return data

    def sync_scenes(self, project_id: str, scenes: list[dict], *, prune: bool = True) -> dict:
        """Register one job per scene (idempotent: done jobs & outputs are kept)."""
        with _FILE_LOCK:
            data = self._load(project_id)
            existing = {int(job["scene_index"]): job for job in data["jobs"]}
            kept: dict[int, dict] = {}
            for scene in scenes:
                index = int(scene.get("index", 0))
                job = existing.get(index) or {
                    "scene_index": index, "state": "pending",
                    "priority": 0, "attempts": 0, "output": "", "error": "",
                }
                job["scene_number"] = scene.get("number", index + 1)
                if "priority" in scene:
                    job["priority"] = int(scene["priority"] or 0)
                if "payload" in scene and isinstance(scene["payload"], dict):
                    job["payload"] = dict(scene["payload"])
                else:
                    # Capture common render fields directly if provided.
                    payload = dict(job.get("payload") or {})
                    for key in ("image_file", "prompt", "title", "motion", "seconds",
                                "width", "height", "fps", "engine"):
                        if key in scene:
                            payload[key] = scene[key]
                    if payload:
                        job["payload"] = payload
                kept[index] = job
            if not prune:
                for idx, job in existing.items():
                    kept.setdefault(idx, job)
            data["jobs"] = [kept[key] for key in sorted(kept)]
            return self._save(data)

    def view(self, project_id: str) -> dict:
        data = self._load(project_id)
        jobs = data["jobs"]
        done = sum(1 for job in jobs if job["state"] == "done")
        running = sum(1 for job in jobs if job["state"] == "running")
        pending = sum(1 for job in jobs if job["state"] == "pending")
        failed = sum(1 for job in jobs if job["state"] == "failed")
        cancelled = sum(1 for job in jobs if job["state"] == "cancelled")
        return {
            **data,
            "total": len(jobs),
            "done_count": done,
            "running_count": running,
            "pending_count": pending,
            "failed_count": failed,
            "cancelled_count": cancelled,
            "worker_active": self.is_worker_running(project_id),
            "worker_running": self.is_worker_running(project_id),
            "progress": round(done / len(jobs), 3) if jobs else 0.0,
        }

    def next_pending(self, project_id: str) -> dict | None:
        data = self._load(project_id)
        if data.get("paused"):
            return None
        candidates = [j for j in data["jobs"] if j["state"] in ("pending", "running")]
        if not candidates:
            return None
        candidates.sort(key=lambda j: (-int(j.get("priority", 0)), int(j["scene_index"])))
        return candidates[0]

    def mark(self, project_id: str, scene_index: int, state: str, *,
             output: str = "", error: str = "") -> dict:
        if state not in STATES:
            raise ValueError(f"Unknown state {state!r}")
        with _FILE_LOCK:
            data = self._load(project_id)
            for job in data["jobs"]:
                if job["scene_index"] == scene_index:
                    job["state"] = state
                    job["attempts"] = job.get("attempts", 0) + (1 if state == "running" else 0)
                    if output:
                        job["output"] = output
                    job["error"] = error
                    job["updated_at"] = time.time()
                    break
            else:
                raise ValueError("Scene not registered in the queue")
            return self._save(data)

    def set_priority(self, project_id: str, scene_index: int, priority: int) -> dict:
        with _FILE_LOCK:
            data = self._load(project_id)
            for job in data["jobs"]:
                if job["scene_index"] == scene_index:
                    job["priority"] = int(priority)
                    return self._save(data)
            raise ValueError("Scene not registered in the queue")

    def retry_failed(self, project_id: str) -> dict:
        with _FILE_LOCK:
            data = self._load(project_id)
            for job in data["jobs"]:
                if job["state"] in ("failed", "cancelled"):
                    job["state"] = "pending"
                    job["error"] = ""
            return self._save(data)

    def recover_interrupted(self, project_id: str) -> dict:
        """Reset stale ``running`` jobs to ``pending`` after an unexpected restart."""
        if self.is_worker_running(project_id):
            return self._load(project_id)
        with _FILE_LOCK:
            data = self._load(project_id)
            for job in data["jobs"]:
                if job["state"] == "running":
                    job["state"] = "pending"
                    job["error"] = "Recovered after interruption"
            return self._save(data)

    def set_paused(self, project_id: str, paused: bool) -> dict:
        with _FILE_LOCK:
            data = self._load(project_id)
            data["paused"] = bool(paused)
            return self._save(data)

    def cancel(self, project_id: str, scene_index: int | None = None) -> dict:
        """Cancel one pending/running scene, or all unfinished scenes if scene_index is None."""
        with _FILE_LOCK:
            data = self._load(project_id)
            for job in data["jobs"]:
                if scene_index is not None and job["scene_index"] != scene_index:
                    continue
                if job["state"] in ("pending", "running"):
                    job["state"] = "cancelled"
                    job["error"] = "Cancelled by user"
            return self._save(data)

    def clear_done(self, project_id: str) -> dict:
        with _FILE_LOCK:
            data = self._load(project_id)
            data["jobs"] = [job for job in data["jobs"] if job["state"] != "done"]
            return self._save(data)

    # -- Real sequential background worker ------------------------------------
    def is_worker_running(self, project_id: str) -> bool:
        key = _worker_key(self.home, project_id)
        with _FILE_LOCK:
            info = _WORKERS.get(key)
            return bool(info and info["thread"].is_alive())

    def start_worker(self, project_id: str, runner: Callable[[dict], str | dict], *,
                     before_start: Callable[[list[dict]], object] | None = None,
                     title: str = "", mode: str = "auto",
                     sync_live: bool = True) -> bool:
        """Start a sequential daemon worker thread for ``project_id``.
        Returns False if a worker is already running for this project."""
        pid = identifier(str(project_id).strip())
        key = _worker_key(self.home, pid)
        self.recover_interrupted(pid)
        self.set_paused(pid, False)
        with _FILE_LOCK:
            existing = _WORKERS.get(key)
            if existing and existing["thread"].is_alive():
                return False
            stop_event = threading.Event()

            def _live():
                if not sync_live:
                    return None
                try:
                    from .live_production import LiveProductionStore
                    return LiveProductionStore(self.home)
                except Exception:                             # noqa: BLE001
                    return None

            def _loop() -> None:
                live = _live()
                snap0 = self._load(pid)
                total0 = len(snap0["jobs"])
                done0 = sum(1 for j in snap0["jobs"] if j["state"] == "done")
                if live is not None:
                    try:
                        live.start(pid, project_id=pid, title=title or pid, mode=mode,
                                   total_scenes=total0,
                                   stages={
                                       "storyboard": {"done": total0, "total": max(1, total0)},
                                       "images": {"done": 0, "total": 0},
                                       "videos": {"done": done0, "total": total0},
                                       "assembly": {"done": 0, "total": 1},
                                   })
                    except Exception:                         # noqa: BLE001
                        live = None
                if before_start is not None and not stop_event.is_set():
                    try:
                        pending_now = [j for j in self._load(pid)["jobs"] if j["state"] == "pending"]
                        if pending_now:
                            before_start(pending_now)
                    except Exception:                         # noqa: BLE001
                        pass
                try:
                    while not stop_event.is_set():
                        data = self._load(pid)
                        if data.get("paused"):
                            break
                        candidates = [j for j in data["jobs"] if j["state"] == "pending"]
                        if not candidates:
                            break
                        candidates.sort(key=lambda j: (-int(j.get("priority", 0)), int(j["scene_index"])))
                        job = candidates[0]
                        idx = int(job["scene_index"])
                        total = len(data["jobs"])
                        self.mark(pid, idx, "running")
                        pl = job.get("payload") or {}
                        eng_hint = str(pl.get("engine") or "auto")
                        if live is not None:
                            try:
                                live.update(pid, phase="videos",
                                            message=f"Scene {idx + 1}/{total}",
                                            engine=eng_hint,
                                            is_ai_video=eng_hint not in ("", "auto", "ffmpeg_motion", "ffmpeg"))
                            except Exception:                 # noqa: BLE001
                                pass
                        t0 = time.perf_counter()
                        try:
                            res = runner(dict(job))
                            elapsed = round(max(0.01, time.perf_counter() - t0), 3)
                            out = res.get("relative_output") or res.get("output") or "" if isinstance(res, dict) else str(res or "")
                            # Do not overwrite if user cancelled mid-flight
                            latest = self._load(pid)
                            cur = next((j for j in latest["jobs"] if j["scene_index"] == idx), None)
                            if cur and cur["state"] == "cancelled":
                                continue
                            self.mark(pid, idx, "done", output=str(out))
                            if live is not None:
                                try:
                                    after = self._load(pid)
                                    done_n = sum(1 for j in after["jobs"] if j["state"] == "done")
                                    prev = None
                                    if isinstance(res, dict) and res.get("preview_url"):
                                        prev = {
                                            "scene_id": f"sc-{idx + 1:03d}",
                                            "kind": "video",
                                            "path": str(out),
                                            "url": str(res["preview_url"]),
                                            "label": f"S{idx + 1}",
                                        }
                                    live.update(
                                        pid, phase="videos",
                                        completed_scenes=done_n,
                                        stage="videos", stage_done=done_n, stage_total=len(after["jobs"]),
                                        stage_sample_s=elapsed,
                                        engine=str(res.get("engine") or eng_hint) if isinstance(res, dict) else eng_hint,
                                        is_ai_video=bool(res.get("is_ai_video")) if isinstance(res, dict) else False,
                                        preview=prev,
                                    )
                                except Exception:             # noqa: BLE001
                                    pass
                        except Exception as exc:              # noqa: BLE001
                            self.mark(pid, idx, "failed", error=str(exc)[:400])
                            if live is not None:
                                try:
                                    live.update(pid, error=str(exc)[:300])
                                except Exception:             # noqa: BLE001
                                    pass
                finally:
                    if live is not None:
                        try:
                            fin = self._load(pid)
                            states = [j["state"] for j in fin["jobs"]]
                            if fin.get("paused"):
                                st = "paused"
                            elif stop_event.is_set() or (states and all(s == "cancelled" for s in states)):
                                st = "cancelled"
                            elif any(s == "failed" for s in states):
                                st = "partial_failed" if any(s == "done" for s in states) else "failed"
                            else:
                                st = "done"
                            live.update(pid, status=st,
                                        completed_scenes=sum(1 for s in states if s == "done"))
                        except Exception:                     # noqa: BLE001
                            pass
                    with _FILE_LOCK:
                        _WORKERS.pop(key, None)

            thread = threading.Thread(target=_loop, name=f"vyrola-queue-{pid}", daemon=True)
            _WORKERS[key] = {"thread": thread, "stop": stop_event}
            thread.start()
            return True

    def stop_worker(self, project_id: str, *, cancel_pending: bool = False) -> dict:
        pid = identifier(str(project_id).strip())
        key = _worker_key(self.home, pid)
        with _FILE_LOCK:
            info = _WORKERS.get(key)
            if info:
                info["stop"].set()
        if cancel_pending:
            self.cancel(pid)
            try:
                from .live_production import LiveProductionStore
                LiveProductionStore(self.home).update(pid, status="cancelled", message="Cancelled by user")
            except Exception:                                 # noqa: BLE001
                pass
        else:
            self.set_paused(pid, True)
            try:
                from .live_production import LiveProductionStore
                LiveProductionStore(self.home).update(pid, status="paused", message="Paused by user")
            except Exception:                                 # noqa: BLE001
                pass
        return self.view(pid)
