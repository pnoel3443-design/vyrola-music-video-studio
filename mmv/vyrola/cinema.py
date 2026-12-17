"""Magic Cinema Factory (§17) — lazy-loaded long-form film & short-film store.

Structure: ``Film -> Chapters -> Sequences -> Scenes``.
Each scene is persisted as its own JSON file under
``home/vyrola/cinema/<film_id>/scenes/<scene_id>.json`` so even a feature-length
project with hundreds of scenes never loads every scene body into RAM at once.
Supports scene-by-scene validation, recurring characters, dialogues, credits,
and interruption-safe progressive resume.
"""
from __future__ import annotations

import time
import uuid
from pathlib import Path
from typing import Iterator

from mmv.storage import identifier, read_json, write_json

from . import safety

SCENE_STATES = ("draft", "validated", "rendered")


class CinemaStore:
    def __init__(self, home: str | Path):
        self.root = Path(home) / "vyrola" / "cinema"
        self.root.mkdir(parents=True, exist_ok=True)

    def _film_dir(self, film_id: str) -> Path:
        return self.root / identifier(str(film_id).strip())

    def _manifest_path(self, film_id: str) -> Path:
        return self._film_dir(film_id) / "manifest.json"

    def _scene_path(self, film_id: str, scene_id: str) -> Path:
        return self._film_dir(film_id) / "scenes" / f"{identifier(str(scene_id).strip())}.json"

    def list_films(self) -> list[dict]:
        """Return lightweight film headers only (never loads scene bodies)."""
        films: list[dict] = []
        if not self.root.is_dir():
            return films
        for entry in sorted(self.root.iterdir()):
            mf = read_json(entry / "manifest.json")
            if isinstance(mf, dict):
                index = mf.get("scene_index") or {}
                films.append({
                    "id": mf["id"], "title": mf.get("title", "Untitled"),
                    "chapters": len(mf.get("chapters") or []),
                    "scenes_total": len(index),
                    "scenes_validated": sum(1 for v in index.values() if v.get("state") in ("validated", "rendered")),
                    "scenes_rendered": sum(1 for v in index.values() if v.get("state") == "rendered"),
                    "updated_at": mf.get("updated_at"),
                })
        films.sort(key=lambda f: f.get("updated_at") or 0, reverse=True)
        return films

    def create_film(self, *, title: str, logline: str = "", credits: str = "",
                    character_ids: list[str] | None = None,
                    chapters: list[dict] | None = None) -> dict:
        check = safety.check_text(f"{title}\n{logline}\n{credits}", stage="request")
        if not check.allowed:
            raise ValueError(f"{check.message_fr} / {check.message_en}")
        fid = f"film-{uuid.uuid4().hex[:10]}"
        (self._film_dir(fid) / "scenes").mkdir(parents=True, exist_ok=True)
        manifest = {
            "id": fid,
            "title": (title or "Film VYROLA").strip(),
            "logline": (logline or "").strip(),
            "credits": (credits or "").strip(),
            "character_ids": list(character_ids or []),
            "chapters": chapters or [
                {"id": "ch-1", "title": "Chapitre 1", "sequences": [
                    {"id": "seq-1", "title": "Séquence 1", "scene_ids": []}
                ]}
            ],
            "scene_index": {},   # scene_id -> {state, title, chapter_id, sequence_id, output}
            "created_at": time.time(),
            "updated_at": time.time(),
        }
        write_json(self._manifest_path(fid), manifest)
        return manifest

    def get_manifest(self, film_id: str) -> dict:
        mf = read_json(self._manifest_path(film_id))
        if not isinstance(mf, dict):
            raise ValueError(f"Film not found: {film_id}")
        return mf

    def save_manifest(self, manifest: dict) -> dict:
        manifest["updated_at"] = time.time()
        write_json(self._manifest_path(manifest["id"]), manifest)
        return manifest

    def save_scene(self, film_id: str, scene: dict, *,
                   chapter_id: str = "ch-1", sequence_id: str = "seq-1") -> dict:
        """Persist ONE scene file lazily and update only the manifest's index."""
        mf = self.get_manifest(film_id)
        text_bits = [str(scene.get("title", "")), str(scene.get("prompt", "")),
                     str(scene.get("action", "")), str(scene.get("narration", ""))]
        for dlg in scene.get("dialogues") or []:
            text_bits.append(str(dlg.get("text", "")))
        check = safety.check_text("\n".join(text_bits), stage="prompt")
        if not check.allowed:
            raise ValueError(f"{check.message_fr} / {check.message_en}")

        raw_sid = str(scene.get("id") or "").strip()
        sid = identifier(raw_sid) if raw_sid else f"sc-{uuid.uuid4().hex[:8]}"
        state = str(scene.get("state", "draft"))
        if state not in SCENE_STATES:
            state = "draft"
        record = {
            **scene,
            "id": sid,
            "state": state,
            "updated_at": time.time(),
        }
        write_json(self._scene_path(film_id, sid), record)

        # Ensure scene_id is registered in the requested chapter/sequence.
        chapters = mf.setdefault("chapters", [])
        ch = next((c for c in chapters if c["id"] == chapter_id), None)
        if ch is None:
            ch = {"id": chapter_id, "title": chapter_id, "sequences": []}
            chapters.append(ch)
        seqs = ch.setdefault("sequences", [])
        seq = next((s for s in seqs if s["id"] == sequence_id), None)
        if seq is None:
            seq = {"id": sequence_id, "title": sequence_id, "scene_ids": []}
            seqs.append(seq)
        if sid not in seq["scene_ids"]:
            seq["scene_ids"].append(sid)

        mf.setdefault("scene_index", {})[sid] = {
            "state": state,
            "title": str(record.get("title", sid)),
            "chapter_id": chapter_id,
            "sequence_id": sequence_id,
            "duration": float(record.get("duration", 5.0) or 5.0),
            "output": str(record.get("output", "")),
        }
        self.save_manifest(mf)
        return record

    def get_scene(self, film_id: str, scene_id: str) -> dict:
        data = read_json(self._scene_path(film_id, scene_id))
        if not isinstance(data, dict):
            raise ValueError(f"Scene not found: {scene_id}")
        return data

    def set_scene_state(self, film_id: str, scene_id: str, state: str, *, output: str = "") -> dict:
        if state not in SCENE_STATES:
            raise ValueError(f"State must be one of {SCENE_STATES}")
        mf = self.get_manifest(film_id)
        sc = self.get_scene(film_id, scene_id)
        sc["state"] = state
        if output:
            sc["output"] = output
        sc["updated_at"] = time.time()
        write_json(self._scene_path(film_id, scene_id), sc)
        idx = mf.setdefault("scene_index", {}).get(sc["id"], {})
        idx["state"] = state
        if output:
            idx["output"] = output
        mf["scene_index"][sc["id"]] = idx
        self.save_manifest(mf)
        return sc

    def ordered_scene_ids(self, film_id: str) -> list[str]:
        mf = self.get_manifest(film_id)
        ids: list[str] = []
        for ch in mf.get("chapters") or []:
            for seq in ch.get("sequences") or []:
                ids.extend(seq.get("scene_ids") or [])
        return ids

    def iter_scenes(self, film_id: str) -> Iterator[dict]:
        """Lazy generator yielding one scene at a time (constant memory)."""
        for sid in self.ordered_scene_ids(film_id):
            p = self._scene_path(film_id, sid)
            if p.is_file():
                yield read_json(p)

    def resume_plan(self, film_id: str) -> dict:
        """Identify remaining draft/unrendered scenes without loading them into RAM."""
        mf = self.get_manifest(film_id)
        index = mf.get("scene_index") or {}
        ordered = self.ordered_scene_ids(film_id)
        rendered = [sid for sid in ordered if (index.get(sid) or {}).get("state") == "rendered"]
        validated_pending = [sid for sid in ordered if (index.get(sid) or {}).get("state") == "validated"]
        draft = [sid for sid in ordered if (index.get(sid) or {}).get("state", "draft") == "draft"]
        return {
            "film_id": mf["id"],
            "total": len(ordered),
            "rendered_count": len(rendered),
            "validated_pending_count": len(validated_pending),
            "draft_count": len(draft),
            "next_to_render": validated_pending + draft,
        }
