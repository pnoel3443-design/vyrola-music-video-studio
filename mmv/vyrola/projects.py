"""Magic Project — automatic save, project library, history (undo/redo), resume.

Every Magic Create / Studio Pro session is a project record that survives
restarts, accidental closes and mode switches. History keeps bounded
snapshots of the storyboard state so the user can undo/redo scene edits
without losing already-generated scenes.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from mmv.storage import identifier, write_json

HISTORY_LIMIT = 30

# Fields a project record may carry (all optional except identity).
PROJECT_STEPS = ("configuration", "storyboard", "video")
STEP_ALIASES = {"config": "configuration"}


def _project_dir(home: Path) -> Path:
    directory = Path(home) / "vyrola" / "projects"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _safe_id(project_id: str) -> str:
    return identifier(str(project_id or "").strip())


def _history_dir(home: Path, project_id: str) -> Path:
    directory = _project_dir(home) / f"{_safe_id(project_id)}.history"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, data)


class ProjectStore:
    """File-backed project library. No cloud, no account, no spend."""

    def __init__(self, home: str | Path):
        self.home = Path(home)

    # -- library ---------------------------------------------------------
    def list(self) -> list[dict]:
        items = []
        for path in sorted(_project_dir(self.home).glob("*.json")):
            record = _load(path)
            if record.get("id"):
                items.append({k: record.get(k) for k in
                              ("id", "title", "mode", "step", "song", "singer_id",
                               "scenario_id", "created_at", "updated_at")})
        items.sort(key=lambda item: item.get("updated_at") or 0, reverse=True)
        return items

    def get(self, project_id: str) -> dict:
        pid = _safe_id(project_id)
        record = _load(_project_dir(self.home) / f"{pid}.json")
        if not record:
            raise ValueError("Project not found")
        record["history"] = self.history_position(pid)
        return record

    def upsert(self, data: dict) -> dict:
        raw_id = str(data.get("id") or "").strip()
        if not raw_id:
            raise ValueError("A project needs an id")
        project_id = _safe_id(raw_id)
        payload = dict(data)
        push_history = bool(payload.pop("push_history", True))
        raw_step = payload.get("step")
        if raw_step:
            normalized = STEP_ALIASES.get(str(raw_step), str(raw_step))
            if normalized not in PROJECT_STEPS:
                raise ValueError(f"Unknown step {raw_step!r}")
            payload["step"] = normalized
        path = _project_dir(self.home) / f"{project_id}.json"
        record = _load(path)
        now = time.time()
        record.setdefault("created_at", now)
        record.update({k: v for k, v in payload.items() if v is not None})
        record["id"] = project_id
        record["updated_at"] = now
        _save(path, record)
        # auto-history snapshot of the storyboard state (skip duplicates / undo-redo saves)
        if push_history and payload.get("scenario"):
            self.push_history(project_id, payload["scenario"])
        record["history"] = self.history_position(project_id)
        return record

    def delete(self, project_id: str) -> dict:
        pid = _safe_id(project_id)
        path = _project_dir(self.home) / f"{pid}.json"
        if not path.is_file():
            raise ValueError("Project not found")
        path.unlink()
        history = _history_dir(self.home, pid)
        for snapshot in history.glob("*.json"):
            snapshot.unlink()
        if history.is_dir():
            history.rmdir()
        return {"deleted": pid}

    # -- history (undo / redo) -------------------------------------------
    def _cursor(self, directory: Path, numbers: list[int]) -> int:
        cursor = _load(directory / "_cursor.json").get("cursor")
        if cursor in numbers:
            return cursor
        return max(numbers) if numbers else 0

    def push_history(self, project_id: str, scenario: dict) -> dict:
        pid = _safe_id(project_id)
        directory = _history_dir(self.home, pid)
        snapshots = {int(s.stem.split("-")[0]): s for s in directory.glob("*.json") if s.stem[0].isdigit()}
        numbers = sorted(snapshots)
        cursor = self._cursor(directory, numbers)
        # Skip duplicate consecutive snapshot so metadata saves never burn history.
        if cursor in snapshots and _load(snapshots[cursor]).get("scenario") == scenario:
            return self.history_position(pid)
        # a new change invalidates the redo tail
        for number, snapshot in snapshots.items():
            if number > cursor:
                snapshot.unlink()
        new_number = cursor + 1
        _save(directory / f"{new_number:05d}-snapshot.json",
              {"at": time.time(), "scenario": scenario})
        _save(directory / "_cursor.json", {"cursor": new_number})
        # bound the buffer (oldest first)
        snapshots = sorted(directory.glob("[0-9]*.json"))
        while len(snapshots) > HISTORY_LIMIT:
            snapshots[0].unlink()
            snapshots = snapshots[1:]
        return self.history_position(pid)

    def history_position(self, project_id: str) -> dict:
        directory = _history_dir(self.home, project_id)
        numbers = sorted(int(s.stem.split("-")[0]) for s in directory.glob("[0-9]*.json"))
        if not numbers:
            return {"cursor": 0, "total": 0, "can_undo": False, "can_redo": False}
        cursor = self._cursor(directory, numbers)
        return {"cursor": cursor, "total": len(numbers),
                "can_undo": cursor > min(numbers),
                "can_redo": cursor < max(numbers)}

    def undo(self, project_id: str) -> dict:
        return self._step_history(project_id, -1)

    def redo(self, project_id: str) -> dict:
        return self._step_history(project_id, +1)

    def _step_history(self, project_id: str, direction: int) -> dict:
        pid = _safe_id(project_id)
        directory = _history_dir(self.home, pid)
        snapshots = {int(s.stem.split("-")[0]): s for s in directory.glob("[0-9]*.json")}
        if not snapshots:
            raise ValueError("No history for this project")
        numbers = sorted(snapshots)
        cursor = self._cursor(directory, numbers)
        target = cursor + direction
        if target not in snapshots:
            raise ValueError("Nothing to undo" if direction < 0 else "Nothing to redo")
        snapshot = _load(snapshots[target])
        record = _load(_project_dir(self.home) / f"{pid}.json")
        record["scenario"] = snapshot.get("scenario", {})
        record["updated_at"] = time.time()
        _save(_project_dir(self.home) / f"{pid}.json", record)
        _save(directory / "_cursor.json", {"cursor": target})
        return {"scenario": record["scenario"], "history": self.history_position(pid)}

    # -- resume ----------------------------------------------------------
    def resume(self, project_id: str) -> dict:
        """Full state needed to continue after an interruption or restart."""
        record = self.get(project_id)
        return {
            "project": record,
            "step": record.get("step", "configuration"),
            "mode": record.get("mode", "magic"),
            "scenario": record.get("scenario"),
            "song": record.get("song"),
            "singer_id": record.get("singer_id"),
        }
