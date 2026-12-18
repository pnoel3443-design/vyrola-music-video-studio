#!/usr/bin/env python3
"""Reproducible A/B benchmark for FLUX.2-klein-4B on Apple Silicon (e.g. Mac M2 16 GB).

IMPORTANT: The user's reference Mac M2 16 GB baselines (39.66 s T2I first,
71.39 s Edit with reference, 1024x576, 4 steps, 4-bit MLX) ALREADY used
``--compute-precision float16``. Therefore ``float16`` is the BASELINE here,
NOT counted as a new optimization gain.

Runs strictly offline by default (``HF_HUB_OFFLINE=1``) so it NEVER downloads
heavy weights without explicit authorization. Experimental options
(``Flux2KVCache``, ``mx.compile`` on M1/M2) are OFF by default unless enabled
via CLI flags. Produces JSON, Markdown, and a visual inspection PNG+HTML
contact sheet comparing every variant against the identical-parameter baseline.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))


def _rss_mb() -> float:
    import resource
    ru = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(ru / (1024 * 1024) if sys.platform == "darwin" else ru / 1024, 1)


def main() -> int:
    ap = argparse.ArgumentParser(description="VYROLA FLUX.2-klein-4B A/B benchmark (offline by default)")
    ap.add_argument("--out", default="bench-results/flux2-m2", help="Output directory")
    ap.add_argument("--prompt", default="A sleek matte black smartphone on dark obsidian marble, neon teal rim light, studio product photography, exact crisp text SITEVORYX on the screen")
    ap.add_argument("--edit-prompt", default="Same smartphone now viewed from a slight 3/4 side angle on wet slate, warm sunset reflection, keep exact text SITEVORYX unchanged")
    ap.add_argument("--width", type=int, default=1024)
    ap.add_argument("--height", type=int, default=576)
    ap.add_argument("--steps", type=int, default=4)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--quantize", type=int, default=4)
    ap.add_argument("--include-experimental-kv", action="store_true", help="Include experimental Flux2KVCache A/B (OFF by default)")
    ap.add_argument("--include-experimental-compile", action="store_true", help="Include opt-in mx.compile on M1/M2 (OFF by default)")
    ap.add_argument("--include-small-decoder", action="store_true", help="Test FLUX.2-small-decoder if already cached locally")
    ap.add_argument("--allow-online", action="store_true", help="Allow HF Hub downloads (default: strictly offline)")
    args = ap.parse_args()

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if not args.allow_online:
        os.environ["HF_HUB_OFFLINE"] = "1"

    from mmv.vyrola.continuity import build_visual_inspection_pack, evaluate_visual_pair
    from mmv.vyrola.image_gen import detect_image_engines, find_mflux_python

    env_info = {
        "system": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "offline": not args.allow_online,
        "baseline_note": "M2 16 GB reference baselines (39.66 s T2I / 71.39 s Edit) already used --compute-precision float16.",
        "params": vars(args),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    mflux_py = find_mflux_python()
    if not mflux_py:
        report = {"env": env_info, "status": "not_executed_no_mflux_python", "engines": detect_image_engines(), "runs": []}
        (out / "results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print("mflux Python environment not detected. Nothing executed (no invented numbers).")
        print(f"Wrote honest status to {out / 'results.json'}")
        return 0

    worker = REPO_ROOT / "mmv" / "vyrola" / "mflux_worker.py"
    proc = subprocess.Popen(
        [mflux_py, str(worker)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )
    assert proc.stdin and proc.stdout

    def _rpc(payload: dict) -> dict:
        proc.stdin.write(json.dumps(payload) + "\n")
        proc.stdin.flush()
        while True:
            line = proc.stdout.readline()
            if not line:
                return {"ok": False, "error": "worker_eof"}
            msg = json.loads(line)
            if msg.get("event") == "result":
                return msg

    ready = json.loads(proc.stdout.readline() or "{}")
    env_info["worker_capabilities"] = ready.get("capabilities", {})
    if not ready.get("capabilities", {}).get("mflux_available"):
        proc.terminate()
        report = {"env": env_info, "status": "not_executed_mflux_import_unavailable", "runs": []}
        (out / "results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print("mflux module unavailable inside selected Python. Wrote honest status.")
        return 0

    cases = [
        {"id": "t2i_baseline_cold", "mode": "t2i", "width": args.width, "height": args.height, "max_seq_len": 512, "early_exit": False, "small_decoder": False, "use_kv_cache": False, "baseline": True},
        {"id": "t2i_warm_identical", "mode": "t2i", "width": args.width, "height": args.height, "max_seq_len": 512, "early_exit": False, "small_decoder": False, "use_kv_cache": False},
        {"id": "t2i_early_exit_l27", "mode": "t2i", "width": args.width, "height": args.height, "max_seq_len": 512, "early_exit": True, "small_decoder": False, "use_kv_cache": False},
        {"id": "t2i_tok256", "mode": "t2i", "width": args.width, "height": args.height, "max_seq_len": 256, "early_exit": True, "small_decoder": False, "use_kv_cache": False},
        {"id": "t2i_tok128", "mode": "t2i", "width": args.width, "height": args.height, "max_seq_len": 128, "early_exit": True, "small_decoder": False, "use_kv_cache": False},
        {"id": "t2i_adaptive_768x432", "mode": "t2i", "width": 768, "height": 432, "max_seq_len": 256, "early_exit": True, "small_decoder": False, "use_kv_cache": False},
    ]
    if args.include_small_decoder:
        cases.append({"id": "t2i_small_decoder", "mode": "t2i", "width": args.width, "height": args.height, "max_seq_len": 512, "early_exit": True, "small_decoder": True, "use_kv_cache": False})
    cases.extend([
        {"id": "edit_native_ref1024", "mode": "edit", "width": args.width, "height": args.height, "ref_max_area": 1024 * 1024, "max_seq_len": 512, "early_exit": True, "use_kv_cache": False, "baseline": True},
        {"id": "edit_ref768", "mode": "edit", "width": args.width, "height": args.height, "ref_max_area": 768 * 432, "max_seq_len": 256, "early_exit": True, "use_kv_cache": False},
    ])
    if args.include_experimental_kv:
        cases.append({"id": "edit_kv_experimental_ref1024", "mode": "edit", "width": args.width, "height": args.height, "ref_max_area": 1024 * 1024, "max_seq_len": 512, "early_exit": True, "use_kv_cache": True})
        cases.append({"id": "edit_kv_experimental_ref768", "mode": "edit", "width": args.width, "height": args.height, "ref_max_area": 768 * 432, "max_seq_len": 256, "early_exit": True, "use_kv_cache": True})

    runs = []
    t2i_ref = ""
    edit_ref = ""
    inspect_items = []
    for i, c in enumerate(cases):
        img_out = out / f"{c['id']}.png"
        req = {
            "id": str(i + 1), "cmd": "generate",
            "model": "flux2-klein-4b", "quantize": args.quantize,
            "compute_precision": "float16",
            "prompt": args.edit_prompt if c["mode"] == "edit" else args.prompt,
            "width": c["width"], "height": c["height"],
            "steps": args.steps, "seed": args.seed,
            "output": str(img_out),
            "max_seq_len": c.get("max_seq_len", 512),
            "qwen3_early_exit": c.get("early_exit", False),
            "small_decoder": c.get("small_decoder", False),
            "use_kv_cache": c.get("use_kv_cache", False),
            "experimental_compile": bool(args.include_experimental_compile),
            "reference_images": [t2i_ref] if (c["mode"] == "edit" and t2i_ref) else [],
        }
        t0 = time.perf_counter()
        res = _rpc(req)
        wall = round(time.perf_counter() - t0, 3)
        rec = {**c, "ok": bool(res.get("ok")), "wall_s": wall, "output": str(img_out) if img_out.is_file() else "", "timings": res.get("timings", {}), "error": res.get("error", "")}
        if rec["ok"] and img_out.is_file():
            if c["id"] == "t2i_baseline_cold":
                t2i_ref = str(img_out)
            elif c["id"] == "edit_native_ref1024":
                edit_ref = str(img_out)
            base_img = edit_ref if (c["mode"] == "edit" and edit_ref and str(img_out) != edit_ref) else (t2i_ref if t2i_ref and str(img_out) != t2i_ref else "")
            if base_img:
                rec["metrics_vs_baseline"] = evaluate_visual_pair(base_img, img_out)
                inspect_items.append({"scene_id": c["id"], "category": "product", "label": c["id"], "reference_image": base_img, "generated_image": str(img_out), "metrics": rec["metrics_vs_baseline"]})
        runs.append(rec)
        print(f"[{c['id']}] ok={rec['ok']} wall={wall}s {rec.get('error','')[:80]}")

    _rpc({"id": "quit", "cmd": "quit"})
    proc.wait(timeout=15)

    pack = build_visual_inspection_pack("flux2-m2-ab", inspect_items, out, title="FLUX.2-klein-4B A/B Visual Inspection") if inspect_items else {}
    report = {"env": env_info, "status": "executed_real", "peak_rss_mb": _rss_mb(), "runs": runs, "visual_pack": pack}
    (out / "results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    md_lines = [
        "# FLUX.2-klein-4B A/B Benchmark Results",
        "",
        f"- System: `{env_info['system']} {env_info['machine']}` · Offline: `{env_info['offline']}`",
        f"- Baseline note: {env_info['baseline_note']}",
        "",
        "| Case | OK | Wall (s) | PSNR dB | SSIM | Hist |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for r in runs:
        m = r.get("metrics_vs_baseline") or {}
        md_lines.append(f"| `{r['id']}` | {r['ok']} | {r['wall_s']} | {m.get('psnr_db','-')} | {m.get('ssim','-')} | {m.get('hist_corr','-')} |")
    (out / "results.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Saved {out / 'results.json'} and {out / 'results.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
