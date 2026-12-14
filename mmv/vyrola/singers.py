"""Permanent virtual-singer library.

Each singer is a persistent record on disk (``<home>/singers/<id>/singer.json``)
with reference images alongside. A singer carries a stable visual identity
(appearance + identity anchors) that the scenario generator embeds in every scene
prompt so the face and look stay consistent from shot to shot, plus a voice
profile used for lip-sync and casting metadata.

The library is plain JSON + image files: it survives restarts, is easy to back up,
and stays compatible with the existing actor (OAP) system — a singer can expose
an actor-style prompt block without touching the protected engine code.
"""
from __future__ import annotations

import time
from pathlib import Path

from ..storage import identifier, read_json, write_json

GENDERS = ("feminine", "masculine", "neutral")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")
MAX_REFERENCES = 9


def _now() -> float:
    return round(time.time(), 3)


def _singer_dir(home: Path, singer_id: str) -> Path:
    return Path(home) / "singers" / identifier(singer_id)


def _validate(data: dict, *, partial: bool = False) -> dict:
    out = {}
    if not partial or "name" in data:
        name = str(data.get("name", "")).strip()
        if not name or len(name) > 120:
            raise ValueError("Singer name is required (1–120 characters)")
        out["name"] = name
    if not partial or "gender" in data:
        gender = str(data.get("gender", "neutral"))
        if gender not in GENDERS:
            raise ValueError("Gender must be feminine, masculine or neutral")
        out["gender"] = gender
    if "voice" in data or not partial:
        voice = data.get("voice") or {}
        if not isinstance(voice, dict):
            raise ValueError("Voice profile must be an object")
        out["voice"] = {
            "timbre": str(voice.get("timbre", ""))[:200],
            "range": str(voice.get("range", ""))[:80],
            "language": str(voice.get("language", ""))[:40],
            "vibrato": str(voice.get("vibrato", ""))[:80],
        }
    if "appearance" in data or not partial:
        appearance = str(data.get("appearance", "")).strip()
        if not appearance or len(appearance) > 4000:
            raise ValueError("Visual appearance description is required (1–4000 characters)")
        out["appearance"] = appearance
    if "identity_notes" in data:
        out["identity_notes"] = str(data.get("identity_notes", ""))[:2000]
    if "style_affinity" in data:
        out["style_affinity"] = str(data.get("style_affinity", ""))[:500]
    return out


class SingerLibrary:
    """CRUD over the permanent singer library rooted at ``<home>/singers``."""

    def __init__(self, home: str | Path):
        self.home = Path(home)
        (self.home / "singers").mkdir(parents=True, exist_ok=True)

    # -- listing -----------------------------------------------------------
    def list(self) -> list[dict]:
        singers = []
        root = self.home / "singers"
        for directory in sorted(root.iterdir()) if root.is_dir() else []:
            data = read_json(directory / "singer.json")
            if data:
                singers.append(data)
        return singers

    def get(self, singer_id: str) -> dict:
        data = read_json(_singer_dir(self.home, singer_id) / "singer.json")
        if not data:
            raise ValueError("Singer not found")
        return data

    # -- write -------------------------------------------------------------
    def create(self, data: dict) -> dict:
        singer_id = identifier(str(data.get("id", "")))
        directory = _singer_dir(self.home, singer_id)
        if (directory / "singer.json").exists():
            raise ValueError("A singer with this ID already exists")
        record = {
            "id": singer_id,
            **_validate(data),
            "identity_notes": str(data.get("identity_notes", ""))[:2000],
            "style_affinity": str(data.get("style_affinity", ""))[:500],
            "references": [],
            "created_at": _now(),
            "updated_at": _now(),
        }
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "references").mkdir(exist_ok=True)
        write_json(directory / "singer.json", record)
        return record

    def update(self, singer_id: str, data: dict) -> dict:
        directory = _singer_dir(self.home, singer_id)
        record = self.get(singer_id)
        record.update(_validate(data, partial=True))
        record["updated_at"] = _now()
        write_json(directory / "singer.json", record)
        return record

    def delete(self, singer_id: str) -> None:
        directory = _singer_dir(self.home, singer_id)
        if not (directory / "singer.json").exists():
            raise ValueError("Singer not found")
        for path in sorted(directory.rglob("*"), reverse=True):
            if path.is_file() or path.is_symlink():
                path.unlink()
            elif path.is_dir():
                path.rmdir()
        directory.rmdir()

    # -- reference images (identity anchors) --------------------------------
    def add_reference_image(self, singer_id: str, filename: str, content: bytes) -> dict:
        record = self.get(singer_id)
        suffix = Path(filename).suffix.lower()
        if suffix not in IMAGE_SUFFIXES:
            raise ValueError("Reference image must be PNG, JPG or WebP")
        if len(record.get("references", [])) >= MAX_REFERENCES:
            raise ValueError(f"A singer keeps at most {MAX_REFERENCES} reference images")
        directory = _singer_dir(self.home, singer_id) / "references"
        directory.mkdir(exist_ok=True)
        stem = Path(filename).stem[:40] or "ref"
        target = directory / f"{stem}{suffix}"
        counter = 1
        while target.exists():
            target = directory / f"{stem}-{counter}{suffix}"
            counter += 1
        target.write_bytes(content)
        record.setdefault("references", []).append(target.name)
        record["updated_at"] = _now()
        write_json(_singer_dir(self.home, singer_id) / "singer.json", record)
        return record

    def remove_reference_image(self, singer_id: str, filename: str) -> dict:
        record = self.get(singer_id)
        if filename not in record.get("references", []):
            raise ValueError("Reference image not found")
        target = _singer_dir(self.home, singer_id) / "references" / Path(filename).name
        if target.is_file():
            target.unlink()
        record["references"] = [r for r in record["references"] if r != filename]
        record["updated_at"] = _now()
        write_json(_singer_dir(self.home, singer_id) / "singer.json", record)
        return record

    def reference_path(self, singer_id: str, filename: str) -> Path:
        record = self.get(singer_id)
        if filename not in record.get("references", []):
            raise ValueError("Reference image not found")
        target = _singer_dir(self.home, singer_id) / "references" / Path(filename).name
        if not target.is_file():
            raise ValueError("Reference image file missing")
        return target

    # -- pipeline integration ----------------------------------------------
    @staticmethod
    def identity_prompt_block(record: dict) -> str:
        """Consistent identity block embedded in every scene prompt (face/look preservation)."""
        lines = [f"SINGER IDENTITY (keep identical in every shot): {record['name']}."]
        lines.append(f"Appearance: {record['appearance']}")
        if record.get("identity_notes"):
            lines.append(f"Identity anchors: {record['identity_notes']}")
        if record.get("voice", {}).get("timbre") or record.get("voice", {}).get("range"):
            voice = record["voice"]
            voice_bits = " · ".join(v for v in (voice.get("timbre"), voice.get("range")) if v)
            lines.append(f"Voice profile (for lip-sync character): {voice_bits}")
        lines.append("Wardrobe, hairstyle, face and age stay identical in every scene, exactly as described.")
        return "\n".join(lines)
