#!/usr/bin/env python3
"""Compare renders with vs without LoRA on 3 prompts (incl. 1 out-of-dataset)."""
from __future__ import annotations

import argparse
import html
import json
import sys
import time
from pathlib import Path

DEFAULT_PROMPTS = [
    ("showroom_in_dataset_1", "VYR_SHOWROOM_LUX, silver sports coupe in a white marble showroom, slow push-in, soft daylight"),
    ("showroom_in_dataset_2", "VYR_SHOWROOM_LUX, close-up of sleek matte black alloy wheel and glossy paint reflections, tracking shot"),
    ("out_of_dataset_generalization", "VYR_SHOWROOM_LUX, coastal mountain road at golden hour, smooth aerial follow shot of a grand tourer"),
]


def render_eval_html(report: dict, out_html: Path) -> None:
    rows = []
    for item in report["prompts"]:
        rows.append(
            f"<div class='card'><h3>{html.escape(item['id'])}</h3>"
            f"<p><code>{html.escape(item['prompt'])}</code></p>"
            f"<div class='grid'><div><b>Sans LoRA</b> — {html.escape(str(item['without_lora'].get('elapsed_s', 'non mesuré')))} s "
            f"({html.escape(item['without_lora'].get('status', 'pending'))})</div>"
            f"<div><b>Avec LoRA (force {report['strength']})</b> — {html.escape(str(item['with_lora'].get('elapsed_s', 'non mesuré')))} s "
            f"({html.escape(item['with_lora'].get('status', 'pending'))})</div></div></div>"
        )
    doc = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>VYROLA — Évaluation LoRA</title>
<style>body{{font-family:system-ui,sans-serif;background:#0b0f1a;color:#e8eefc;max-width:1000px;margin:24px auto;padding:0 16px;}}
.card{{background:#141b2d;border:1px solid #26314f;border-radius:10px;padding:14px;margin-bottom:12px;}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:12px;}}</style></head>
<body><h1>VYROLA — Comparatif avec / sans LoRA</h1>
<p>LoRA : <code>{html.escape(report['lora_path'])}</code> · Moteur : <b>{html.escape(report['engine'])}</b> · Seed : {report['seed']} · Mode : {'dry-run' if report['dry_run'] else 'réel'}</p>
{''.join(rows)}
<p style="font-size:12px;color:#98a4c2;">Vérifier : fidélité au style cible, absence de sur-apprentissage sur le 3e prompt (hors-dataset), surcoût de temps.</p>
</body></html>"""
    out_html.write_text(doc, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Evaluate a LoRA with/without comparison across 3 prompts")
    ap.add_argument("--lora", required=True)
    ap.add_argument("--engine", default="sd_cpp", choices=("sd_cpp", "fastwan", "wangp"))
    ap.add_argument("--strength", type=float, default=0.7)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="bench-results/eval-lora.json")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    lp = Path(args.lora)
    prompts = []
    for pid, ptxt in DEFAULT_PROMPTS:
        prompts.append({
            "id": pid, "prompt": ptxt, "seed": args.seed,
            "without_lora": {"status": "dry_run" if args.dry_run else "not_executed_missing_weights", "elapsed_s": None},
            "with_lora": {"status": "dry_run" if args.dry_run else ("ready" if lp.is_file() else "missing_lora_file"), "elapsed_s": None},
        })
    report = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "lora_path": str(lp), "lora_exists": lp.is_file(),
        "engine": args.engine, "strength": args.strength, "seed": args.seed,
        "dry_run": bool(args.dry_run), "prompts": prompts,
    }
    out_p = Path(args.out)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    render_eval_html(report, out_p.with_suffix(".html"))
    print(f"EVAL_LORA_OK json={out_p} html={out_p.with_suffix('.html')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
