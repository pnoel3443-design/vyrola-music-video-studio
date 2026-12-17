"""Magic Characters & Recurring Sets (§11) — permanent continuity library.

Stores permanent characters (identity, clothing, expressions, accessories,
reference images, voice_id, optional link to existing virtual singers) and
recurring sets/decors under ``home/vyrola/characters.json`` and
``home/vyrola/sets.json``. Every entry is checked by Magic Safety.
"""
from __future__ import annotations

import time
import uuid
from pathlib import Path

from mmv.storage import identifier, read_json, write_json

from . import safety


class CharacterStore:
    def __init__(self, home: str | Path):
        self.home = Path(home)
        self.char_path = self.home / "vyrola" / "characters.json"
        self.set_path = self.home / "vyrola" / "sets.json"

    def _read_list(self, path: Path) -> list[dict]:
        data = read_json(path)
        return list(data) if isinstance(data, list) else []

    def _write_list(self, path: Path, items: list[dict]) -> list[dict]:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_json(path, items)
        return items

    # -- Characters -----------------------------------------------------------
    def list_characters(self, *, include_singers: bool = True) -> list[dict]:
        items = self._read_list(self.char_path)
        if include_singers:
            try:
                from .singers import SingerLibrary
                existing_singer_ids = {c.get("singer_id") for c in items if c.get("singer_id")}
                for s in SingerLibrary(self.home).list():
                    sid = s.get("id", "")
                    if sid and sid not in existing_singer_ids:
                        items.append({
                            "id": f"singer-{sid}",
                            "singer_id": sid,
                            "source": "virtual_singer",
                            "name": s.get("name", "Chanteur"),
                            "role": "artist",
                            "identity": s.get("appearance", ""),
                            "clothing": s.get("identity_notes", ""),
                            "expressions": "",
                            "accessories": "",
                            "reference_images": [p for p in [s.get("portrait")] if p],
                            "voice_id": "",
                            "notes": "Imported from VYROLA Virtual Singers.",
                        })
            except Exception:                                 # noqa: BLE001
                pass
        return items

    def get_character(self, char_id: str) -> dict:
        cid = identifier(str(char_id).strip())
        for item in self.list_characters():
            if item.get("id") == cid:
                return item
        raise ValueError(f"Character not found: {cid}")

    def upsert_character(self, data: dict) -> dict:
        name = str(data.get("name", "")).strip()
        if not name:
            raise ValueError("Character name is required")
        identity = str(data.get("identity", "")).strip()
        clothing = str(data.get("clothing", "")).strip()
        expressions = str(data.get("expressions", "")).strip()
        accessories = str(data.get("accessories", "")).strip()
        notes = str(data.get("notes", "")).strip()
        check = safety.check_text("\n".join(x for x in (name, identity, clothing, expressions, accessories, notes) if x),
                                  stage="request")
        if not check.allowed:
            raise ValueError(f"{check.message_fr} / {check.message_en}")

        raw_id = str(data.get("id") or "").strip()
        cid = identifier(raw_id) if raw_id else f"chr-{uuid.uuid4().hex[:10]}"
        record = {
            "id": cid,
            "source": "character",
            "name": name,
            "role": str(data.get("role", "lead")).strip() or "lead",
            "identity": identity,
            "clothing": clothing,
            "expressions": expressions,
            "accessories": accessories,
            "reference_images": [str(x).strip() for x in (data.get("reference_images") or []) if str(x).strip()][:12],
            "voice_id": str(data.get("voice_id", "")).strip(),
            "singer_id": str(data.get("singer_id", "")).strip(),
            "notes": notes,
            "updated_at": time.time(),
        }
        items = self._read_list(self.char_path)
        items = [it for it in items if it.get("id") != cid]
        items.append(record)
        self._write_list(self.char_path, items)
        return record

    def delete_character(self, char_id: str) -> dict:
        cid = identifier(str(char_id).strip())
        items = self._read_list(self.char_path)
        new_items = [it for it in items if it.get("id") != cid]
        if len(new_items) == len(items):
            raise ValueError(f"Character not found: {cid}")
        self._write_list(self.char_path, new_items)
        return {"deleted": cid}

    # -- Recurring Sets / Decors ----------------------------------------------
    def list_sets(self) -> list[dict]:
        return self._read_list(self.set_path)

    def upsert_set(self, data: dict) -> dict:
        name = str(data.get("name", "")).strip()
        if not name:
            raise ValueError("Set/decor name is required")
        location = str(data.get("location", "")).strip()
        lighting = str(data.get("lighting", "")).strip()
        palette = str(data.get("palette", "")).strip()
        props = str(data.get("props", "")).strip()
        check = safety.check_text("\n".join(x for x in (name, location, lighting, palette, props) if x),
                                  stage="request")
        if not check.allowed:
            raise ValueError(f"{check.message_fr} / {check.message_en}")
        raw_id = str(data.get("id") or "").strip()
        sid = identifier(raw_id) if raw_id else f"set-{uuid.uuid4().hex[:10]}"
        record = {
            "id": sid, "name": name, "location": location,
            "lighting": lighting, "palette": palette, "props": props,
            "reference_images": [str(x).strip() for x in (data.get("reference_images") or []) if str(x).strip()][:12],
            "updated_at": time.time(),
        }
        items = [it for it in self._read_list(self.set_path) if it.get("id") != sid]
        items.append(record)
        self._write_list(self.set_path, items)
        return record

    def delete_set(self, set_id: str) -> dict:
        sid = identifier(str(set_id).strip())
        items = self._read_list(self.set_path)
        new_items = [it for it in items if it.get("id") != sid]
        if len(new_items) == len(items):
            raise ValueError(f"Set not found: {sid}")
        self._write_list(self.set_path, new_items)
        return {"deleted": sid}


def prompt_block(character: dict) -> str:
    """Build a crisp textual continuity anchor for a permanent character."""
    parts = [character.get("name", "").strip()]
    for key, label in (("identity", ""), ("clothing", "wearing"),
                       ("accessories", "with"), ("expressions", "expression:")):
        val = str(character.get(key, "")).strip()
        if val:
            parts.append(f"{label} {val}".strip())
    return ", ".join(p for p in parts if p)


def set_prompt_block(decor_set: dict) -> str:
    parts = [decor_set.get("name", "").strip()]
    for key in ("location", "lighting", "palette", "props"):
        val = str(decor_set.get(key, "")).strip()
        if val:
            parts.append(val)
    return ", ".join(p for p in parts if p)
