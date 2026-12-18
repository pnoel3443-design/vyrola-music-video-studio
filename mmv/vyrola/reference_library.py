"""MAGIC CONTINUITY ULTRA — persistent visual reference library.

Stores reusable visual anchors per project (or globally) covering every
continuity dimension:
- ``character``, ``face``, ``clothes``
- ``animal``, ``vehicle``, ``product``, ``object``
- ``decor``, ``lighting``, ``palette``, ``motion``

Each reference is indexed in JSON under ``home/vyrola/references/index.json``
with SHA-256 deduplication, image dimensions, extracted dominant hex palette
(via Pillow), optional lock flag, and normalized thumbnail copy.
"""
from __future__ import annotations

import hashlib
import shutil
import time
from pathlib import Path
from typing import Any

from mmv.storage import identifier, read_json, write_json

REFERENCE_CATEGORIES = (
    "character",
    "face",
    "clothes",
    "animal",
    "vehicle",
    "product",
    "object",
    "decor",
    "lighting",
    "palette",
    "motion",
)

# Priority order when selecting anchor images for FLUX.2 Edit / reference conditioning.
CATEGORY_PRIORITY = {
    "product": 1,
    "face": 2,
    "character": 3,
    "vehicle": 4,
    "animal": 5,
    "clothes": 6,
    "object": 7,
    "decor": 8,
    "lighting": 9,
    "palette": 10,
    "motion": 11,
}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_palette_hex(image_path: str | Path, count: int = 5) -> list[str]:
    """Extract up to ``count`` dominant hex colors from an image using Pillow."""
    try:
        from PIL import Image
        with Image.open(image_path) as im:
            small = im.convert("RGB")
            small.thumbnail((128, 128))
            pal = small.quantize(colors=max(1, min(12, count)), method=Image.Quantize.MEDIANCUT)
            raw = pal.getpalette() or []
            counts = sorted(pal.getcolors() or [], reverse=True)
            out: list[str] = []
            for _, idx in counts[:count]:
                base = idx * 3
                if base + 2 < len(raw):
                    out.append(f"#{raw[base]:02x}{raw[base + 1]:02x}{raw[base + 2]:02x}")
            return out
    except Exception:                                         # noqa: BLE001
        return []


def _image_dimensions(image_path: Path) -> tuple[int, int]:
    try:
        from PIL import Image
        with Image.open(image_path) as im:
            return int(im.width), int(im.height)
    except Exception:                                         # noqa: BLE001
        return 0, 0


class ReferenceLibrary:
    """Persistent visual reference store anchored inside a Vyrola home directory."""

    def __init__(self, home: str | Path) -> None:
        self.root = Path(home) / "vyrola" / "references"
        self.assets_dir = self.root / "assets"
        self.index_path = self.root / "index.json"
        self.assets_dir.mkdir(parents=True, exist_ok=True)

    def _load(self) -> dict[str, dict[str, Any]]:
        data = read_json(self.index_path)
        return data if isinstance(data, dict) else {}

    def _save(self, items: dict[str, dict[str, Any]]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        write_json(self.index_path, items)

    def list(self, *, project_id: str | None = None, category: str | None = None,
             include_global: bool = True) -> list[dict[str, Any]]:
        items = list(self._load().values())
        if project_id is not None:
            pid = str(project_id).strip()
            allowed = {pid, "global"} if include_global else {pid}
            items = [it for it in items if str(it.get("project_id") or "global") in allowed]
        if category:
            cat = category.strip().lower()
            items = [it for it in items if it.get("category") == cat]
        items.sort(key=lambda it: (CATEGORY_PRIORITY.get(it.get("category", ""), 99), it.get("name", "").lower()))
        return items

    def get(self, ref_id: str) -> dict[str, Any] | None:
        return self._load().get(str(ref_id).strip())

    def upsert(
        self,
        *,
        name: str,
        category: str,
        project_id: str = "global",
        description: str = "",
        image_path: str | Path = "",
        copy_into_library: bool = True,
        locked: bool = True,
        tags: list[str] | None = None,
        palette_hex: list[str] | None = None,
        ref_id: str = "",
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        cat = (category or "object").strip().lower()
        if cat not in REFERENCE_CATEGORIES:
            raise ValueError(f"Unsupported reference category {cat!r}; expected one of {REFERENCE_CATEGORIES}")
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Reference name is required.")
        import re
        slug = re.sub(r"[^a-z0-9_-]+", "-", clean_name.lower()).strip("-")[:20] or "ref"
        pid = identifier(re.sub(r"[^a-z0-9_-]+", "-", project_id.lower()).strip("-")[:20] or "global") if project_id and project_id != "global" else "global"
        rid = identifier(ref_id) if ref_id else identifier(f"{pid[:16]}-{cat[:10]}-{slug}-{int(time.time() * 1000) % 1000000}")

        stored_path = ""
        sha = ""
        w, h = 0, 0
        pal = list(palette_hex or [])
        if image_path:
            src = Path(image_path).expanduser().resolve()
            if not src.is_file():
                raise FileNotFoundError(f"Reference image not found: {src}")
            sha = _sha256_file(src)
            if copy_into_library:
                ext = src.suffix.lower() if src.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") else ".png"
                dst = self.assets_dir / f"{sha[:20]}{ext}"
                if not dst.exists():
                    shutil.copy2(src, dst)
                stored_path = str(dst)
            else:
                stored_path = str(src)
            w, h = _image_dimensions(Path(stored_path))
            if not pal:
                pal = extract_palette_hex(stored_path, count=5)

        items = self._load()
        prev = items.get(rid) or {}
        entry = {
            "id": rid,
            "project_id": pid,
            "category": cat,
            "name": clean_name,
            "description": (description or "").strip(),
            "image_path": stored_path or prev.get("image_path", ""),
            "sha256": sha or prev.get("sha256", ""),
            "width": w or int(prev.get("width", 0)),
            "height": h or int(prev.get("height", 0)),
            "palette_hex": pal or list(prev.get("palette_hex") or []),
            "locked": bool(locked),
            "tags": sorted({str(t).strip().lower() for t in (tags or []) if str(t).strip()}),
            "meta": dict(meta or prev.get("meta") or {}),
            "created_at": float(prev.get("created_at") or time.time()),
            "updated_at": time.time(),
        }
        items[rid] = entry
        self._save(items)
        return entry

    def delete(self, ref_id: str) -> bool:
        items = self._load()
        rid = str(ref_id).strip()
        if rid not in items:
            return False
        items.pop(rid, None)
        self._save(items)
        return True

    def set_locked(self, ref_id: str, locked: bool) -> dict[str, Any] | None:
        """Lock or unlock a reference across its project without overwriting metadata."""
        items = self._load()
        rid = str(ref_id).strip()
        entry = items.get(rid)
        if not entry:
            return None
        entry["locked"] = bool(locked)
        items[rid] = entry
        self._save(items)
        return entry

    def build_continuity_packet(
        self,
        project_id: str,
        *,
        scene: dict[str, Any] | None = None,
        max_images: int = 3,
    ) -> dict[str, Any]:
        """Collect locked & scene-relevant reference images, prompt anchors and palette."""
        all_refs = self.list(project_id=project_id, include_global=True)
        explicit_ids = {str(x) for x in ((scene or {}).get("reference_ids") or [])}
        text_blob = " ".join(str((scene or {}).get(k) or "") for k in ("prompt", "characters", "decor", "action", "subject")).lower()

        selected: list[dict[str, Any]] = []
        for entry in all_refs:
            if entry["id"] in explicit_ids:
                selected.append(entry)
                continue
            if entry.get("locked") and entry.get("project_id") == (project_id or "global"):
                selected.append(entry)
                continue
            if entry["name"].lower() in text_blob or any(t in text_blob for t in entry.get("tags") or []):
                selected.append(entry)

        # Deduplicate while preserving priority order
        seen: set[str] = set()
        ordered: list[dict[str, Any]] = []
        for e in sorted(selected, key=lambda it: (CATEGORY_PRIORITY.get(it["category"], 99), it["id"])):
            if e["id"] not in seen:
                seen.add(e["id"])
                ordered.append(e)

        images: list[str] = []
        for e in ordered:
            p = e.get("image_path") or ""
            if p and Path(p).is_file() and p not in images:
                images.append(p)
            if len(images) >= max(1, max_images):
                break

        anchors: list[str] = []
        palette: list[str] = []
        for e in ordered:
            if e.get("description"):
                anchors.append(f"[{e['category']}: {e['name']}] {e['description']}")
            for hx in e.get("palette_hex") or []:
                if hx not in palette:
                    palette.append(hx)

        return {
            "project_id": project_id,
            "entries": ordered,
            "reference_images": images,
            "prompt_anchors": anchors,
            "palette_hex": palette[:8],
            "anchor_text": " ; ".join(anchors[:6]),
            "requires_edit_mode": len(images) > 0,
        }
