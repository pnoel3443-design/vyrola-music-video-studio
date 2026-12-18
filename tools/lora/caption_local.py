#!/usr/bin/env python3
"""Generate companion .txt captions 100% locally with a unique trigger word.

Refuses any non-localhost Ollama URL so user clips NEVER leave the machine.
"""
from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mmv.vyrola.montage import _ffmpeg

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}


def _assert_localhost(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if host not in LOCAL_HOSTS:
        raise ValueError(
            f"Refus sécurité : URL non locale interdite ({host!r}). "
            "Les clips utilisateur ne doivent JAMAIS être envoyés à un service externe."
        )


def _caption_with_ollama(img_b64: str, *, url: str, model: str, trigger: str) -> str:
    _assert_localhost(url)
    payload = json.dumps({
        "model": model,
        "stream": False,
        "images": [img_b64],
        "prompt": (
            "Describe this commercial video frame concisely in one English sentence: "
            "subject, camera angle, lighting, surface reflections, and mood. "
            "Do not invent brand names."
        ),
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    body = str(data.get("response") or "").strip().replace("\n", " ")
    return f"{trigger}, {body}" if body else f"{trigger}, commercial video shot"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="100% local caption generator for LoRA clips")
    ap.add_argument("--clips-dir", required=True)
    ap.add_argument("--trigger", default="VYR_SHOWROOM_LUX")
    ap.add_argument("--ollama-url", default="http://127.0.0.1:11434/api/generate")
    ap.add_argument("--model", default="qwen2.5vl:7b")
    ap.add_argument("--offline-template", default="", help="Deterministic caption template without calling Ollama")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)

    _assert_localhost(args.ollama_url)
    cdir = Path(args.clips_dir)
    ff = _ffmpeg()
    written = 0
    for vp in sorted(p for p in cdir.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS):
        txt = vp.with_suffix(".txt")
        if txt.is_file() and not args.overwrite:
            continue
        if args.offline_template:
            caption = f"{args.trigger}, {args.offline_template.format(stem=vp.stem)}"
        else:
            with tempfile.TemporaryDirectory(prefix="vyrola-cap-") as td:
                frame = Path(td) / "mid.jpg"
                subprocess.run(
                    [ff, "-nostdin", "-y", "-v", "error", "-ss", "0.5", "-i", str(vp),
                     "-frames:v", "1", "-vf", "scale=512:-2", str(frame)], check=True,
                )
                b64 = base64.b64encode(frame.read_bytes()).decode("ascii")
            caption = _caption_with_ollama(b64, url=args.ollama_url, model=args.model, trigger=args.trigger)
        txt.write_text(caption.strip() + "\n", encoding="utf-8")
        written += 1
    print(f"CAPTION_OK written={written} trigger={args.trigger}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
