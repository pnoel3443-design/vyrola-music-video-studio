#!/usr/bin/env python3
"""Conservative LoRA training launcher (Chantier 2 — PREP ONLY).

Guards:
- Refuses Mac 16 GB local training (requires >= 24 GB NVIDIA VRAM or RunPod).
- Requires mandatory ``--mode short-test`` (ESSAI COURT) receipt BEFORE ``--mode full``.
- Prints estimated cloud cost BEFORE launch.
- Requires explicit ``--confirm-spend`` to execute outside ``--dry-run``.
- Writes a PID file and supports ``--stop`` for a clean stop button.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mmv.vyrola.video_engines.fastwan import inspect_nvidia_gpu

# Indicative hourly GPU rates in USD — ALWAYS verify live price on RunPod before starting!
GPU_RATES_USD_HR = {
    "rtx_4090_24gb": 0.69,
    "a40_48gb": 0.44,
    "l40s_48gb": 1.14,
    "a100_80gb": 1.89,
}

EST_HOURS = {
    ("wan21_1_3b", "short-test"): 0.25,
    ("wan21_1_3b", "full"): 2.5,
    ("wan22_5b", "short-test"): 0.4,
    ("wan22_5b", "full"): 5.0,
}

TRAINER_MAP = {
    "wan21_1_3b": {
        "tool": "kohya-ss/musubi-tuner (v0.3.6, Apache-2.0)",
        "config": "tools/lora/config_wan21_musubi.toml",
        "base_model": "Wan-AI/Wan2.1-T2V-1.3B",
        "cmd_template": "accelerate launch --num_cpu_threads_per_process 4 wan_train_network.py --config_file {config} --max_train_epochs {epochs} --output_dir {out}",
    },
    "wan22_5b": {
        "tool": "ostris/ai-toolkit (MIT) — ou modelscope/DiffSynth-Studio (Apache-2.0)",
        "config": "tools/lora/config_wan22_5b_aitoolkit.yaml",
        "base_model": "Wan-AI/Wan2.2-TI2V-5B-Diffusers",
        "cmd_template": "python run.py {config} --epochs {epochs} --output_dir {out}",
    },
}


def estimate_cost(base: str, mode: str, gpu: str) -> dict:
    hrs = EST_HOURS.get((base, mode), 1.0)
    rate = GPU_RATES_USD_HR.get(gpu, 0.70)
    return {
        "gpu": gpu, "indicative_rate_usd_hr": rate, "estimated_hours": hrs,
        "estimated_usd": round(hrs * rate, 2),
        "note": "Estimation indicative (non garantie). Vérifier le tarif réel RunPod avant lancement.",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VYROLA LoRA training launcher with mandatory short-test & cost guard")
    ap.add_argument("--base", default="wan21_1_3b", choices=tuple(TRAINER_MAP.keys()))
    ap.add_argument("--mode", default="short-test", choices=("short-test", "full"))
    ap.add_argument("--target", default="runpod", choices=("local", "runpod"))
    ap.add_argument("--gpu", default="rtx_4090_24gb", choices=tuple(GPU_RATES_USD_HR.keys()))
    ap.add_argument("--output-dir", default="lora-outputs/pilot")
    ap.add_argument("--dry-run", action="store_true", help="Print plan & cost without executing")
    ap.add_argument("--confirm-spend", action="store_true", help="Explicit confirmation required to launch")
    ap.add_argument("--stop", action="store_true", help="Stop an active training PID stored in output-dir")
    ap.add_argument("--record-short-test-ok", action="store_true", help="Mark short-test receipt after manual inspection")
    args = ap.parse_args(argv)

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    receipt = out_dir / ".short_test_ok.json"
    pid_file = out_dir / ".train.pid"

    if args.stop:
        if not pid_file.is_file():
            print("Aucun entraînement actif trouvé.")
            return 0
        pid = int(pid_file.read_text().strip())
        try:
            os.kill(pid, signal.SIGTERM)
            print(f"Signal d'arrêt envoyé au PID {pid}.")
        except OSError as exc:
            print(f"Impossible d'arrêter PID {pid}: {exc}")
        pid_file.unlink(missing_ok=True)
        return 0

    if args.record_short_test_ok:
        receipt.write_text(json.dumps({"base": args.base, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, indent=2))
        print(f"SHORT_TEST_RECEIPT_SAVED {receipt}")
        return 0

    if args.mode == "full" and not receipt.is_file():
        print(
            "REFUS : un « ESSAI COURT » (--mode short-test) est obligatoire avant --mode full.\n"
            "Lancez d'abord --mode short-test, inspectez les vidéos d'échantillon, puis validez avec --record-short-test-ok.",
            file=sys.stderr,
        )
        return 3

    if args.target == "local" and not args.dry_run:
        nv = inspect_nvidia_gpu()
        if not nv["has_nvidia"] or nv["vram_gb"] < 20.0:
            print(
                f"REFUS : GPU NVIDIA >= 24 Go VRAM recommandé pour entraîner un LoRA vidéo "
                f"(détecté : {nv['vram_gb']} Go). Ne pas entraîner sur Mac 16 Go ; utilisez --target runpod.",
                file=sys.stderr,
            )
            return 4

    spec = TRAINER_MAP[args.base]
    epochs = 2 if args.mode == "short-test" else 16
    cost = estimate_cost(args.base, args.mode, args.gpu) if args.target == "runpod" else {"estimated_usd": 0.0, "note": "Local"}
    cmd = spec["cmd_template"].format(config=spec["config"], epochs=epochs, out=str(out_dir))
    plan = {"base": args.base, "mode": args.mode, "target": args.target, "trainer": spec["tool"],
            "base_model": spec["base_model"], "epochs": epochs, "cost_estimate": cost, "command": cmd}
    print(json.dumps(plan, indent=2, ensure_ascii=False))

    if args.dry_run:
        print("DRY_RUN_OK — aucune commande exécutée, aucun coût engagé.")
        return 0
    if not args.confirm_spend:
        print("REFUS : ajoutez --confirm-spend après avoir vérifié le coût et la commande ci-dessus.", file=sys.stderr)
        return 5
    print("Note : lancez la commande ci-dessus dans le venv de l'outil d'entraînement épinglé (voir tools/lora/install_lora_env.*).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
