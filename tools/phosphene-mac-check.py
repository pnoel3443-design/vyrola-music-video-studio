#!/usr/bin/env python3
"""Reproducible Phosphene integration check — run this on the Mac (M2 16 GB).

Compares against the reference run: LTX 2.5 4-bit, 1280x720, 5 s, quality
"balanced" -> ~9 min 08 s, ~4.1 MB. This script talks to the REAL local
Phosphene API only (no downloads, no licence acceptance, no paid anything).

Usage:
    python3 tools/phosphene-mac-check.py [--image /path/to/photo.png] [--submit]

--submit is OPTIONAL and queues ONE real 5 s render (about 10 minutes of GPU).
Without it the script only checks detection, models and API health.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mmv.vyrola.video_engines.phosphene import PhospheneEngine, frames_for_seconds  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", default="", help="personal image to animate (i2v)")
    parser.add_argument("--submit", action="store_true", help="queue ONE real 5 s render")
    parser.add_argument("--seconds", type=float, default=5.0)
    parser.add_argument("--quality", default="balanced")
    parser.add_argument("--timeout", type=float, default=1800.0)
    args = parser.parse_args()

    engine = PhospheneEngine()
    status = engine.detect()
    print(f"[1] detection      : {status.status} — {status.detail_en}")
    if not status.running:
        print("    -> Start the Phosphene app (or Pinokio) and run again.")
        return 3

    info = engine.status()
    print(f"[2] panel /status  : running={info.get('running')} paused={info.get('paused')}")
    engines = (info.get("h3") or {})
    print(f"[3] engines        : {sorted((info.get('engines') or {}).keys()) or 'see /agents/info'}")
    print(f"[4] frame rule     : {args.seconds}s -> {frames_for_seconds(args.seconds)} frames (must be 8k+1)")

    if not args.submit:
        print("[5] render         : SKIPPED (pass --submit to queue one real 5 s test)")
        print("\nDetection checks only — no generation claimed.")
        return 0

    if not args.image or not Path(args.image).is_file():
        print("[5] render         : NEED --image /path/to/personal.png")
        return 2

    started = time.time()
    from mmv.vyrola.video_engines.base import GenerationRequest
    result = engine.submit(GenerationRequest(
        prompt="A blonde singer and a guitarist on a concert stage, natural movements, "
               "the guitarist plays along with the music",
        start_image=str(Path(args.image).resolve()), seconds=args.seconds,
        resolution="720p", quality=args.quality, fps=24))
    if not result.ok:
        print(f"[5] submit FAILED  : {result.message_en}")
        return 1
    print(f"[5] queued         : job {result.job_id} (balanced, 1280x720, {frames_for_seconds(args.seconds)} frames)")

    def progress(info_row):
        print(f"    … {info_row.get('pct')}% {info_row.get('phase')} "
              f"elapsed {info_row.get('elapsed_sec')}s eta {info_row.get('eta_sec')}s")

    final = engine.wait(result.job_id, timeout=args.timeout, on_progress=progress)
    wall = time.time() - started
    print(f"[6] final state    : {final.get('state')} — panel elapsed {final.get('elapsed_sec')}s, wall {wall:.0f}s")
    if final.get("state") != "done":
        print(f"    error: {final.get('error')}")
        return 1
    target = Path("phosphene-mac-check-output.mp4")
    imported = engine.import_result(final, target)
    print(f"[7] imported       : {imported} ({imported.stat().st_size // 1024} KB)" if imported
          else "[7] import FAILED")
    print(f"\nREFERENCE: 5 s / 1280x720 / balanced = 9 min 08 s (548 s), ~4.1 MB on M2 16 GB.")
    print(f"THIS RUN : {final.get('elapsed_sec')} s, {imported.stat().st_size // 1024 if imported else '?'} KB")
    return 0 if imported else 1


if __name__ == "__main__":
    raise SystemExit(main())
