#!/usr/bin/env python
"""WanGP bridge — runs INSIDE the WanGP Python environment (never inside VYROLA).

Speaks JSON on stdout: {"action": ..., ...} -> {"ok": bool, ...}. Uses WanGP's
own ``shared.api`` (documented entry points) so VYROLA keeps zero heavy
dependencies and WanGP keeps its own memory management.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


def _emit(obj: dict) -> None:
    print("VYROLA_JSON:" + json.dumps(obj), flush=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--payload", required=True)
    args = parser.parse_args()
    payload = json.loads(args.payload)
    root = Path(args.root)
    sys.path.insert(0, str(root))
    try:
        from shared import api as wangp                       # WanGP's documented API
    except Exception as exc:                                  # noqa: BLE001
        _emit({"ok": False, "error": f"cannot import WanGP shared.api: {exc}"})
        return 0

    try:
        session = wangp.init(root=root)
        if payload.get("action") == "stop":
            _emit({"ok": False, "error": "stop requires the live session that started the job"})
            return 0

        settings = dict(payload.get("settings") or {})
        settings.setdefault("model_type", "wan22_i2v_5B")
        if payload.get("start_image"):
            settings["start_image"] = payload["start_image"]
        if payload.get("end_image"):
            settings["end_image"] = payload["end_image"]

        started = time.time()
        job = session.submit_task(settings)
        result = job.result()
        elapsed = round(time.time() - started, 2)
        if not getattr(result, "success", False):
            errors = [getattr(error, "message", str(error)) for error in getattr(result, "errors", [])]
            _emit({"ok": False, "error": "; ".join(errors) or "generation failed"})
            return 0
        outputs = [str(path) for path in getattr(result, "generated_files", [])]
        _emit({"ok": True, "outputs": outputs,
               "measured": {"generate_seconds": elapsed},
               "resolution": settings.get("resolution", "")})
    except Exception as exc:                                  # noqa: BLE001
        _emit({"ok": False, "error": str(exc)[:400]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
