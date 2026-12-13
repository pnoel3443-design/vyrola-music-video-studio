"""Magic Queue — persistent per-scene generation queue (Phase 4).

Sequential scene rendering with real states, pause/cancel hooks, resume after
interruption, retry of failed scenes only, and **finished scenes are never
lost** when a later scene fails. Everything persists as JSON under
``home/vyrola/queue`` so an accidental close loses nothing.
"""
from __future__ import annotations

import time
from pathlib import Path

from mmv.storage import read_json, write_json

STATES = ("pending", "running", "done", "failed", "cancelled")


def _queue_path(home: Path, project_id: str) -> Path:
    directory = Path(home) / "vyrola" / "queue"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"{project_id}.json"


class RenderQueue:
    def __init__(self, home: str | Path):
        self.home = Path(home)

    def _load(self, project_id: str) -> dict:
        data = read_json(_queue_path(self.home, project_id)) or {}
        data.setdefault("project_id", project_id)
        data.setdefault("jobs", [])
        data.setdefault("paused", False)
        return data

    def _save(self, data: dict) -> dict:
        data["updated_at"] = time.time()
        write_json(_queue_path(self.home, data["project_id"]), data)
        return data

    def sync_scenes(self, project_id: str, scenes: list[dict]) -> dict:
        """Register one job per scene (idempotent: done jobs are kept)."""
        data = self._load(project_id)
        jobs = {job["scene_index"]: job for job in data["jobs"]}
        for scene in scenes:
            index = int(scene.get("index", 0))
            job = jobs.get(index) or {"scene_index": index, "state": "pending",
                                      "attempts": 0, "output": "", "error": ""}
            job["scene_number"] = scene.get("number", index + 1)
            jobs[index] = job
        data["jobs"] = [jobs[key] for key in sorted(jobs)]
        return self._save(data)

    def view(self, project_id: str) -> dict:
        data = self._load(project_id)
        jobs = data["jobs"]
        done = sum(1 for job in jobs if job["state"] == "done")
        return {**data, "total": len(jobs), "done_count": done,
                "failed_count": sum(1 for job in jobs if job["state"] == "failed"),
                "progress": round(done / len(jobs), 3) if jobs else 0.0}

    def next_pending(self, project_id: str) -> dict | None:
        data = self._load(project_id)
        if data.get("paused"):
            return None
        for job in data["jobs"]:
            if job["state"] in ("pending", "running"):
                return job
        return None

    def mark(self, project_id: str, scene_index: int, state: str, *,
             output: str = "", error: str = "") -> dict:
        if state not in STATES:
            raise ValueError(f"Unknown state {state!r}")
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

    def retry_failed(self, project_id: str) -> dict:
        data = self._load(project_id)
        for job in data["jobs"]:
            if job["state"] in ("failed", "cancelled"):
                job["state"] = "pending"
                job["error"] = ""
        return self._save(data)

    def set_paused(self, project_id: str, paused: bool) -> dict:
        data = self._load(project_id)
        data["paused"] = bool(paused)
        return self._save(data)

    def clear_done(self, project_id: str) -> dict:
        data = self._load(project_id)
        data["jobs"] = [job for job in data["jobs"] if job["state"] != "done"]
        return self._save(data)
