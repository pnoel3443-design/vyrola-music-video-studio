"""Magic Cache (§20) — content-addressed reuse of scenarios, prompts, voices & clips.

Stores lightweight JSON manifests and temporary file metadata under
``home/vyrola/cache/<kind>/``. Never touches user originals or finished exports.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

from mmv.storage import read_json, write_json

KINDS = ("scenario", "prompt", "voice", "image", "sequence", "model", "embedding", "metrics", "temp")


def cache_key(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:32]


class MagicCache:
    def __init__(self, home: str | Path):
        self.root = Path(home) / "vyrola" / "cache"

    def _dir(self, kind: str) -> Path:
        if kind not in KINDS:
            raise ValueError(f"Unknown cache kind {kind!r}")
        d = self.root / kind
        d.mkdir(parents=True, exist_ok=True)
        return d

    def get(self, kind: str, payload: Any, *, max_age_seconds: float | None = None) -> Any | None:
        key = payload if isinstance(payload, str) and len(payload) == 32 else cache_key(payload)
        path = self._dir(kind) / f"{key}.json"
        if not path.is_file():
            return None
        entry = read_json(path)
        if not isinstance(entry, dict):
            return None
        created = float(entry.get("created_at") or 0.0)
        if max_age_seconds is not None and (time.time() - created) > max_age_seconds:
            return None
        # If entry points to a cached file on disk, ensure it still exists.
        ref_file = entry.get("file_path")
        if ref_file and not Path(ref_file).is_file():
            return None
        return entry.get("value")

    def put(self, kind: str, payload: Any, value: Any, *, file_path: str = "") -> str:
        key = payload if isinstance(payload, str) and len(payload) == 32 else cache_key(payload)
        path = self._dir(kind) / f"{key}.json"
        write_json(path, {
            "key": key, "kind": kind, "created_at": time.time(),
            "file_path": file_path, "value": value,
        })
        return key

    def stats(self) -> dict:
        by_kind: dict[str, dict] = {}
        total_entries = 0
        total_bytes = 0
        for kind in KINDS:
            d = self.root / kind
            if not d.is_dir():
                by_kind[kind] = {"entries": 0, "bytes": 0}
                continue
            files = [p for p in d.iterdir() if p.is_file()]
            size = sum(p.stat().st_size for p in files)
            by_kind[kind] = {"entries": len(files), "bytes": size}
            total_entries += len(files)
            total_bytes += size
        return {"entries": total_entries, "bytes": total_bytes, "by_kind": by_kind}


def fastvideo_prompt_cache_stats(cache_dir: str | Path | None = None) -> dict:
    """Read-only inspection of FastVideo's persistent ``prompt_embeds`` directory."""
    from .video_engines.fastmetal_preencode import inspect_prompt_cache
    return inspect_prompt_cache(cache_dir)

    def purge(self, kind: str | None = None, *, max_age_seconds: float | None = None) -> dict:
        targets = (kind,) if kind else KINDS
        removed = 0
        freed = 0
        now = time.time()
        for k in targets:
            if k not in KINDS:
                raise ValueError(f"Unknown cache kind {k!r}")
            d = self.root / k
            if not d.is_dir():
                continue
            for p in list(d.iterdir()):
                if not p.is_file():
                    continue
                if max_age_seconds is not None and (now - p.stat().st_mtime) < max_age_seconds:
                    continue
                size = p.stat().st_size
                try:
                    p.unlink()
                    removed += 1
                    freed += size
                except OSError:
                    pass
        return {"removed": removed, "freed_bytes": freed}
