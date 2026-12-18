"""FastMetal-QAD adapter — Hao AI Lab FastVideo native Apple Silicon MLX runtime.

Verified against ``hao-ai-lab/FastVideo`` upstream source (Dec 17, 2026):
- Runs **natively on Apple Silicon (macOS 14+ arm64)** via Metal / MLX.
- Requires a cloned ``FastVideo`` repo installed into an isolated Python 3.12
  venv (``examples/inference/basic/mlx_wan_prompt_to_video.py`` and
  ``examples/inference/basic/mlx_wan22_generate.py``).
- Auto-detects ``~/AI-ENGINES/FastVideo`` and ``~/AI-ENGINES/models/fastmetal``
  when present (plus ``VYROLA_FAST*`` env vars and ``~/vyrola-engines``),
  without imposing any specific folder on other users.
- Both checked-in MLX scripts are **T2V-only** (no ``--image-path`` flag).
  FastMetal-5B-QAD derives from Wan2.2 TI2V-5B but its MLX script is T2V-only;
  never claim FastMetal animated a reference image.
- Full checkpoint disk sizes (including ~11.36 GB UMT5-XXL text encoder + VAE):
  - ``FastMetal-1.3B-QAD``: ~13.40 GB (DiT ~1.5 GB)
  - ``FastMetal-5B-QAD``:   ~19.52 GB (DiT ~5.3 GB)
  - ``FastMetal-14B-QAD``:  ~40.0 GB  (DiT ~15.0 GB; requires 36 GB+ RAM; note upstream #2016)
- Primary Hugging Face model cards verified ``license: apache-2.0`` (Dec 2026).
  FastVideo code: Apache-2.0. MLX, TAEHV & MLX RIFE: MIT.
- Defaults tuned against real MacBook Air M2 16 GB measurements:
  - ``--decode-backend taehv`` (default, ~2.3 s vs Wan VAE ~200 s)
  - ``--prompt-cache`` enabled (reuses ``~/.cache/fastvideo/prompt_embeds/``)
  - ``--fast`` (RIFE 2x) enabled ONLY in ``turbo``/``fast`` mode (optional in expert)
  - ``--fast-spatial`` OFF by default (severe quality loss observed on M2)
  - ``--refine`` OFF by default (no convincing visual gain observed on M2)
  - ``HF_HUB_OFFLINE=1`` when running against verified local checkpoints so no
    silent multi-GB download can ever occur.
"""
from __future__ import annotations

import json
import os
import platform
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .base import EngineStatus, GenerationRequest, GenerationResult, VideoEngine

LICENSE_EN = ("FastVideo code & FastMetal-QAD weights: Apache-2.0 (primary HF cards verified Dec 2026). "
              "MLX, vendored TAEHV & MLX RIFE: MIT.")
LICENSE_FR = ("Code FastVideo & poids FastMetal-QAD : Apache-2.0 (cartes HF primaires vérifiées déc. 2026). "
              "MLX, TAEHV et MLX RIFE : MIT.")

# Minimum size (bytes) to distinguish a real weight shard from an empty stub.
# Tests may pass VYROLA_ALLOW_TINY_WEIGHTS=1 for synthetic fixture directories.
_DEFAULT_MIN_WEIGHT_BYTES = 1024

SUPPORTED_MODELS: dict[str, dict[str, Any]] = {
    "fastmetal_1_3b": {
        "repo": "FastVideo/FastMetal-1.3B-QAD",
        "script": "mlx_wan_prompt_to_video.py",
        "family": "wan21",
        "min_ram_gb": 16.0,
        "default_size": (832, 480),
        "m2_balanced_size": (640, 352),
        "grid_multiple": 16,
        "fps": 16,
        "frames": 81,
        "steps": 3,
        "flow_shift": 8.0,
        "approx_dit_gb": 1.5,
        "approx_total_gb": 13.4,
        "text_encoder_dtype": "bf16",
        "text_encoder_device": "auto",
        "license": "Apache-2.0",
        "note_fr": "FastMetal 1.3B QAD (480p T2V, ~13,4 Go complet / ~1,5 Go DiT, Mac Apple Silicon 16 Go+).",
        "note_en": "FastMetal 1.3B QAD (480p T2V, ~13.4 GB full / ~1.5 GB DiT, Apple Silicon 16 GB+).",
    },
    "fastmetal_5b": {
        "repo": "FastVideo/FastMetal-5B-QAD",
        "script": "mlx_wan22_generate.py",
        "family": "wan22",
        "min_ram_gb": 16.0,
        "default_size": (1280, 704),
        "m2_balanced_size": (640, 352),
        "grid_multiple": 32,   # Wan2.2 VAE 16x * patch 2x = 32
        "fps": 24,
        "frames": 121,
        "steps": 3,
        "flow_shift": 5.0,
        "approx_dit_gb": 5.3,
        "approx_total_gb": 19.52,
        "text_encoder_dtype": "fp16",
        "text_encoder_device": "cpu",   # safest & validated upstream for 5B
        "license": "Apache-2.0",
        "note_fr": "FastMetal 5B QAD (704p/480p T2V, ~19,5 Go complet / ~5,3 Go DiT, Mac 16 Go+, RIFE optionnel).",
        "note_en": "FastMetal 5B QAD (704p/480p T2V, ~19.5 GB full / ~5.3 GB DiT, Mac 16 GB+, optional RIFE).",
    },
    "fastmetal_14b": {
        "repo": "FastVideo/FastMetal-14B-QAD",
        "script": "mlx_wan_prompt_to_video.py",
        "family": "wan21",
        "min_ram_gb": 36.0,
        "default_size": (832, 480),
        "m2_balanced_size": (832, 480),
        "grid_multiple": 16,
        "fps": 16,
        "frames": 77,
        "steps": 3,
        "flow_shift": 8.0,
        "approx_dit_gb": 15.0,
        "approx_total_gb": 40.0,
        "text_encoder_dtype": "bf16",
        "text_encoder_device": "auto",
        "license": "Apache-2.0",
        "experimental_note": "Upstream FastVideo issue #2016 reports hangs on some macOS/M4 Max builds.",
        "note_fr": "FastMetal 14B QAD (480p T2V, ~40 Go complet, Mac 36 Go+ requis, expérimental).",
        "note_en": "FastMetal 14B QAD (480p T2V, ~40 GB full, Mac 36 GB+ required, experimental).",
    },
}

_OBJC_DUP_RE = re.compile(r"^objc\[\d+\]:\s+Class\s+\S+\s+is implemented in both\b|^One of the two will be used\.")

_LOCK = threading.Lock()
_JOBS: dict[str, dict] = {}


def _min_weight_bytes() -> int:
    if os.environ.get("VYROLA_ALLOW_TINY_WEIGHTS", "").strip() == "1":
        return 1
    return _DEFAULT_MIN_WEIGHT_BYTES


def _is_apple_silicon() -> bool:
    return sys.platform == "darwin" and platform.machine() == "arm64"


def _macos_major() -> int:
    if sys.platform != "darwin":
        return 0
    try:
        ver = platform.mac_ver()[0]
        return int(ver.split(".", 1)[0]) if ver else 0
    except ValueError:
        return 0


def round_to_multiple(value: int, multiple: int) -> int:
    m = max(1, int(multiple))
    return max(m, int(round(int(value) / m)) * m)


def align_wan_frames(seconds: float, fps: int, *, min_frames: int = 9, max_frames: int = 241) -> int:
    """Wan / FastMetal requires ``num_frames % 4 == 1`` (e.g. 17, 25, 33, 49, 81, 121)."""
    raw = max(min_frames, min(max_frames, int(round(float(seconds) * int(fps)))))
    return max(min_frames, int(round((raw - 1) / 4)) * 4 + 1)


def inspect_script_flags(script_path: str | Path | None) -> set[str]:
    """Scan a FastVideo Python script for declared ``--flag`` arguments (best-effort)."""
    if not script_path:
        return set()
    p = Path(script_path)
    if not p.is_file():
        return set()
    try:
        src = p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return set()
    flags = set(re.findall(r"""['"](--[a-z0-9][a-z0-9_-]*)['"]""", src))
    # Known upstream helper flags added via add_memory_limit_args()
    if "add_memory_limit_args" in src:
        flags.update({"--mlx-memory-limit-gib", "--mlx-cache-limit-gib", "--mlx-wired-limit-gib",
                      "--mlx-disable-cache"})
    return flags


def resolve_dimensions(request: GenerationRequest, spec: dict, *, ram_gb: float = 0.0,
                       pressure_level: str = "normal") -> tuple[int, int]:
    """Compute grid-valid (width, height) respecting aspect ratio, hardware tier & memory pressure."""
    # Always align to 32 (safe for both Wan2.1 16x and Wan2.2 32x).
    mult = max(32, int(spec.get("grid_multiple", 32)))
    aspect = (request.aspect or "").strip()
    mode = (request.mode or "auto").strip().lower()
    pressure = (pressure_level or "normal").strip().lower()
    if request.width and request.height and not aspect:
        ratio = request.width / max(1, request.height)
        if abs(ratio - 9 / 16) < 0.08:
            aspect = "9:16"
        elif abs(ratio - 1.0) < 0.08:
            aspect = "1:1"
        elif abs(ratio - 4 / 5) < 0.08:
            aspect = "4:5"
        elif abs(ratio - 16 / 9) < 0.12:
            aspect = "16:9"

    # Decide tier cap: never impose 16 GB caps on 24–128+ GB Macs.
    is_compact_ram = 0 < ram_gb < 20.0
    res_tag = (request.resolution or "").strip().lower()
    opts = dict(request.engine_options or {})
    explicit_res = res_tag not in ("auto", "") and not opts.get("allow_auto_downscale")
    # In `auto` mode on compact RAM, honor target resolution at export time while keeping native
    # generation resolution fast and free of heavy swap thrashing.
    if request.width and request.height and explicit_res and res_tag not in ("720p", "704p", "hd", "1080p", "full_hd", "4k", "480p", "360p"):
        w, h = int(request.width), int(request.height)
    elif res_tag and "x" in res_tag:
        parts = res_tag.split("x", 1)
        try:
            w, h = int(parts[0]), int(parts[1])
        except ValueError:
            w, h = spec["default_size"]
    else:
        want_hd = res_tag in ("720p", "704p", "hd", "1080p", "full_hd", "4k") or mode in ("premium", "cinema")
        if is_compact_ram:
            if mode in ("turbo", "express", "auto") or request.quality == "fast":
                want_hd = False
            elif pressure == "critical" and mode != "cinema" and not opts.get("force_native_hd"):
                want_hd = False
        if spec.get("family") == "wan21":
            # 1.3B & 14B are trained at 480x832 (480p class)
            if is_compact_ram and (mode in ("turbo", "express") or pressure == "critical"):
                short_side = 352
            else:
                short_side = 480
        else:
            if want_hd:
                short_side = 704
            elif is_compact_ram:
                # 5B on 16 GB: 640x352 in turbo/express, speed priority, warn/critical pressure, or quality=fast;
                # 832x480 in calm balanced auto (preserved for Lot A/v2 contract).
                prio = str(opts.get("priority") or "").strip().lower()
                short_side = 352 if (mode in ("turbo", "express") or prio == "speed" or pressure in ("warn", "critical") or request.quality == "fast") else 480
            else:
                short_side = 480
        if aspect == "9:16":
            w, h = short_side, (1280 if short_side == 704 else (640 if short_side == 352 else 832 if short_side == 480 else round(short_side * 16 / 9)))
        elif aspect == "1:1":
            s = round(short_side * 1.15) if short_side < 600 else 768
            w, h = s, s
        elif aspect == "4:5":
            w, h = short_side, round(short_side * 5 / 4)
        else:
            w, h = (1280 if short_side == 704 else (640 if short_side == 352 else 832 if short_side == 480 else round(short_side * 16 / 9))), short_side

    # Clamp ceiling strictly to validated FastMetal area on 16 GB Macs to avoid OOM.
    if is_compact_ram:
        max_pixels = 1280 * 704 if spec.get("family") == "wan22" else 832 * 480
    else:
        max_pixels = 1280 * 704 * 2
    if w * h > max_pixels:
        scale = (max_pixels / (w * h)) ** 0.5
        w = int(round(w * scale))
        h = int(round(h * scale))
    return round_to_multiple(w, mult), round_to_multiple(h, mult)


def candidate_repo_roots() -> list[Path]:
    roots: list[Path] = []
    explicit = os.environ.get("VYROLA_FASTVIDEO_REPO", "").strip()
    if explicit:
        roots.append(Path(explicit).expanduser())
    home = Path.home()
    roots.extend([
        home / "AI-ENGINES" / "FastVideo",
        home / "AI-ENGINES" / "fastvideo",
        home / "vyrola-engines" / "FastVideo",
        home / "vyrola-engines" / "fastvideo",
        home / "FastVideo",
    ])
    return _dedupe_paths(roots)


def candidate_model_roots() -> list[Path]:
    roots: list[Path] = []
    for var in ("VYROLA_FASTMETAL_MODELS", "VYROLA_FASTVIDEO_MODELS"):
        val = os.environ.get(var, "").strip()
        if val:
            roots.append(Path(val).expanduser())
    home = Path.home()
    roots.extend([
        home / "AI-ENGINES" / "models" / "fastmetal",
        home / "AI-ENGINES" / "models",
        home / "vyrola-engines" / "models" / "fastmetal",
        home / "FastVideo" / "models",
    ])
    return _dedupe_paths(roots)


def _dedupe_paths(paths: list[Path]) -> list[Path]:
    seen: set[str] = set()
    out: list[Path] = []
    for p in paths:
        key = str(p)
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def verify_checkpoint_dir(path: Path) -> dict:
    """Inspect a local FastMetal checkpoint directory for real weight files.

    Never claims a directory is valid if it is empty or missing required shards.
    """
    info: dict[str, Any] = {
        "path": str(path),
        "name": path.name,
        "valid": False,
        "has_mlx_dit": False,
        "has_dit_json": False,
        "has_text_encoder": False,
        "has_tokenizer": False,
        "has_vae": False,
        "weight_files": 0,
        "total_bytes": 0,
        "total_gb": 0.0,
        "missing": [],
    }
    if not path.is_dir():
        info["missing"] = ["directory"]
        return info
    min_b = _min_weight_bytes()
    dit_st = path / "mlx_dit.safetensors"
    dit_js = path / "mlx_dit.json"
    info["has_mlx_dit"] = dit_st.is_file() and dit_st.stat().st_size >= min_b
    info["has_dit_json"] = dit_js.is_file() and dit_js.stat().st_size >= 10
    te_dir = path / "text_encoder"
    te_files = [p for p in te_dir.glob("*.safetensors") if p.is_file() and p.stat().st_size >= min_b] if te_dir.is_dir() else []
    info["has_text_encoder"] = bool(te_files)
    tok_dir = path / "tokenizer"
    info["has_tokenizer"] = tok_dir.is_dir() and any(tok_dir.iterdir())
    vae_dir = path / "vae"
    info["has_vae"] = vae_dir.is_dir() and any(vae_dir.glob("*.safetensors")) or any(vae_dir.glob("*.pth")) if vae_dir.is_dir() else False

    # Also support checkpoints that hold diffusers transformer safetensors
    any_weights = [
        p for p in path.rglob("*")
        if p.is_file() and p.suffix.lower() in (".safetensors", ".pth", ".bin") and p.stat().st_size >= min_b
    ]
    info["weight_files"] = len(any_weights)
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    info["total_bytes"] = total
    info["total_gb"] = round(total / (1024 ** 3), 2)

    missing = []
    if not info["has_mlx_dit"]:
        missing.append("mlx_dit.safetensors")
    if not info["has_dit_json"]:
        missing.append("mlx_dit.json")
    if not info["has_text_encoder"]:
        missing.append("text_encoder/*.safetensors")
    if not info["has_tokenizer"]:
        missing.append("tokenizer/")
    info["missing"] = missing
    info["valid"] = len(missing) == 0
    return info


def find_script(repo: Path | None, filename: str) -> Path | None:
    if not repo or not repo.is_dir():
        return None
    for rel in (
        Path("examples/inference/basic") / filename,
        Path("examples/inference/mlx") / filename,
        Path("examples/inference") / filename,
        Path("examples/mlx") / filename,
        Path("examples") / filename,
        Path(filename),
    ):
        cand = repo / rel
        if cand.is_file():
            return cand
    matches = list(repo.rglob(filename))
    return matches[0] if matches else None


def find_repo() -> Path | None:
    for root in candidate_repo_roots():
        if root.is_dir() and (
            find_script(root, "mlx_wan_prompt_to_video.py")
            or find_script(root, "mlx_wan22_generate.py")
        ):
            return root
    return None


def find_venv_python(repo: Path | None = None) -> Path | None:
    explicit = (
        os.environ.get("VYROLA_FASTVIDEO_MLX_VENV", "").strip()
        or os.environ.get("VYROLA_FASTVIDEO_VENV", "").strip()
    )
    candidates: list[Path] = []
    if explicit:
        p = Path(explicit).expanduser()
        candidates.extend([p / "bin" / "python", p / "bin" / "python3", p])
    if repo:
        candidates.extend([repo / ".venv" / "bin" / "python", repo / "venv" / "bin" / "python"])
    home = Path.home()
    for base in (
        home / "AI-ENGINES" / "FastVideo" / ".venv",
        home / "AI-ENGINES" / "FastVideo" / "venv",
        home / "AI-ENGINES" / "fastmetal" / ".venv",
        home / "vyrola-engines" / "fastmetal" / ".venv",
        home / "vyrola-engines" / "FastVideo" / ".venv",
        home / ".local" / "share" / "vyrola" / "venvs" / "fastmetal",
    ):
        candidates.append(base / "bin" / "python")
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def scan_local_models() -> list[dict]:
    """Return verified details of every FastMetal checkpoint directory found locally."""
    results: list[dict] = []
    seen_names: set[str] = set()
    explicit = os.environ.get("VYROLA_FASTMETAL_MODEL", "").strip()
    if explicit:
        p = Path(explicit).expanduser()
        if p.is_dir():
            results.append(verify_checkpoint_dir(p))
            seen_names.add(p.name)
    for root in candidate_model_roots():
        if not root.is_dir():
            continue
        for entry in sorted(root.iterdir()):
            if not entry.is_dir():
                continue
            low = entry.name.lower()
            if "fastmetal" in low and entry.name not in seen_names:
                results.append(verify_checkpoint_dir(entry))
                seen_names.add(entry.name)
    return results


def find_local_taew_super() -> str:
    """Return path to locally cached ``taew2_2_super`` weights (MIT) if present."""
    for base in (
        Path.home() / "AI-ENGINES" / "models" / "taehv",
        Path.home() / "AI-ENGINES" / "models" / "fastmetal",
        Path.home() / "vyrola-engines" / "models" / "taehv",
    ):
        for fname in ("taew2_2_super.safetensors", "taew2_2_super.pth"):
            cand = base / fname
            if cand.is_file():
                return str(cand)
    return ""


def _resolve_decode_backend(mode: str, ram_gb: float, opts: dict[str, Any]) -> tuple[str, str]:
    taew_super = find_local_taew_super() if opts.get("prefer_taew_super") else ""
    req = str(opts.get("decode_backend") or "")
    if req in ("taew2_2_super", "taehv-super") and find_local_taew_super():
        return "taehv", find_local_taew_super()
    if req in ("taehv", "taehv-torch", "wan-vae"):
        return req, taew_super
    if mode == "cinema" and ram_gb >= 32 and opts.get("use_full_vae"):
        return "wan-vae", ""
    return "taehv", taew_super


def find_local_models() -> list[str]:
    """Return names of **valid** local FastMetal checkpoints (with verified weights)."""
    return [m["name"] for m in scan_local_models() if m["valid"]]


def inspect_venv_av_conflict(python_exe: Path | None) -> dict:
    """Detect whether both ``cv2`` (OpenCV) and ``av`` (PyAV) live in the venv.

    On macOS, loading both prints benign duplicate Objective-C class warnings
    (``Class AVFFrameReceiver is implemented in both ...``). Never alters the venv.
    """
    if not python_exe or not python_exe.is_file():
        return {"checked": False, "both_installed": False, "has_cv2": False, "has_av": False}
    try:
        res = subprocess.run(
            [str(python_exe), "-c",
             "import importlib.util, json; "
             "print(json.dumps({'cv2': bool(importlib.util.find_spec('cv2')), 'av': bool(importlib.util.find_spec('av'))}))"],
            capture_output=True, text=True, timeout=10,
        )
        if res.returncode == 0 and res.stdout.strip():
            data = json.loads(res.stdout.strip().splitlines()[-1])
            both = bool(data.get("cv2") and data.get("av"))
            return {
                "checked": True,
                "has_cv2": bool(data.get("cv2")),
                "has_av": bool(data.get("av")),
                "both_installed": both,
                "note_fr": ("OpenCV (cv2) et PyAV (av) sont tous deux installés dans le venv FastVideo : "
                            "macOS peut afficher des avertissements bénins `Class AVF... is implemented in both`. "
                            "Ils ne bloquent pas le rendu et VYROLA les filtre des messages d'erreur.") if both else "",
                "note_en": ("Both OpenCV (cv2) and PyAV (av) are installed in the FastVideo venv: "
                            "macOS may log harmless `Class AVF... is implemented in both` warnings. "
                            "They do not abort rendering and VYROLA separates them from errors.") if both else "",
            }
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return {"checked": False, "both_installed": False, "has_cv2": False, "has_av": False}


def filter_stderr_warnings(stderr: str) -> tuple[str, list[str]]:
    """Separate benign macOS duplicate ObjC AV-library lines from real stderr."""
    clean_lines: list[str] = []
    warnings: list[str] = []
    dup_count = 0
    for line in (stderr or "").splitlines():
        if _OBJC_DUP_RE.match(line.strip()):
            dup_count += 1
        else:
            clean_lines.append(line)
    if dup_count:
        warnings.append(
            f"{dup_count} avertissement(s) macOS ObjC de bibliothèques AV dupliquées (OpenCV/PyAV) filtré(s) — bénin."
        )
    return "\n".join(clean_lines).strip(), warnings


def prompt_cache_dir() -> Path:
    explicit = os.environ.get("VYROLA_FASTVIDEO_PROMPT_CACHE", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    return Path.home() / ".cache" / "fastvideo" / "prompt_embeds"


def pick_model_for_ram(ram_gb: float, quality: str = "balanced", *,
                       available_models: list[str] | None = None,
                       mode: str = "auto",
                       pressure_level: str = "normal",
                       priority: str = "") -> str:
    """Pick the best FastMetal variant that fits RAM, mode, pressure, priority AND what is installed."""
    m = (mode or "auto").strip().lower()
    pressure = (pressure_level or "normal").strip().lower()
    prio = (priority or "").strip().lower()
    is_compact = 0 < ram_gb < 20.0
    if m in ("express", "turbo") or quality == "fast" or (is_compact and prio == "speed"):
        order = ["fastmetal_1_3b", "fastmetal_5b"]
    elif m == "auto" and is_compact and pressure == "critical":
        # Under critical memory pressure / heavy swap on 16 GB Macs, prefer 1.3B if installed.
        order = ["fastmetal_1_3b", "fastmetal_5b"]
    elif (m == "cinema" or quality == "ultra") and ram_gb >= 32:
        order = ["fastmetal_14b", "fastmetal_5b", "fastmetal_1_3b"]
    elif ram_gb >= 15:
        order = ["fastmetal_5b", "fastmetal_1_3b"]
    else:
        order = ["fastmetal_1_3b"]

    if available_models:
        avail_low = {a.lower() for a in available_models}
        for key in order:
            slug = SUPPORTED_MODELS[key]["repo"].split("/")[-1].lower()
            if slug in avail_low or any(slug in a for a in avail_low):
                return key
    return order[0]


def plan_fastmetal_run(
    request: GenerationRequest,
    *,
    ram_gb: float = 0.0,
    available_models: list[str] | None = None,
    pressure_level: str = "normal",
    free_ram_pct: float | None = None,
    swap_used_mb: float = 0.0,
    model_key: str = "",
) -> dict[str, Any]:
    """Build a transparent, adaptive FastMetal execution plan for any Apple Silicon tier."""
    mode = (request.mode or "auto").strip().lower()
    pressure = (pressure_level or "normal").strip().lower()
    is_compact = 0 < ram_gb < 20.0
    is_mid = 20.0 <= ram_gb < 34.0
    opts = dict(request.engine_options or {})

    chosen_key = model_key or pick_model_for_ram(
        ram_gb, request.quality, available_models=available_models,
        mode=mode, pressure_level=pressure, priority=str(opts.get("priority") or ""),
    )
    spec = SUPPORTED_MODELS.get(chosen_key, SUPPORTED_MODELS["fastmetal_1_3b"])
    width, height = resolve_dimensions(request, spec, ram_gb=ram_gb, pressure_level=pressure)
    # Reduced generation fps + RIFE upsampling (optional setting; never throttles PREMIUM/CINEMA).
    rife_factor = max(2, int(opts.get("fast_factor", 2)))
    red_fps = str(opts.get("reduced_fps_rife") or "").strip().lower()
    if mode not in ("premium", "cinema") and red_fps in ("12_to_24", "6_to_24"):
        gen_fps = 12 if red_fps == "12_to_24" else 6
        rife_factor = 2 if red_fps == "12_to_24" else 4
        fps = gen_fps
    elif opts.get("fps"):
        fps = int(opts["fps"])
    elif spec.get("family") == "wan21" and mode in ("auto", "turbo", "express") and int(request.fps or 0) > int(spec["fps"]):
        fps = int(spec["fps"])
    else:
        fps = int(request.fps or spec["fps"])
    num_frames = int(opts["num_frames"]) if opts.get("num_frames") else align_wan_frames(
        float(request.seconds or 5.0), fps
    )
    if (num_frames - 1) % 4 != 0:
        num_frames = max(9, int(round((num_frames - 1) / 4)) * 4 + 1)

    # RIFE 2x/4x (--fast): keep off in premium/cinema, enable in express/turbo, reduced_fps_rife,
    # and in auto on <=24 GB Macs. Respect already_interpolated guard (never double-interpolate).
    if opts.get("already_interpolated"):
        fast_rife = False
    elif "fast_rife" in opts:
        fast_rife = bool(opts["fast_rife"])
    elif mode not in ("premium", "cinema") and red_fps in ("12_to_24", "6_to_24"):
        fast_rife = True
    elif mode in ("express", "turbo") or request.quality == "fast":
        fast_rife = True
    elif mode == "auto" and (is_compact or is_mid or pressure in ("warn", "critical")):
        fast_rife = True
    else:
        fast_rife = False

    # --compile / --mlx-compile: disable automatically on compact RAM under real memory pressure,
    # or when optional compile_only_multi_scene is enabled for a single scene (< 2 scenes).
    scene_count = max(1, int(opts.get("scene_count") or 1))
    compile_only_multi = bool(opts.get("compile_only_multi_scene", False))
    if "compile" in opts:
        compile_dit = bool(opts["compile"])
    elif compile_only_multi and scene_count < 2 and mode not in ("premium", "cinema"):
        compile_dit = False
    elif is_compact and pressure in ("warn", "critical"):
        compile_dit = False
    elif is_compact and mode == "auto" and spec.get("family") == "wan22" and pressure != "normal":
        compile_dit = False
    else:
        compile_dit = True

    decode_backend, taew_super_path = _resolve_decode_backend(mode, ram_gb, opts)

    adjustments_fr: list[str] = []
    adjustments_en: list[str] = []
    req_res = (request.resolution or "auto").strip().lower()
    if is_compact and req_res in ("720p", "704p", "hd", "1080p", "full_hd", "4k") and height < 700:
        speed_tip_fr = (
            " Astuce : passez en mode Turbo (ou Priorité : Rapidité) pour passer en 640×352 / 1.3B et accélérer le rendu."
            if (mode == "auto" and height >= 480) else ""
        )
        speed_tip_en = (
            " Tip: switch to Turbo (or Priority: Speed) to use 640×352 / 1.3B for faster rendering."
            if (mode == "auto" and height >= 480) else ""
        )
        adjustments_fr.append(
            f"Rendu natif adapté en {width}×{height} (au lieu de 720p/1280×704) pour votre Mac {ram_gb:.0f} Go ; "
            f"l'export final mettra la vidéo à la résolution cible.{speed_tip_fr}"
        )
        adjustments_en.append(
            f"Native render adapted to {width}×{height} (instead of 720p/1280×704) for your {ram_gb:.0f} GB Mac; "
            f"final export will scale to your target resolution.{speed_tip_en}"
        )
    if fast_rife and mode == "auto":
        adjustments_fr.append("Interpolation RIFE 2× (--fast) activée en mode Auto pour diviser le temps de débruitage.")
        adjustments_en.append("RIFE 2x interpolation (--fast) enabled in Auto mode to reduce denoising time.")
    if is_compact and pressure in ("warn", "critical"):
        pct_s = f"{free_ram_pct:.0f}%" if free_ram_pct is not None else "?"
        adjustments_fr.append(
            f"Pression mémoire {'critique' if pressure == 'critical' else 'élevée'} ({pct_s} libre, swap {swap_used_mb:.0f} Mo) : "
            f"--compile désactivé{', modèle 1.3B privilégié' if chosen_key == 'fastmetal_1_3b' else ''}."
        )
        adjustments_en.append(
            f"{'Critical' if pressure == 'critical' else 'High'} memory pressure ({pct_s} free, swap {swap_used_mb:.0f} MB): "
            f"--compile disabled{', 1.3B model preferred' if chosen_key == 'fastmetal_1_3b' else ''}."
        )
    if not compile_dit and mode in ("premium", "cinema") and is_compact:
        adjustments_fr.append("Compilation MLX désactivée pour protéger la RAM sur 16 Go sous charge.")
        adjustments_en.append("MLX compilation disabled to protect RAM on 16 GB under load.")
    if is_compact and chosen_key == "fastmetal_5b" and width >= 1280:
        adjustments_fr.append("Mode haute résolution natif (1280×704) sur 16 Go : rendu plus long, fermez les apps inutiles.")
        adjustments_en.append("Native high resolution (1280×704) on 16 GB: slower render, close unused apps.")

    return {
        "model_key": chosen_key,
        "family": spec["family"],
        "script": spec["script"],
        "width": width,
        "height": height,
        "fps": fps,
        "num_frames": num_frames,
        "fast_rife": fast_rife,
        "fast_factor": rife_factor,
        "already_interpolated": bool(opts.get("already_interpolated", False)),
        "reduced_fps_rife": red_fps or "off",
        "target_fps": fps * rife_factor if fast_rife else fps,
        "steps": int(opts.get("steps") or spec.get("steps", 3)),
        "compile_dit": compile_dit,
        "compile_only_multi_scene": compile_only_multi,
        "scene_count": scene_count,
        "swap_warning": bool(swap_used_mb >= 2048.0),
        "lora_supported": False,
        "lora_warning": (
            "FastMetal-QAD (MLX quantifié/distillé) ne charge pas de LoRA directement. "
            "Utilisez sd_cpp, fastwan ou wangp (ou fusionnez le LoRA hors ligne)."
            if (opts.get("lora_path") or opts.get("lora_id")) else ""
        ),
        "decode_backend": decode_backend,
        "taew_super_path": taew_super_path,
        "fast_spatial": bool(opts.get("fast_spatial") is True),
        "refine": bool(opts.get("refine") is True),
        "pressure_level": pressure,
        "ram_gb": ram_gb,
        "adjustments_fr": adjustments_fr,
        "adjustments_en": adjustments_en,
    }


def _model_key_from_path(model_root: str) -> str:
    low = Path(model_root).name.lower()
    if "14b" in low:
        return "fastmetal_14b"
    if "5b" in low:
        return "fastmetal_5b"
    return "fastmetal_1_3b"


class FastMetalEngine(VideoEngine):
    name = "fastmetal"
    label = "FastMetal-QAD (Apple Silicon, MLX)"

    def detect(self) -> EngineStatus:
        if not _is_apple_silicon():
            return EngineStatus(
                name=self.name, label=self.label, status="incompatible",
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en="FastMetal runs natively on Apple Silicon Macs (macOS 14+ arm64) only.",
                detail_fr="FastMetal fonctionne nativement sur Mac Apple Silicon (macOS 14+ arm64) uniquement.",
            )
        major = _macos_major()
        if major and major < 14:
            return EngineStatus(
                name=self.name, label=self.label, status="incompatible",
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en=f"macOS 14+ is required for MLX (detected macOS {major}).",
                detail_fr=f"macOS 14+ est requis pour MLX (macOS {major} détecté).",
            )
        from mmv.nexora.resources import total_ram_gb
        ram = total_ram_gb()
        if ram and ram < 15:
            return EngineStatus(
                name=self.name, label=self.label, status="not_recommended",
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en=f"FastMetal requires at least 16 GB unified memory (detected {ram:.0f} GB).",
                detail_fr=f"FastMetal nécessite au moins 16 Go de mémoire unifiée ({ram:.0f} Go détectés).",
            )
        repo = find_repo()
        py = find_venv_python(repo)
        scanned = scan_local_models()
        valid_models = [m["name"] for m in scanned if m["valid"]]
        invalid_models = [m for m in scanned if not m["valid"]]

        if not repo or not py:
            return EngineStatus(
                name=self.name, label=self.label, status="theoretical",
                installed=False, running=False, models=valid_models,
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en=(f"Apple Silicon Mac ({ram:.0f} GB) compatible with FastMetal-QAD. "
                           "Clone FastVideo into ~/AI-ENGINES/FastVideo or ~/vyrola-engines/FastVideo "
                           "and install `.[mlx]` in an isolated Python 3.12 venv."),
                detail_fr=(f"Mac Apple Silicon ({ram:.0f} Go) compatible avec FastMetal-QAD. "
                           "Clonez FastVideo dans ~/AI-ENGINES/FastVideo ou ~/vyrola-engines/FastVideo "
                           "et installez `.[mlx]` dans un venv Python 3.12 isolé."),
            )
        try:
            check = subprocess.run(
                [str(py), "-c", "import mlx, fastvideo; print(getattr(fastvideo,'__version__',''))"],
                capture_output=True, text=True, timeout=15,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return EngineStatus(
                name=self.name, label=self.label, status="not_installed",
                installed=False, running=False, url=str(repo), models=valid_models,
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en=f"FastVideo venv import probe failed: {exc}",
                detail_fr=f"Échec de la vérification d'import dans le venv FastVideo : {exc}",
            )
        if check.returncode != 0:
            return EngineStatus(
                name=self.name, label=self.label, status="not_installed",
                installed=False, running=False, url=str(repo), models=valid_models,
                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en="FastVideo repo found, but `mlx` or `fastvideo` is not importable in its venv.",
                detail_fr="Dépôt FastVideo trouvé, mais `mlx` ou `fastvideo` n'est pas importable dans son venv.",
            )
        version = check.stdout.strip().splitlines()[-1] if check.stdout.strip() else ""
        if not valid_models:
            miss_hint = ""
            if invalid_models:
                bad = invalid_models[0]
                miss_hint = f" ({bad['name']} incomplete: missing {', '.join(bad['missing'])})"
            return EngineStatus(
                name=self.name, label=self.label, status="not_installed",
                installed=False, running=False, version=version, url=str(repo),
                models=[], license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                detail_en=(f"FastVideo MLX runtime found at {repo}, but NO verified local FastMetal-QAD "
                           f"checkpoint weights were detected{miss_hint}."),
                detail_fr=(f"Runtime FastVideo MLX trouvé dans {repo}, mais AUCUN checkpoint "
                           f"FastMetal-QAD complet/vérifié n'a été détecté{miss_hint}."),
            )
        return EngineStatus(
            name=self.name, label=self.label, status="installed_untested",
            installed=True, running=True, version=version, url=str(repo),
            models=valid_models, license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
            detail_en=(f"FastMetal MLX ready ({repo}, {ram:.0f} GB unified). "
                       f"Verified models: {', '.join(valid_models)}. T2V-only (no I2V)."),
            detail_fr=(f"FastMetal MLX prêt ({repo}, {ram:.0f} Go unifiés). "
                       f"Modèles vérifiés : {', '.join(valid_models)}. T2V uniquement (pas d'I2V)."),
        )

    def capabilities(self) -> dict:
        return {
            "t2v": True, "i2v": False, "start_end_frames": False, "extend": False,
            "audio": False, "lip_sync": False, "max_seconds": 10, "batch": True,
            "pause": False, "prompt_cache": True, "batch_preencode": True,
            "quantized": ["int8_qad"],
            "models": list(SUPPORTED_MODELS.keys()),
            "t2v_only_note_en": "Checked-in FastMetal MLX scripts support text-to-video only (no image-to-video).",
            "t2v_only_note_fr": "Les scripts FastMetal MLX officiels gèrent uniquement le texte-vers-vidéo (pas d'image-vers-vidéo).",
        }

    def install_instructions(self) -> dict:
        return {
            "engine": self.name,
            "automatic": False,
            "isolated_repo": str(Path.home() / "AI-ENGINES" / "FastVideo"),
            "commands": [
                "mkdir -p ~/AI-ENGINES/models/fastmetal && cd ~/AI-ENGINES",
                "git clone https://github.com/hao-ai-lab/FastVideo.git && cd FastVideo",
                "uv venv --python 3.12 .venv && source .venv/bin/activate",
                "uv pip install -e '.[mlx]'",
                "# 1.3B (~13.4 Go complet, DiT 1.5 Go, Apache-2.0): hf download FastVideo/FastMetal-1.3B-QAD --local-dir ~/AI-ENGINES/models/fastmetal/FastMetal-1.3B-QAD",
                "# 5B (~19.5 Go complet, DiT 5.3 Go, Apache-2.0):   hf download FastVideo/FastMetal-5B-QAD --local-dir ~/AI-ENGINES/models/fastmetal/FastMetal-5B-QAD",
            ],
            "note_en": ("Existing installations in ~/AI-ENGINES/FastVideo or ~/vyrola-engines/FastVideo are reused automatically. "
                        "Full checkpoint sizes include the ~11.4 GB UMT5-XXL text encoder."),
            "note_fr": ("Les installations existantes dans ~/AI-ENGINES/FastVideo ou ~/vyrola-engines/FastVideo sont réutilisées automatiquement. "
                        "Les tailles complètes incluent l'encodeur texte UMT5-XXL (~11,4 Go)."),
        }

    def resolve_model_root(self, model_key: str) -> str:
        explicit = os.environ.get("VYROLA_FASTMETAL_MODEL", "").strip()
        if explicit:
            p = Path(explicit).expanduser()
            if verify_checkpoint_dir(p)["valid"]:
                return str(p)
        spec = SUPPORTED_MODELS.get(model_key, SUPPORTED_MODELS["fastmetal_1_3b"])
        slug = spec["repo"].split("/")[-1].lower()
        scanned = [m for m in scan_local_models() if m["valid"]]
        for m in scanned:
            if m["name"].lower() == slug or slug in m["name"].lower():
                return m["path"]
        return scanned[0]["path"] if scanned else ""

    def _resolve_model_root(self, model_key: str) -> str:
        return self.resolve_model_root(model_key)

    def build_command(
        self,
        request: GenerationRequest,
        *,
        model_root: str,
        model_key: str = "fastmetal_1_3b",
        python_exe: str = "python",
        script_path: str = "",
        fast_rife: bool | None = None,
        fast_factor: int = 2,
        metrics_json: str = "",
        prompt_embeds_cache: str = "",
        ram_gb: float = 0.0,
        decode_backend: str = "taehv",
        compile_dit: bool = True,
        text_encoder_device: str = "",
        pressure_level: str = "",
        free_ram_pct: float | None = None,
        swap_used_mb: float = 0.0,
    ) -> list[str]:
        """Build the exact upstream MLX script invocation (unit-testable on any OS)."""
        if "fastwan" in Path(model_root).name.lower():
            raise ValueError(
                "CUDA FastWan checkpoints cannot run on FastMetal MLX — use a FastMetal-*-QAD checkpoint instead."
            )
        spec = SUPPORTED_MODELS.get(model_key, SUPPORTED_MODELS["fastmetal_1_3b"])
        opts = dict(request.engine_options or {})
        effective_pressure = (pressure_level or "normal").strip().lower()
        plan = plan_fastmetal_run(
            request, ram_gb=ram_gb, model_key=model_key,
            pressure_level=effective_pressure, free_ram_pct=free_ram_pct, swap_used_mb=swap_used_mb,
        )
        width, height = plan["width"], plan["height"]
        fps = plan["fps"]
        num_frames = plan["num_frames"]
        out_path = str(Path(request.output or "fastmetal-out.mp4").resolve())
        script = script_path or spec["script"]
        supported_flags = inspect_script_flags(script)
        backend = str(opts.get("decode_backend") or decode_backend or plan["decode_backend"] or "taehv")
        if backend not in ("taehv", "taehv-torch", "wan-vae"):
            backend = "taehv"

        if fast_rife is None:
            fast_rife = bool(plan["fast_rife"])
        # Respect explicit compile_dit=False, explicit opts['compile'], or pressure-driven disable.
        if "compile" in opts:
            use_compile = bool(opts["compile"])
        elif not compile_dit:
            use_compile = False
        elif pressure_level:
            use_compile = bool(plan["compile_dit"])
        else:
            use_compile = True

        def _flag_ok(flag: str) -> bool:
            return (not supported_flags) or (flag in supported_flags)

        if spec["script"] == "mlx_wan22_generate.py":
            if backend == "taehv-torch":
                backend_5b = "taehv-torch"
            elif backend == "wan-vae":
                backend_5b = "wan-vae"
            else:
                backend_5b = "taehv"
            te_dev = str(opts.get("text_encoder_device") or text_encoder_device or spec["text_encoder_device"])
            if te_dev not in ("auto", "cpu", "mps"):
                te_dev = "cpu"
            cmd = [
                python_exe, script,
                "--mlx-checkpoint", model_root,
                "--text-encoder-root", model_root,
                "--vae-root", str(Path(model_root) / "vae"),
                "--prompt", request.prompt,
                "--height", str(height),
                "--width", str(width),
                "--num-frames", str(num_frames),
                "--fps", str(fps),
                "--flow-shift", str(spec["flow_shift"]),
                "--decode-backend", backend_5b,
                "--text-encoder-device", te_dev,
                "--prompt-cache",
                "--output-path", out_path,
            ]
            if use_compile and _flag_ok("--compile"):
                cmd.append("--compile")
            if prompt_embeds_cache and _flag_ok("--prompt-embeds-cache"):
                cmd += ["--prompt-embeds-cache", prompt_embeds_cache]
            if metrics_json and _flag_ok("--metrics-json"):
                cmd += ["--metrics-json", metrics_json]
            if request.seed:
                cmd += ["--seed", str(int(request.seed))]
            if fast_rife and not opts.get("already_interpolated") and _flag_ok("--fast"):
                cmd += ["--fast", "--fast-factor", str(max(2, int(opts.get("fast_factor", fast_factor))))]
            # Fast Spatial & REFINE stay OFF unless explicitly requested in expert options.
            if opts.get("refine") is True and _flag_ok("--refine"):
                cmd.append("--refine")
            elif opts.get("fast_spatial") is True and _flag_ok("--fast-spatial"):
                cmd.append("--fast-spatial")
        else:
            backend_21 = "wan-vae" if backend == "wan-vae" else "taehv"
            cmd = [
                python_exe, script,
                "--model-root", model_root,
                "--mlx-checkpoint", model_root,
                "--prompt", request.prompt,
                "--height", str(height),
                "--width", str(width),
                "--num-frames", str(num_frames),
                "--num-inference-steps", str(spec["steps"]),
                "--flow-shift", str(spec["flow_shift"]),
                "--fps", str(fps),
                "--decode-backend", backend_21,
                "--prompt-cache",
                "--output-path", out_path,
            ]
            if not use_compile and _flag_ok("--no-mlx-compile"):
                cmd.append("--no-mlx-compile")
            if opts.get("prompt_encode_mode") in ("inline", "subprocess") and _flag_ok("--prompt-encode-mode"):
                cmd += ["--prompt-encode-mode", str(opts["prompt_encode_mode"])]
            elif 0 < ram_gb < 20.0 and _flag_ok("--prompt-encode-mode"):
                # Subprocess cleanly releases PyTorch/UMT5 memory before loading MLX DiT on 16 GB Macs.
                cmd += ["--prompt-encode-mode", "subprocess"]
            if 0 < ram_gb < 20.0 and effective_pressure == "critical" and _flag_ok("--mlx-cache-limit-gib"):
                cmd += ["--mlx-cache-limit-gib", "1.0"]
            if prompt_embeds_cache and _flag_ok("--prompt-embeds-cache"):
                cmd += ["--prompt-embeds-cache", prompt_embeds_cache]
            if metrics_json and _flag_ok("--metrics-json"):
                cmd += ["--metrics-json", metrics_json]
            if request.seed:
                cmd += ["--seed", str(int(request.seed))]
            if fast_rife and not opts.get("already_interpolated") and _flag_ok("--fast"):
                cmd += ["--fast", "--fast-factor", str(max(2, int(opts.get("fast_factor", fast_factor))))]
            if opts.get("refine") is True and _flag_ok("--refine"):
                cmd.append("--refine")
            elif opts.get("fast_spatial") is True and _flag_ok("--fast-spatial"):
                cmd.append("--fast-spatial")
        return cmd

    def generate(self, request: GenerationRequest, *, model_key: str = "",
                 fast_rife: bool | None = None, timeout: float = 3600.0) -> GenerationResult:
        status = self.detect()
        if not status.installed:
            return GenerationResult(ok=False, engine=self.name,
                                    message_en=status.detail_en, message_fr=status.detail_fr)
        if request.start_image and request.start_image.strip():
            return GenerationResult(
                ok=False, engine=self.name,
                message_en=("FastMetal MLX checked-in scripts support text-to-video only. "
                            "Remove the source image, or use Phosphene / FFmpeg camera motion for image-to-video."),
                message_fr=("Les scripts FastMetal MLX officiels ne gèrent que le texte-vers-vidéo. "
                            "Retirez l'image source, ou utilisez Phosphene / FFmpeg pour animer une image."),
            )
        # Mutual exclusion: unload persistent mflux weights before starting FastMetal.
        try:
            from ..magic_image_engine import release_for_heavy_video
            release_for_heavy_video()
        except Exception:                                     # noqa: BLE001
            pass
        from mmv.nexora.resources import memory_pressure, process_rss_mb, total_ram_gb
        ram = total_ram_gb()
        mp = memory_pressure()
        pressure_lvl = str(mp.get("level") or "normal")
        free_pct = mp.get("free_ram_pct")
        swap_mb = float(mp.get("swap_used_mb") or 0.0)
        plan = plan_fastmetal_run(
            request, ram_gb=ram, available_models=status.models,
            pressure_level=pressure_lvl, free_ram_pct=free_pct,
            swap_used_mb=swap_mb, model_key=model_key,
        )
        chosen_key = plan["model_key"]
        model_root = self.resolve_model_root(chosen_key)
        if not model_root:
            return GenerationResult(
                ok=False, engine=self.name,
                message_en="No verified local FastMetal-QAD checkpoint found (no auto-download).",
                message_fr="Aucun checkpoint FastMetal-QAD local vérifié trouvé (aucun téléchargement automatique).",
            )
        # Align key/script with the actual checkpoint directory resolved on disk.
        chosen_key = _model_key_from_path(model_root)
        spec = SUPPORTED_MODELS[chosen_key]
        plan = plan_fastmetal_run(
            request, ram_gb=ram, available_models=status.models,
            pressure_level=pressure_lvl, free_ram_pct=free_pct,
            swap_used_mb=swap_mb, model_key=chosen_key,
        )
        if ram and ram < spec["min_ram_gb"] - 1.0:
            return GenerationResult(
                ok=False, engine=self.name,
                message_en=f"{chosen_key} requires {spec['min_ram_gb']:.0f} GB unified memory (detected {ram:.0f} GB).",
                message_fr=f"{chosen_key} nécessite {spec['min_ram_gb']:.0f} Go de mémoire unifiée ({ram:.0f} Go détectés).",
            )
        repo = find_repo()
        py = find_venv_python(repo)
        script = find_script(repo, spec["script"])
        if not repo or not py or not script:
            return GenerationResult(
                ok=False, engine=self.name,
                message_en=f"Missing FastMetal script {spec['script']} — clone FastVideo with `uv pip install -e '.[mlx]'`.",
                message_fr=f"Script FastMetal {spec['script']} introuvable — clonez FastVideo avec `uv pip install -e '.[mlx]'`.",
            )
        out_path = Path(request.output or (Path.cwd() / f"fastmetal-{uuid.uuid4().hex[:8]}.mp4"))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        request.output = str(out_path)
        width, height = plan["width"], plan["height"]

        metrics_fd, metrics_file = tempfile.mkstemp(prefix="vyrola-fm-metrics-", suffix=".json")
        os.close(metrics_fd)
        cmd = self.build_command(
            request, model_root=model_root, model_key=chosen_key,
            python_exe=str(py), script_path=str(script),
            fast_rife=fast_rife, metrics_json=metrics_file, ram_gb=ram,
            pressure_level=pressure_lvl, free_ram_pct=free_pct, swap_used_mb=swap_mb,
        )
        env = dict(os.environ)
        # Never allow silent Hugging Face downloads when running against verified local weights.
        env.setdefault("HF_HUB_OFFLINE", "1")
        env.setdefault("TRANSFORMERS_OFFLINE", "1")
        env.setdefault("TOKENIZERS_PARALLELISM", "false")
        env["PYTHONUNBUFFERED"] = "1"

        job_id = f"fm-{uuid.uuid4().hex[:8]}"
        started = time.monotonic()
        opts = dict(request.engine_options or {})
        env_worker = os.environ.get("VYROLA_FASTMETAL_WORKER", "1").strip().lower() not in ("0", "false", "no", "off")
        if "use_worker" in opts:
            want_worker = bool(opts["use_worker"])
        elif str(opts.get("backend") or "").strip().lower() in ("subprocess", "lota", "subprocess_lota"):
            want_worker = False
        else:
            want_worker = env_worker
        if opts.get("experimental_i2v_first_frame") and not opts.get("allow_experimental_i2v"):
            want_worker = False

        compile_used = "--compile" in cmd or (spec["family"] == "wan21" and "--no-mlx-compile" not in cmd)
        eff_rife = bool(fast_rife if fast_rife is not None else plan["fast_rife"])
        fallback_warnings: list[str] = []
        execution_mode = "subprocess_lota"
        worker_meta: dict[str, Any] = {}
        worker_ok = False
        worker_log = ""

        if want_worker:
            from .fastmetal_worker import get_fastmetal_worker
            worker = get_fastmetal_worker()
            st_res = worker.start(py, repo=repo, ram_gb=ram or 16.0)
            if st_res.get("ok"):
                with _LOCK:
                    _JOBS[job_id] = {
                        "proc": None, "worker_client": worker, "state": "running", "started": started,
                        "stage": "starting", "phase": "starting",
                        "phase_fr": "Worker persistant FastMetal…",
                        "phase_en": "FastMetal persistent worker…",
                        "pct": 5, "pct_source": "phase_estimate",
                        "step": 0, "steps_total": spec.get("steps", 3),
                        "model_key": chosen_key, "resolution": f"{width}x{height}",
                        "num_frames": plan["num_frames"], "fast_rife": eff_rife,
                        "compile_dit": compile_used, "last_log": "",
                        "adjustments_fr": list(plan["adjustments_fr"]),
                        "adjustments_en": list(plan["adjustments_en"]),
                        "memory_pressure": mp, "execution_mode": "persistent_worker",
                    }
                w_req: dict[str, Any] = {
                    "cmd": "generate",
                    "script_path": str(script),
                    "model_root": model_root,
                    "family": spec["family"],
                    "cwd": str(repo),
                    "cli_args": cmd[2:],
                    "output_path": str(out_path),
                    "fast_rife": eff_rife,
                    "already_interpolated": bool(opts.get("already_interpolated", False)),
                    "allow_download": bool(opts.get("allow_download", False)),
                }
                if opts.get("mlx_memory_limit_gib"):
                    w_req["mlx_memory_limit_gib"] = float(opts["mlx_memory_limit_gib"])
                if opts.get("mlx_cache_limit_gib"):
                    w_req["mlx_cache_limit_gib"] = float(opts["mlx_cache_limit_gib"])
                w_resp = worker.send(w_req, timeout=timeout)
                with _LOCK:
                    worker_cancelled = _JOBS.get(job_id, {}).get("state") == "cancelled"
                if worker_cancelled:
                    Path(metrics_file).unlink(missing_ok=True)
                    return GenerationResult(
                        ok=False, engine=self.name, job_id=job_id,
                        warnings=list(plan["adjustments_fr"]),
                        message_en="FastMetal generation cancelled.",
                        message_fr="Génération FastMetal annulée.",
                    )
                if w_resp.get("ok"):
                    worker_ok = True
                    execution_mode = "persistent_worker"
                    worker_log = str(w_resp.get("log_tail") or "")
                    worker_meta = {
                        "worker_pid": w_resp.get("worker_pid") or st_res.get("pid"),
                        "warm_runtime": bool(w_resp.get("warm_runtime", False)),
                        "dit_resident": bool(w_resp.get("dit_resident", False)),
                        "worker_run_kind": str(w_resp.get("run_kind") or "cold"),
                        "worker_stage_timings": dict(w_resp.get("stage_timings") or {}),
                        "rife_skipped_double": bool(w_resp.get("rife_skipped_double", False)),
                    }
                else:
                    reason = str(w_resp.get("error") or "worker_failed")
                    fallback_warnings.append(
                        f"Worker persistant FastMetal indisponible ({reason}) — repli automatique sur le moteur sous-processus Lot A."
                    )
                    execution_mode = "subprocess_fallback_lota"
                    if reason not in ("script_missing_main",):
                        worker.stop()
            else:
                reason = str(st_res.get("error") or "startup_failed")
                fallback_warnings.append(
                    f"Démarrage du worker persistant impossible ({reason}) — repli automatique sur le sous-processus Lot A."
                )
                execution_mode = "subprocess_fallback_lota"

        if worker_ok:
            elapsed = round(time.monotonic() - started, 3)
            clean_err, warnings = filter_stderr_warnings(worker_log)
            if plan["adjustments_fr"]:
                warnings = list(plan["adjustments_fr"]) + warnings
            stdout, stderr = worker_log, ""
            proc_rc = 0
        else:
            started_sub = time.monotonic()
            proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, bufsize=1, cwd=str(repo), env=env, start_new_session=True,
            )
            with _LOCK:
                _JOBS[job_id] = {
                    "proc": proc, "worker_client": None, "state": "running", "started": started_sub,
                    "stage": "starting",
                    "phase": "starting",
                    "phase_fr": "Initialisation FastMetal…",
                    "phase_en": "Starting FastMetal…",
                    "pct": 2,
                    "pct_source": "phase_estimate",
                    "step": 0, "steps_total": spec.get("steps", 3),
                    "model_key": chosen_key,
                    "resolution": f"{width}x{height}",
                    "num_frames": plan["num_frames"],
                    "fast_rife": eff_rife,
                    "compile_dit": compile_used,
                    "last_log": "",
                    "adjustments_fr": list(plan["adjustments_fr"]),
                    "adjustments_en": list(plan["adjustments_en"]),
                    "memory_pressure": mp,
                    "execution_mode": execution_mode,
                }

            stdout_lines: list[str] = []
            stderr_lines: list[str] = []

            def _read_stdout() -> None:
                if not proc.stdout:
                    return
                for raw_line in proc.stdout:
                    line = raw_line.rstrip("\r\n")
                    stdout_lines.append(line)
                    if len(stdout_lines) > 400:
                        del stdout_lines[:100]
                    parsed = parse_fastmetal_log_line(line)
                    with _LOCK:
                        entry = _JOBS.get(job_id)
                        if not entry:
                            continue
                        if line.strip():
                            entry["last_log"] = line.strip()[:200]
                        if parsed:
                            entry.update(parsed)

            def _read_stderr() -> None:
                if not proc.stderr:
                    return
                for raw_line in proc.stderr:
                    stderr_lines.append(raw_line.rstrip("\r\n"))
                    if len(stderr_lines) > 600:
                        del stderr_lines[:200]

            t_out = threading.Thread(target=_read_stdout, daemon=True)
            t_err = threading.Thread(target=_read_stderr, daemon=True)
            t_out.start()
            t_err.start()
            try:
                proc.wait(timeout=timeout)
                t_out.join(timeout=5.0)
                t_err.join(timeout=5.0)
            except subprocess.TimeoutExpired:
                self.stop(job_id)
                t_out.join(timeout=2.0)
                t_err.join(timeout=2.0)
                with _LOCK:
                    _JOBS[job_id]["state"] = "failed"
                Path(metrics_file).unlink(missing_ok=True)
                return GenerationResult(ok=False, engine=self.name, job_id=job_id,
                                        message_en=f"FastMetal timed out after {timeout:.0f}s.",
                                        message_fr=f"FastMetal a dépassé le délai de {timeout:.0f} s.")
            stdout = "\n".join(stdout_lines)
            stderr = "\n".join(stderr_lines)
            proc_rc = int(proc.returncode or 0)
            elapsed = round(time.monotonic() - started, 3)
            clean_err, warnings = filter_stderr_warnings(stderr)
            warnings = fallback_warnings + list(plan["adjustments_fr"]) + warnings
            with _LOCK:
                was_cancelled = _JOBS.get(job_id, {}).get("state") == "cancelled"
                compile_used = bool(_JOBS.get(job_id, {}).get("compile_dit", False))
            if was_cancelled:
                Path(metrics_file).unlink(missing_ok=True)
                return GenerationResult(ok=False, engine=self.name, job_id=job_id,
                                        warnings=warnings,
                                        message_en="FastMetal generation cancelled.",
                                        message_fr="Génération FastMetal annulée.")
        raw_metrics: dict[str, Any] = {}
        try:
            mpath = Path(metrics_file)
            if mpath.is_file() and mpath.stat().st_size > 2:
                raw_metrics = json.loads(mpath.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw_metrics = {}
        finally:
            Path(metrics_file).unlink(missing_ok=True)

        if proc_rc != 0 or not out_path.is_file() or out_path.stat().st_size < 1024:
            with _LOCK:
                _JOBS[job_id]["state"] = "failed"
            err = (clean_err or stdout or f"exit {proc_rc}").strip()[-500:]
            return GenerationResult(ok=False, engine=self.name, job_id=job_id,
                                    warnings=warnings,
                                    message_en=f"FastMetal failed: {err}",
                                    message_fr=f"Échec FastMetal : {err}")

        measured = parse_fastmetal_metrics(raw_metrics, wall_seconds=elapsed,
                                           model_key=chosen_key, rss_mb=process_rss_mb())
        measured["execution_mode"] = execution_mode
        if worker_meta:
            measured.update(worker_meta)
        parsed_stages = parse_stage_timings(f"{stdout}\n{stderr}")
        if worker_meta.get("worker_stage_timings"):
            parsed_stages = {**worker_meta["worker_stage_timings"], **parsed_stages}
        measured["stage_timings"] = parsed_stages
        measured["num_frames"] = int(raw_metrics.get("target_frames") or plan["num_frames"])
        measured["compile_enabled"] = compile_used
        measured["output_resolution"] = f"{raw_metrics.get('width', width)}x{raw_metrics.get('height', height)}"
        measured["peak_swap_mb"] = round(swap_mb, 1)
        if free_pct is not None:
            measured["free_ram_pct"] = round(float(free_pct), 1)
        measured["adjustments_fr"] = list(plan["adjustments_fr"])
        measured["adjustments_en"] = list(plan["adjustments_en"])
        cache_hit = measured.get("prompt_cache_hit")
        with _LOCK:
            _JOBS[job_id]["state"] = "done"
            _JOBS[job_id]["phase"] = "done"
            _JOBS[job_id]["phase_fr"] = "Terminé"
            _JOBS[job_id]["phase_en"] = "Done"
            _JOBS[job_id]["pct"] = 100
            _JOBS[job_id]["elapsed_sec"] = elapsed
            _JOBS[job_id]["output"] = str(out_path)
            _JOBS[job_id]["measured"] = measured
        return GenerationResult(
            ok=True, engine=self.name, job_id=job_id,
            outputs=[str(out_path)], motion_kind="ai",
            seconds=request.seconds,
            resolution=f"{raw_metrics.get('width', width)}x{raw_metrics.get('height', height)}",
            measured=measured, cache_hit=cache_hit, warnings=warnings,
            message_en=f"Generated with FastMetal ({chosen_key}) in {elapsed:.1f}s (wall).",
            message_fr=f"Généré avec FastMetal ({chosen_key}) en {elapsed:.1f} s (total).",
        )

    def unload(self) -> dict:
        """Stop the persistent FastMetal worker and release unified memory."""
        from .fastmetal_worker import get_fastmetal_worker
        stopped = get_fastmetal_worker().stop()
        return {"ok": True, "engine": self.name, "unloaded": True, "worker_stopped": stopped}

    def progress(self, job_id: str) -> dict:
        with _LOCK:
            entry = _JOBS.get(job_id)
            if not entry:
                return {"active": False, "state": "unknown", "job_id": job_id}
            return _format_job_snapshot(job_id, entry)

    def stop(self, job_id: str) -> bool:
        with _LOCK:
            entry = _JOBS.get(job_id)
            if not entry:
                return False
            proc = entry.get("proc")
            worker = entry.get("worker_client")
            entry["state"] = "cancelled"
            entry["phase"] = "cancelled"
            entry["phase_fr"] = "Annulé"
            entry["phase_en"] = "Cancelled"
        if worker is not None:
            return bool(worker.stop())
        if proc and proc.poll() is None:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                return True
            except OSError:
                try:
                    proc.terminate()
                    return True
                except OSError:
                    return False
        return False


def parse_stage_timings(log_text: str) -> dict[str, float]:
    """Extract genuine per-stage durations (seconds) from FastVideo stdout/stderr logs."""
    out: dict[str, float] = {}
    if not log_text:
        return out
    patterns = (
        ("text_encoder_load", r"(?:text[ _]encoder|umt5)[^\n]*?load(?:ed|ing)?[^\n0-9]*([0-9]+(?:\.[0-9]+)?)\s*s\b"),
        ("prompt_encode", r"prompt\s+encod(?:e|ed|ing)[^\n0-9]*([0-9]+(?:\.[0-9]+)?)\s*s\b"),
        ("dit_load", r"(?:dit|transformer)[^\n]*?load(?:ed|ing)?[^\n0-9]*([0-9]+(?:\.[0-9]+)?)\s*s\b"),
        ("mlx_compile", r"(?:mlx[ _])?compil(?:e|ed|ation)[^\n0-9]*([0-9]+(?:\.[0-9]+)?)\s*s\b"),
        ("denoise", r"denois(?:e|ed|ing)[^\n0-9]*([0-9]+(?:\.[0-9]+)?)\s*s\b"),
        ("vae_decode", r"(?:vae|taehv)[^\n]*?decod(?:e|ed|ing)[^\n0-9]*([0-9]+(?:\.[0-9]+)?)\s*s\b"),
        ("rife", r"rife(?:[\s_-]*\d+x)?[^\n0-9]*([0-9]+(?:\.[0-9]+)?)\s*s\b"),
        ("upscale", r"upscal(?:e|ed|ing)[^\n0-9]*([0-9]+(?:\.[0-9]+)?)\s*s\b"),
        ("disk_write", r"(?:saved|wrote|write|export)[^\n0-9]*([0-9]+(?:\.[0-9]+)?)\s*s\b"),
    )
    low = log_text.lower()
    for key, pat in patterns:
        m = re.search(pat, low)
        if m:
            try:
                out[key] = round(float(m.group(1)), 4)
            except ValueError:
                pass
    if "mlx_compile" in out and "compile" not in out:
        out["compile"] = out["mlx_compile"]
    return out


def compare_installed_models(*, ram_gb: float = 0.0) -> list[dict[str, Any]]:
    """Compare FastMetal-QAD 1.3B / 5B / 14B specs against installed local checkpoints & RAM."""
    scanned = {(_model_key_from_path(m["path"])): m for m in scan_local_models()}
    rows: list[dict[str, Any]] = []
    for key, spec in SUPPORTED_MODELS.items():
        loc = scanned.get(key)
        fits = (ram_gb <= 0) or (ram_gb + 0.5 >= float(spec["min_ram_gb"]))
        rows.append({
            "model_key": key,
            "repo": spec["repo"],
            "family": spec["family"],
            "script": spec["script"],
            "license": spec["license"],
            "approx_dit_gb": spec["approx_dit_gb"],
            "approx_total_gb": spec["approx_total_gb"],
            "min_ram_gb": spec["min_ram_gb"],
            "default_size": list(spec["default_size"]),
            "m2_balanced_size": list(spec["m2_balanced_size"]),
            "fps": spec["fps"],
            "steps": spec["steps"],
            "supports_i2v_official": False,
            "installed": bool(loc and loc.get("valid")),
            "local_path": loc["path"] if loc else "",
            "fits_ram": fits,
            "note_fr": spec["note_fr"],
            "note_en": spec["note_en"],
        })
    return rows


def stop_all_active() -> int:
    """Stop every currently running FastMetal subprocess and persistent worker (used on user cancel)."""
    with _LOCK:
        running_ids = [jid for jid, e in _JOBS.items() if e.get("state") == "running"]
    eng = FastMetalEngine()
    stopped = 0
    for jid in running_ids:
        if eng.stop(jid):
            stopped += 1
    try:
        from .fastmetal_worker import stop_fastmetal_worker
        if stop_fastmetal_worker():
            stopped += 1
    except Exception:                                         # noqa: BLE001
        pass
    return stopped


def _format_job_snapshot(job_id: str, entry: dict) -> dict:
    state = entry.get("state", "unknown")
    elapsed = round(time.monotonic() - entry["started"], 1) if state == "running" else float(entry.get("elapsed_sec", 0.0))
    return {
        "active": state == "running",
        "engine": "fastmetal",
        "job_id": job_id,
        "state": state,
        "phase": entry.get("phase", state),
        "phase_fr": entry.get("phase_fr", "En cours…"),
        "phase_en": entry.get("phase_en", "Running…"),
        "pct": entry.get("pct"),
        "pct_source": entry.get("pct_source", "phase_estimate"),
        "step": entry.get("step", 0),
        "steps_total": entry.get("steps_total", 3),
        "elapsed_sec": elapsed,
        "model_key": entry.get("model_key", ""),
        "resolution": entry.get("resolution", ""),
        "num_frames": entry.get("num_frames"),
        "fast_rife": entry.get("fast_rife", False),
        "compile_dit": entry.get("compile_dit", False),
        "cache_hit": entry.get("cache_hit"),
        "last_log": entry.get("last_log", ""),
        "adjustments_fr": list(entry.get("adjustments_fr") or []),
        "adjustments_en": list(entry.get("adjustments_en") or []),
        "memory_pressure": entry.get("memory_pressure") or {},
    }


def active_job() -> dict | None:
    """Return the most recent running FastMetal job snapshot, or ``None`` when idle."""
    with _LOCK:
        running = [(jid, e) for jid, e in _JOBS.items() if e.get("state") == "running"]
        if not running:
            return None
        jid, entry = max(running, key=lambda pair: pair[1].get("started", 0.0))
        return _format_job_snapshot(jid, entry)


def parse_fastmetal_log_line(line: str) -> dict[str, Any] | None:
    """Parse real flushed stdout lines from FastVideo's MLX scripts into phase updates."""
    s = (line or "").strip()
    if not s:
        return None
    m_fast = re.search(r"generating\s+(\d+)\s+frames,\s*RIFE\s+(\d+)x\s*->\s*(\d+)", s, re.I)
    if m_fast:
        return {
            "phase": "fast_plan",
            "phase_fr": f"Plan RIFE {m_fast.group(2)}× ({m_fast.group(1)} → {m_fast.group(3)} images)…",
            "phase_en": f"RIFE {m_fast.group(2)}x plan ({m_fast.group(1)} → {m_fast.group(3)} frames)…",
            "pct": 6, "pct_source": "phase_estimate",
        }
    m_pe = re.search(r"prompt encoded.*?in\s+([\d.]+)s|Prompt encode time:\s*([\d.]+)s", s, re.I)
    if m_pe:
        dt = float(m_pe.group(1) or m_pe.group(2))
        hit = dt < 1.5
        return {
            "phase": "prompt_encoded",
            "cache_hit": hit,
            "phase_fr": f"Prompt chargé depuis le cache ({dt:.1f} s)" if hit else f"Prompt encodé ({dt:.1f} s) — chargement DiT…",
            "phase_en": f"Prompt loaded from cache ({dt:.1f}s)" if hit else f"Prompt encoded ({dt:.1f}s) — loading DiT…",
            "pct": 20, "pct_source": "phase_estimate",
        }
    if re.search(r"encoding prompt|loading text encoder", s, re.I):
        return {
            "phase": "prompt_encode",
            "phase_fr": "Encodage du prompt (UMT5)…",
            "phase_en": "Encoding prompt (UMT5)…",
            "pct": 10, "pct_source": "phase_estimate",
        }
    m_dit = re.search(r"DiT loaded in\s+([\d.]+)s|MLX DiT load time:\s*([\d.]+)s", s, re.I)
    if m_dit:
        dt = float(m_dit.group(1) or m_dit.group(2))
        return {
            "phase": "denoise",
            "phase_fr": f"Modèle DiT chargé ({dt:.1f} s) — débruitage MLX…",
            "phase_en": f"DiT loaded ({dt:.1f}s) — MLX denoising…",
            "pct": 30, "pct_source": "phase_estimate",
        }
    m_step = re.search(r"denoise step\s+(\d+)\s*/\s*(\d+)", s, re.I)
    if m_step:
        cur, tot = int(m_step.group(1)), max(1, int(m_step.group(2)))
        return {
            "phase": "denoise", "step": cur, "steps_total": tot,
            "phase_fr": f"Débruitage étape {cur}/{tot}…",
            "phase_en": f"Denoising step {cur}/{tot}…",
            "pct": min(80, 30 + round(50 * cur / tot)),
            "pct_source": "step_exact",
        }
    if re.search(r"stage-2 steps|refine", s, re.I) and "5B" in s:
        return {
            "phase": "refine",
            "phase_fr": "Passe de raffinement stage 2…",
            "phase_en": "Stage-2 refinement pass…",
            "pct": 74, "pct_source": "phase_estimate",
        }
    m_den = re.search(r"denoise\s+\d+\s+steps in\s+([\d.]+)s|MLX denoise time:\s*([\d.]+)s", s, re.I)
    if m_den:
        dt = float(m_den.group(1) or m_den.group(2))
        return {
            "phase": "decode",
            "phase_fr": f"Débruitage terminé ({dt:.1f} s) — décodage vidéo…",
            "phase_en": f"Denoising done ({dt:.1f}s) — decoding video…",
            "pct": 82, "pct_source": "phase_estimate",
        }
    m_dec = re.search(r"decoded via\s+\S+\s+in\s+([\d.]+)s|Decode/export time:\s*([\d.]+)s", s, re.I)
    if m_dec:
        dt = float(m_dec.group(1) or m_dec.group(2))
        return {
            "phase": "post",
            "phase_fr": f"Décodage terminé ({dt:.1f} s) — post-traitement / RIFE…",
            "phase_en": f"Decoded ({dt:.1f}s) — post-process / RIFE…",
            "pct": 92, "pct_source": "phase_estimate",
        }
    if re.search(r"Post-decode|RIFE.*time:", s, re.I):
        return {
            "phase": "finalizing",
            "phase_fr": "Finalisation du fichier MP4…",
            "phase_en": "Finalizing MP4 file…",
            "pct": 97, "pct_source": "phase_estimate",
        }
    return None


def parse_fastmetal_metrics(raw: dict[str, Any], *, wall_seconds: float,
                            model_key: str, rss_mb: float = 0.0) -> dict[str, Any]:
    """Normalize separate FastMetal metrics (never mixing MLX peak with total RAM,
    and flagging whether the prompt hit the persistent embedding cache)."""
    text_encode = raw.get("prompt_encode_s")
    dit_load = raw.get("dit_load_s") if "dit_load_s" in raw else raw.get("mlx_dit_load_s")
    denoise = raw.get("denoise_s") if "denoise_s" in raw else raw.get("mlx_denoise_s")
    decode = raw.get("decode_s") if "decode_s" in raw else raw.get("decode_export_s")
    rife = raw.get("rife_s") if "rife_s" in raw else raw.get("rife_interpolate_s")
    internal = raw.get("wall_total_s") if "wall_total_s" in raw else raw.get("total_s")
    peak_gib = raw.get("peak_gib")
    if peak_gib is None and raw.get("mlx_denoise_peak_bytes"):
        peak_gib = round(float(raw["mlx_denoise_peak_bytes"]) / (1024 ** 3), 3)
    # Heuristic cache-hit indicator when upstream script does not emit a boolean:
    # A full UMT5-XXL load+encode takes many seconds; reading a cached .npy is < 1.5s.
    cache_hit: bool | None = None
    if text_encode is not None:
        cache_hit = float(text_encode) < 1.5
    return {
        "model_key": model_key,
        "text_encode_seconds": round(float(text_encode), 3) if text_encode is not None else None,
        "dit_load_seconds": round(float(dit_load), 3) if dit_load is not None else None,
        "denoise_seconds": round(float(denoise), 3) if denoise is not None else None,
        "decode_seconds": round(float(decode), 3) if decode is not None else None,
        "rife_seconds": round(float(rife), 3) if rife is not None else None,
        "internal_total_seconds": round(float(internal), 3) if internal is not None else None,
        "wall_clock_seconds": round(float(wall_seconds), 3),
        "total_seconds": round(float(wall_seconds), 3),
        "peak_mlx_gib": round(float(peak_gib), 3) if peak_gib is not None else None,
        "peak_rss_mb": round(float(rss_mb), 1) if rss_mb else None,
        "memory_note": "peak_mlx_gib is MLX active GPU buffer peak only, NOT total macOS RAM usage.",
        "prompt_cache_hit": cache_hit,
        "run_kind": "cached_prompt" if cache_hit is True else ("new_prompt" if cache_hit is False else "unknown"),
        "decode_backend": raw.get("decode_backend", "taehv"),
        "rife_enabled": bool(raw.get("fast")),
        "spatial_mode": raw.get("spatial_mode", "off"),
    }
