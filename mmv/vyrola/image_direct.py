"""Magic Image Direct — personal image library (Phase 4).

Import JPG / JPEG / PNG / WEBP originals (drag-and-drop or multi-upload), keep
the original file untouched, build fast thumbnails, assign an image to a
storyboard scene, reuse characters. Never regenerates an image the user is
already happy with: the imported original IS the source of truth for rendering.
"""
from __future__ import annotations

import io
import re
import time
from pathlib import Path

MAX_IMAGES = 200
ACCEPTED = {".jpg", ".jpeg", ".png", ".webp"}


def _library_dir(home: Path) -> Path:
    directory = Path(home) / "vyrola" / "images"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "thumbs").mkdir(exist_ok=True)
    return directory


def _safe_name(filename: str) -> str:
    name = Path(str(filename or "image").replace("\\", "/")).name
    stem = re.sub(r"[^a-zA-Z0-9._-]+", "_", Path(name).stem).strip("._-")[:48] or "image"
    suffix = Path(name).suffix.lower()
    if suffix not in ACCEPTED:
        raise ValueError("Unsupported image format — use JPG, JPEG, PNG or WEBP.")
    return f"{stem}-{int(time.time() * 1000) % 10_000_000}{suffix}"


def add_image(home: Path, filename: str, content: bytes) -> dict:
    """Store one original image + a small thumbnail. The original is preserved."""
    if not content:
        raise ValueError("Empty image file")
    directory = _library_dir(home)
    existing = sorted(directory.glob("*.jp*g")) + sorted(directory.glob("*.png")) + sorted(directory.glob("*.webp"))
    if len(existing) >= MAX_IMAGES:
        raise ValueError(f"The image library keeps at most {MAX_IMAGES} images")
    name = _safe_name(filename)
    target = directory / name
    target.write_bytes(content)
    # real thumbnail via Pillow (installed with the studio)
    width = height = 0
    try:
        from PIL import Image

        with Image.open(io.BytesIO(content)) as image:
            width, height = image.size
            image.thumbnail((320, 320))
            thumb_format = "PNG" if image.mode in ("RGBA", "LA", "P") else "JPEG"
            thumb_name = f"{Path(name).stem}.jpg" if thumb_format == "JPEG" else f"{Path(name).stem}.png"
            image.save(directory / "thumbs" / thumb_name, thumb_format, quality=82)
    except Exception:                                          # noqa: BLE001 — keep the original anyway
        thumb_name = ""
    return {"id": Path(name).stem, "file": name, "thumbnail": f"thumbs/{thumb_name}" if thumb_name else "",
            "width": width, "height": height, "added_at": time.time()}


def list_images(home: Path) -> list[dict]:
    directory = _library_dir(home)
    items = []
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() in ACCEPTED and path.is_file():
            thumb = directory / "thumbs" / f"{path.stem}.jpg"
            thumb_png = directory / "thumbs" / f"{path.stem}.png"
            items.append({"id": path.stem, "file": path.name,
                          "thumbnail": f"thumbs/{thumb.name}" if thumb.is_file()
                          else (f"thumbs/{thumb_png.name}" if thumb_png.is_file() else ""),
                          "bytes": path.stat().st_size, "added_at": path.stat().st_mtime})
    items.sort(key=lambda item: item["added_at"], reverse=True)
    return items


def image_path(home: Path, filename: str) -> Path:
    from mmv.storage import inside

    clean = str(filename or "").strip()
    if not clean:
        raise ValueError("Image filename is required")
    return inside(_library_dir(home), clean)


def resolve_image(home: Path, ref: str) -> Path:
    """Resolve an image either by exact filename or by its stem id."""
    clean = str(ref or "").strip()
    if not clean:
        raise ValueError("Image filename is required")
    direct = image_path(home, clean)
    if direct.is_file():
        return direct
    lib = _library_dir(home)
    for ext in sorted(ACCEPTED):
        candidate = lib / f"{clean}{ext}"
        if candidate.is_file() and candidate.resolve().parent == lib.resolve():
            return candidate
    raise ValueError("Image not found")


def delete_image(home: Path, filename: str) -> dict:
    path = image_path(home, filename)
    if not path.is_file():
        raise ValueError("Image not found")
    path.unlink()
    for thumb in (_library_dir(home) / "thumbs").glob(f"{path.stem}.*"):
        thumb.unlink()
    return {"deleted": filename}
