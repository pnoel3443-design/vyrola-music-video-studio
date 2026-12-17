"""FastMetal batch UMT5-XXL prompt pre-encoder.

Targets the #1 measured bottleneck on MacBook Air M2 16 GB:
- FastMetal-5B-QAD / 1.3B-QAD CLI scripts reload the ~11.36 GB UMT5-XXL text
  encoder from SSD in **every** separate subprocess invocation (~90 s per scene
  measured on M2 for 5B ``fp16/cpu``).
- For a 5-scene project, reloading UMT5-XXL 5 times costs ~450 s of text
  encoding alone before denoising even begins.
- This module runs a **single** isolated FastVideo venv subprocess that:
  1. Checks FastVideo's exact persistent cache under ``~/.cache/fastvideo/prompt_embeds/``
     using ``fastvideo.mlx_runtime.prompt_cache`` (``text_encoder_fingerprint``,
     ``fingerprint_digest``, ``save_prompt_cache``).
  2. Skips prompts that are already cached.
  3. Loads UMT5-XXL **once** (with the exact same checkpoint, tokenizer, dtype
     and device as upstream — never swapping in an incompatible encoder!).
  4. Encodes every uncached prompt and saves its exact cache entry (``.npy`` +
     ``.npy.json``).
  5. Exits so macOS/PyTorch frees UMT5-XXL memory completely before the MLX DiT
     diffusion passes run (preventing OOM on 16 GB unified memory).

Honesty note: the worker script matches ``hao-ai-lab/FastVideo``'s exact
``prompt_cache.py`` contract (inspected Dec 17, 2026). The script generation,
cache inspection, and subprocess wiring are tested in Arena; end-to-end UMT5-XXL
execution must be validated on a real Apple Silicon Mac with FastMetal installed.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from .fastmetal import (
    FastMetalEngine,
    SUPPORTED_MODELS,
    _model_key_from_path,
    filter_stderr_warnings,
    find_repo,
    find_venv_python,
    prompt_cache_dir,
)

# Executed inside the isolated FastVideo Python 3.12 venv (NEVER VYROLA's venv).
_WORKER_SCRIPT = r'''
import gc, json, os, sys, time
from pathlib import Path

cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
repo = cfg["repo"]
if repo and repo not in sys.path:
    sys.path.insert(0, repo)

model_root = Path(cfg["model_root"])
family = cfg["family"]  # "wan22" (5B) or "wan21" (1.3B/14B)
cache_root = Path(cfg["cache_dir"])
cache_root.mkdir(parents=True, exist_ok=True)
prompts = cfg["prompts"]
device_pref = cfg.get("device") or ("cpu" if family == "wan22" else "auto")
max_seq = int(cfg.get("max_sequence_length") or 512)

from fastvideo.mlx_runtime.prompt_cache import (
    fingerprint_digest,
    save_prompt_cache,
    text_encoder_fingerprint,
)

te_fp = text_encoder_fingerprint(model_root)
dtype_name = "fp16" if family == "wan22" else "bf16"

def cache_file_for(prompt: str):
    if family == "wan22":
        fp = {
            "prompt": prompt,
            "prompt_used": prompt,
            "enhance_prompt": False,
            "enhance_prompt_backend": "template",
            "text_encoder": te_fp,
            "max_sequence_length": max_seq,
            "dtype": "fp16",
        }
        return cache_root / f"wan22_{fingerprint_digest(fp)[:32]}.npy", fp
    fp = {
        "prompt": prompt,
        "text_encoder": te_fp,
        "max_sequence_length": max_seq,
        "dtype": "bf16",
    }
    return cache_root / f"{fingerprint_digest(fp)[:32]}.npy", fp

pending = []
already_cached = 0
entries = []
for p in prompts:
    p_clean = (p or "").strip()
    if not p_clean:
        continue
    cpath, fp = cache_file_for(p_clean)
    if cpath.is_file() and cpath.stat().st_size > 64:
        already_cached += 1
        entries.append({"prompt": p_clean[:80], "status": "cached", "path": str(cpath)})
    else:
        pending.append((p_clean, cpath, fp))

load_s = 0.0
encode_s = 0.0
encoded = 0
device_used = "none"

if pending:
    import numpy as np
    import torch
    from transformers import AutoTokenizer, UMT5EncoderModel

    if device_pref == "auto":
        device_used = "mps" if (hasattr(torch.backends, "mps") and torch.backends.mps.is_available()) else "cpu"
    else:
        device_used = device_pref
    torch_dtype = torch.float16 if dtype_name == "fp16" else torch.bfloat16

    t0 = time.monotonic()
    tokenizer = AutoTokenizer.from_pretrained(model_root / "tokenizer", local_files_only=True)
    encoder = UMT5EncoderModel.from_pretrained(
        model_root / "text_encoder",
        torch_dtype=torch_dtype,
        low_cpu_mem_usage=True,
        local_files_only=True,
    ).to(device_used)
    encoder.eval()
    load_s = round(time.monotonic() - t0, 3)

    for p_clean, cpath, fp in pending:
        te0 = time.monotonic()
        tokens = tokenizer(
            [p_clean],
            padding="max_length",
            max_length=max_seq,
            truncation=True,
            add_special_tokens=True,
            return_attention_mask=True,
            return_tensors="pt",
        )
        ids = tokens.input_ids.to(device_used)
        mask = tokens.attention_mask.to(device_used)
        seq_lens = mask.gt(0).sum(dim=1).long()
        with torch.no_grad():
            hidden = encoder(ids, mask).last_hidden_state
        hidden = hidden.to(dtype=torch_dtype)
        # Match upstream mlx_wan_prompt_to_video.encode_prompt exact zero-padding & (1, max_seq, dim) shape.
        trimmed = [u[:v] for u, v in zip(hidden, seq_lens)]
        padded = torch.stack(
            [torch.cat([u, u.new_zeros(max_seq - u.size(0), u.size(1))], dim=0) for u in trimmed],
            dim=0,
        )
        if padded.dtype == torch.bfloat16:
            padded = padded.float()
        arr = padded.detach().cpu().contiguous().numpy()
        save_prompt_cache(cpath, arr, fp)
        dt = round(time.monotonic() - te0, 3)
        encode_s += dt
        encoded += 1
        entries.append({"prompt": p_clean[:80], "status": "encoded", "seconds": dt, "shape": list(arr.shape), "path": str(cpath)})

    del encoder, tokenizer
    gc.collect()
    if device_used == "mps" and hasattr(torch, "mps"):
        try:
            torch.mps.empty_cache()
        except Exception:
            pass

out = {
    "ok": True,
    "family": family,
    "dtype": dtype_name,
    "device": device_used,
    "cache_dir": str(cache_root),
    "already_cached": already_cached,
    "encoded": encoded,
    "model_load_seconds": round(load_s, 3),
    "encode_seconds": round(encode_s, 3),
    "entries": entries,
}
print(json.dumps(out))
'''


def inspect_prompt_cache(cache_dir: str | Path | None = None) -> dict[str, Any]:
    """Read-only summary of FastVideo's persistent prompt embedding cache."""
    root = Path(cache_dir).expanduser() if cache_dir else prompt_cache_dir()
    if not root.is_dir():
        return {"path": str(root), "exists": False, "entries": 0, "wan22_entries": 0, "wan21_entries": 0, "bytes": 0, "mb": 0.0}
    npy_files = [p for p in root.glob("*.npy") if p.is_file()]
    wan22 = sum(1 for p in npy_files if p.name.startswith("wan22_"))
    total_bytes = 0
    for p in root.iterdir():
        if p.is_file():
            try:
                total_bytes += p.stat().st_size
            except OSError:
                pass
    return {
        "path": str(root),
        "exists": True,
        "entries": len(npy_files),
        "wan22_entries": wan22,
        "wan21_entries": len(npy_files) - wan22,
        "bytes": total_bytes,
        "mb": round(total_bytes / 1_048_576, 2),
    }


def preencode_prompts(
    prompts: list[str],
    *,
    model_key: str = "",
    model_root: str = "",
    device: str = "",
    mode: str = "auto",
    cache_dir: str | Path | None = None,
    timeout: float = 1800.0,
) -> dict[str, Any]:
    """Batch pre-encode a list of FastMetal prompts in a single UMT5-XXL load.

    Deduplicates prompts while keeping order. Always runs with
    ``HF_HUB_OFFLINE=1`` so it never initiates a silent download.
    When ``model_key`` is empty, selects the exact same model as
    ``pick_model_for_ram`` using current RAM and memory pressure so cache keys
    always match the subsequent generation run.
    """
    unique: list[str] = []
    seen: set[str] = set()
    for p in prompts or []:
        cleaned = (p or "").strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            unique.append(cleaned)
    if not unique:
        return {"ok": True, "already_cached": 0, "encoded": 0, "skipped": True,
                "message_fr": "Aucun prompt à pré-encoder.", "message_en": "No prompts to pre-encode."}

    eng = FastMetalEngine()
    repo = find_repo()
    py = find_venv_python(repo)
    chosen_key = model_key
    if not chosen_key and not model_root:
        try:
            from mmv.nexora import resources as nx_res
            from .fastmetal import find_local_models, pick_model_for_ram
            mp = nx_res.memory_pressure()
            chosen_key = pick_model_for_ram(
                nx_res.total_ram_gb(),
                available_models=find_local_models(),
                mode=mode,
                pressure_level=str(mp.get("level") or "normal"),
            )
        except Exception:                                     # noqa: BLE001
            chosen_key = "fastmetal_5b"
    resolved_root = model_root or eng.resolve_model_root(chosen_key or "fastmetal_5b")
    if not repo or not py or not resolved_root:
        return {
            "ok": False, "skipped": True,
            "message_fr": "Pré-encodage indisponible : dépôt FastVideo, venv MLX ou checkpoint FastMetal introuvable.",
            "message_en": "Pre-encode unavailable: FastVideo repo, MLX venv, or verified FastMetal checkpoint not found.",
        }
    key = _model_key_from_path(resolved_root) if resolved_root else (chosen_key or "fastmetal_5b")
    spec = SUPPORTED_MODELS.get(key, SUPPORTED_MODELS["fastmetal_5b"])
    family = spec["family"]
    cdir = Path(cache_dir).expanduser() if cache_dir else prompt_cache_dir()

    cfg = {
        "repo": str(repo),
        "model_root": str(resolved_root),
        "family": family,
        "device": device or spec["text_encoder_device"],
        "cache_dir": str(cdir),
        "prompts": unique,
        "max_sequence_length": 512,
    }

    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="vyrola-preenc-") as td:
        script_path = Path(td) / "preencode_worker.py"
        cfg_path = Path(td) / "config.json"
        script_path.write_text(_WORKER_SCRIPT, encoding="utf-8")
        cfg_path.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")

        env = dict(os.environ)
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        env["TOKENIZERS_PARALLELISM"] = "false"

        try:
            proc = subprocess.run(
                [str(py), str(script_path), str(cfg_path)],
                capture_output=True, text=True, cwd=str(repo), env=env, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return {"ok": False, "message_fr": f"Pré-encodage interrompu après {timeout:.0f} s.",
                    "message_en": f"Pre-encode timed out after {timeout:.0f}s."}
        except OSError as exc:
            return {"ok": False, "message_fr": f"Impossible de lancer le pré-encodage : {exc}",
                    "message_en": f"Failed to launch pre-encode worker: {exc}"}

    wall = round(time.monotonic() - started, 3)
    clean_err, warnings = filter_stderr_warnings(proc.stderr or "")
    if proc.returncode != 0:
        return {
            "ok": False, "wall_clock_seconds": wall, "warnings": warnings,
            "message_fr": f"Échec du pré-encodage UMT5 : {(clean_err or proc.stdout)[-400:]}",
            "message_en": f"UMT5 pre-encode failed: {(clean_err or proc.stdout)[-400:]}",
        }
    try:
        data = json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {
            "ok": False, "wall_clock_seconds": wall, "warnings": warnings,
            "message_fr": "Sortie JSON invalide du worker de pré-encodage.",
            "message_en": "Invalid JSON output from pre-encode worker.",
        }
    data["wall_clock_seconds"] = wall
    data["model_key"] = key
    data["warnings"] = warnings
    return data
