"""Magic Timeline (§16) — optional multi-track pro timeline with Undo/Redo.

Six tracks: ``video``, ``image``, ``music``, ``dialogue``, ``sfx``, ``subtitle``.
Supports move, cut/split, resize, transition, track/item lock, and Undo/Redo.
Compiles cleanly into a :func:`mmv.vyrola.montage.assemble` payload so beginners
keep the automatic flow while advanced editors can fine-tune timing.
"""
from __future__ import annotations

import copy
import time
import uuid
from pathlib import Path

from mmv.storage import identifier, read_json, write_json

TRACK_ORDER = ("video", "image", "music", "dialogue", "sfx", "subtitle")
TRACK_LABELS = {
    "video": {"en": "Video", "fr": "Vidéo"},
    "image": {"en": "Images", "fr": "Images"},
    "music": {"en": "Music", "fr": "Musique"},
    "dialogue": {"en": "Dialogue / Voice", "fr": "Dialogues / Voix"},
    "sfx": {"en": "SFX", "fr": "Effets sonores"},
    "subtitle": {"en": "Subtitles", "fr": "Sous-titres"},
}
MAX_HISTORY = 40


def _empty_timeline(project_id: str) -> dict:
    return {
        "project_id": project_id,
        "zoom": 1.0,
        "fps": 24,
        "tracks": [
            {"id": tid, "label_en": TRACK_LABELS[tid]["en"], "label_fr": TRACK_LABELS[tid]["fr"],
             "locked": False, "muted": False, "volume": 1.0, "items": []}
            for tid in TRACK_ORDER
        ],
        "history": [],
        "future": [],
        "updated_at": time.time(),
    }


def _snapshot(data: dict) -> list[dict]:
    return copy.deepcopy(data["tracks"])


class TimelineStore:
    def __init__(self, home: str | Path):
        self.root = Path(home) / "vyrola" / "timelines"
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, project_id: str) -> Path:
        return self.root / f"{identifier(str(project_id).strip())}.json"

    def load(self, project_id: str) -> dict:
        pid = identifier(str(project_id).strip())
        data = read_json(self._path(pid))
        if not isinstance(data, dict) or not data.get("tracks"):
            data = _empty_timeline(pid)
        data.setdefault("history", [])
        data.setdefault("future", [])
        return data

    def _save(self, data: dict) -> dict:
        data["updated_at"] = time.time()
        write_json(self._path(data["project_id"]), data)
        return self._public(data)

    def _public(self, data: dict) -> dict:
        return {
            "project_id": data["project_id"],
            "zoom": data.get("zoom", 1.0),
            "fps": data.get("fps", 24),
            "tracks": data["tracks"],
            "can_undo": len(data.get("history") or []) > 0,
            "can_redo": len(data.get("future") or []) > 0,
            "duration": self._total_duration(data),
            "updated_at": data.get("updated_at"),
        }

    def _total_duration(self, data: dict) -> float:
        end = 0.0
        for tr in data.get("tracks") or []:
            for it in tr.get("items") or []:
                end = max(end, float(it.get("start", 0.0)) + float(it.get("duration", 0.0)))
        return round(end, 3)

    def _push_history(self, data: dict) -> None:
        snap = _snapshot(data)
        hist = data.setdefault("history", [])
        if not hist or hist[-1] != snap:
            hist.append(snap)
            if len(hist) > MAX_HISTORY:
                del hist[:-MAX_HISTORY]
        data["future"] = []

    def _find_track(self, data: dict, track_id: str) -> dict:
        for tr in data["tracks"]:
            if tr["id"] == track_id:
                return tr
        raise ValueError(f"Unknown track: {track_id}")

    def _find_item(self, data: dict, item_id: str) -> tuple[dict, dict]:
        for tr in data["tracks"]:
            for it in tr["items"]:
                if it["id"] == item_id:
                    return tr, it
        raise ValueError(f"Timeline item not found: {item_id}")

    def get(self, project_id: str) -> dict:
        return self._public(self.load(project_id))

    def replace_tracks(self, project_id: str, tracks: list[dict], *, zoom: float | None = None) -> dict:
        data = self.load(project_id)
        self._push_history(data)
        data["tracks"] = tracks
        if zoom is not None:
            data["zoom"] = max(0.25, min(8.0, float(zoom)))
        return self._save(data)

    def add_item(self, project_id: str, track_id: str, item: dict) -> dict:
        data = self.load(project_id)
        tr = self._find_track(data, track_id)
        if tr.get("locked"):
            raise ValueError(f"Track '{track_id}' is locked")
        self._push_history(data)
        start = max(0.0, float(item.get("start", 0.0) or 0.0))
        duration = max(0.1, float(item.get("duration", 4.0) or 4.0))
        rec = {
            "id": str(item.get("id") or f"tl-{uuid.uuid4().hex[:8]}"),
            "kind": track_id,
            "start": round(start, 3),
            "duration": round(duration, 3),
            "source": str(item.get("source", "")),
            "label": str(item.get("label", track_id)).strip()[:80],
            "text": str(item.get("text", "")),
            "transition": str(item.get("transition", "none")),
            "transition_seconds": max(0.0, min(2.0, float(item.get("transition_seconds", 0.0) or 0.0))),
            "volume": max(0.0, min(2.0, float(item.get("volume", 1.0) or 1.0))),
            "locked": bool(item.get("locked", False)),
        }
        tr["items"].append(rec)
        tr["items"].sort(key=lambda x: x["start"])
        return self._save(data)

    def move_item(self, project_id: str, item_id: str, new_start: float, *,
                  target_track: str | None = None) -> dict:
        data = self.load(project_id)
        tr, it = self._find_item(data, item_id)
        if tr.get("locked") or it.get("locked"):
            raise ValueError("Item or track is locked")
        dest = self._find_track(data, target_track) if target_track else tr
        if dest.get("locked"):
            raise ValueError(f"Target track '{dest['id']}' is locked")
        self._push_history(data)
        it["start"] = round(max(0.0, float(new_start)), 3)
        if dest is not tr:
            tr["items"] = [x for x in tr["items"] if x["id"] != item_id]
            it["kind"] = dest["id"]
            dest["items"].append(it)
        dest["items"].sort(key=lambda x: x["start"])
        return self._save(data)

    def resize_item(self, project_id: str, item_id: str, new_duration: float) -> dict:
        data = self.load(project_id)
        tr, it = self._find_item(data, item_id)
        if tr.get("locked") or it.get("locked"):
            raise ValueError("Item or track is locked")
        self._push_history(data)
        it["duration"] = round(max(0.1, float(new_duration)), 3)
        return self._save(data)

    def cut_item(self, project_id: str, item_id: str, split_at: float) -> dict:
        data = self.load(project_id)
        tr, it = self._find_item(data, item_id)
        if tr.get("locked") or it.get("locked"):
            raise ValueError("Item or track is locked")
        start = float(it["start"])
        end = start + float(it["duration"])
        cut = float(split_at)
        if cut <= start + 0.1 or cut >= end - 0.1:
            raise ValueError("Cut point must lie strictly inside the clip")
        self._push_history(data)
        right = copy.deepcopy(it)
        right["id"] = f"tl-{uuid.uuid4().hex[:8]}"
        right["start"] = round(cut, 3)
        right["duration"] = round(end - cut, 3)
        right["label"] = f"{it.get('label', 'clip')} (2)"
        it["duration"] = round(cut - start, 3)
        tr["items"].append(right)
        tr["items"].sort(key=lambda x: x["start"])
        return self._save(data)

    def delete_item(self, project_id: str, item_id: str) -> dict:
        data = self.load(project_id)
        tr, it = self._find_item(data, item_id)
        if tr.get("locked") or it.get("locked"):
            raise ValueError("Item or track is locked")
        self._push_history(data)
        tr["items"] = [x for x in tr["items"] if x["id"] != item_id]
        return self._save(data)

    def set_transition(self, project_id: str, item_id: str, transition: str, seconds: float = 0.25) -> dict:
        if transition not in ("none", "fade"):
            raise ValueError("Transition must be 'none' or 'fade'")
        data = self.load(project_id)
        tr, it = self._find_item(data, item_id)
        if tr.get("locked") or it.get("locked"):
            raise ValueError("Item or track is locked")
        self._push_history(data)
        it["transition"] = transition
        it["transition_seconds"] = 0.0 if transition == "none" else max(0.05, min(2.0, float(seconds)))
        return self._save(data)

    def set_lock(self, project_id: str, *, track_id: str | None = None,
                 item_id: str | None = None, locked: bool = True) -> dict:
        data = self.load(project_id)
        if track_id:
            tr = self._find_track(data, track_id)
            tr["locked"] = bool(locked)
        elif item_id:
            _, it = self._find_item(data, item_id)
            it["locked"] = bool(locked)
        else:
            raise ValueError("Specify track_id or item_id")
        return self._save(data)

    def undo(self, project_id: str) -> dict:
        data = self.load(project_id)
        if not data["history"]:
            return self._public(data)
        data["future"].append(_snapshot(data))
        data["tracks"] = data["history"].pop()
        return self._save(data)

    def redo(self, project_id: str) -> dict:
        data = self.load(project_id)
        if not data["future"]:
            return self._public(data)
        data["history"].append(_snapshot(data))
        data["tracks"] = data["future"].pop()
        return self._save(data)

    def to_montage_payload(self, project_id: str) -> dict:
        """Compile timeline tracks into a ready-to-assemble montage request."""
        data = self.load(project_id)
        clips: list[str] = []
        audio_tracks: list[dict] = []
        subtitles: list[dict] = []
        transitions: list[float] = []
        for tr in data["tracks"]:
            if tr.get("muted"):
                continue
            tid = tr["id"]
            for it in sorted(tr["items"], key=lambda x: x["start"]):
                if tid == "video" and it.get("source"):
                    clips.append(it["source"])
                    if it.get("transition") == "fade" and it.get("transition_seconds", 0) > 0:
                        transitions.append(float(it["transition_seconds"]))
                elif tid in ("music", "dialogue", "sfx") and it.get("source"):
                    audio_tracks.append({
                        "path": it["source"],
                        "kind": "voice" if tid == "dialogue" else tid,
                        "volume": round(float(it.get("volume", 1.0)) * float(tr.get("volume", 1.0)), 3),
                        "start_seconds": float(it.get("start", 0.0)),
                    })
                elif tid == "subtitle" and (it.get("text") or it.get("label")):
                    subtitles.append({
                        "start": float(it.get("start", 0.0)),
                        "end": round(float(it.get("start", 0.0)) + float(it.get("duration", 2.0)), 3),
                        "text": str(it.get("text") or it.get("label")),
                    })
        return {
            "project_id": data["project_id"],
            "clips": clips,
            "audio_tracks": audio_tracks,
            "subtitles": subtitles,
            "transition_seconds": transitions[0] if transitions else 0.0,
        }
