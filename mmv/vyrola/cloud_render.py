"""Optional hybrid cloud render module (Chantier 4 — OFF by default).

- Default mode is strictly ``100 % local``.
- When explicitly enabled by the user: preview locally in TURBO, send final
  PREMIUM render scenes to the user's own rented GPU (RunPod, see docs/RUNPOD.md).
- Idempotent resume keyed by project_id + remaining DAG scene IDs (already
  completed scenes are never re-queued or re-billed).
- Strict consent gate: shows estimated cost + exact data sent + cancel button;
  refuses any job unless ``enabled=True`` and ``explicit_consent=True``.
- API keys are stored locally in ``<home>/vyrola/.cloud-secret`` (0600 on POSIX)
  or read from ``RUNPOD_API_KEY`` env var — NEVER returned in responses, NEVER
  written to logs, job files or Git.
- NO user accounts, NO payments, NEVER exposes VYROLA to the Internet.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.parse
from pathlib import Path
from typing import Any

from mmv.storage import read_json, write_json

GPU_TIERS: dict[str, dict[str, Any]] = {
    "rtx_4090_24gb": {"label": "RTX 4090 (24 Go)", "indicative_usd_hr": 0.69, "est_min_per_5s_scene": 1.2},
    "a40_48gb": {"label": "A40 (48 Go)", "indicative_usd_hr": 0.44, "est_min_per_5s_scene": 1.8},
    "l40s_48gb": {"label": "L40S (48 Go)", "indicative_usd_hr": 1.14, "est_min_per_5s_scene": 0.9},
    "a100_80gb": {"label": "A100 (80 Go)", "indicative_usd_hr": 1.89, "est_min_per_5s_scene": 0.7},
}

DEFAULT_SETTINGS = {
    "enabled": False,
    "provider": "runpod",
    "pod_url": "",
    "gpu_tier": "rtx_4090_24gb",
    "mode": "local_only",
}


def _cfg_path(home: Path) -> Path:
    return Path(home) / "vyrola" / "cloud-settings.json"


def _secret_path(home: Path) -> Path:
    return Path(home) / "vyrola" / ".cloud-secret"


def _jobs_dir(home: Path) -> Path:
    return Path(home) / "vyrola" / "cloud-jobs"


def mask_secret(key: str) -> str:
    s = (key or "").strip()
    if not s:
        return ""
    if len(s) <= 4:
        return "****"
    return f"****{s[-4:]}"


def _read_api_key(home: Path) -> str:
    env_k = os.environ.get("RUNPOD_API_KEY", "").strip()
    if env_k:
        return env_k
    sp = _secret_path(home)
    if sp.is_file():
        try:
            return sp.read_text(encoding="utf-8").strip()
        except OSError:
            return ""
    return ""


def _write_api_key(home: Path, key: str) -> None:
    sp = _secret_path(home)
    sp.parent.mkdir(parents=True, exist_ok=True)
    clean = (key or "").strip()
    if not clean:
        sp.unlink(missing_ok=True)
        return
    sp.write_text(clean + "\n", encoding="utf-8")
    try:
        os.chmod(sp, 0o600)
    except OSError:
        pass


def get_status(home: Path) -> dict[str, Any]:
    raw = read_json(_cfg_path(home)) or {}
    cfg = {**DEFAULT_SETTINGS, **{k: v for k, v in raw.items() if k in DEFAULT_SETTINGS}}
    cfg["enabled"] = bool(cfg.get("enabled", False))
    cfg["mode"] = "hybrid_local_turbo_cloud_premium" if cfg["enabled"] else "local_only"
    key = _read_api_key(home)
    return {
        **cfg,
        "label_fr": "Hybride (aperçu TURBO local · final PREMIUM cloud)" if cfg["enabled"] else "100 % local",
        "key_configured": bool(key),
        "key_masked": mask_secret(key),
        "key_source": "env" if os.environ.get("RUNPOD_API_KEY", "").strip() else ("local_file" if key else "none"),
        "gpu_tiers": GPU_TIERS,
        "exposes_app_to_internet": False,
        "accounts_or_payments": False,
    }


def update_settings(home: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cur = get_status(home)
    enabled = bool(payload.get("enabled", cur["enabled"]))
    tier = str(payload.get("gpu_tier", cur["gpu_tier"])).strip()
    if tier not in GPU_TIERS:
        tier = "rtx_4090_24gb"
    pod_url = str(payload.get("pod_url", cur["pod_url"])).strip()
    if pod_url:
        parsed = urllib.parse.urlparse(pod_url)
        if parsed.scheme not in ("https", "http"):
            raise ValueError("pod_url doit commencer par https:// (recommandé) ou http://.")
    write_json(_cfg_path(home), {
        "enabled": enabled, "provider": "runpod", "pod_url": pod_url, "gpu_tier": tier,
    })
    if "api_key" in payload and payload["api_key"] is not None:
        _write_api_key(home, str(payload["api_key"]))
    return get_status(home)


def estimate_remote_render(
    *, scene_count: int, seconds_per_scene: float = 5.0,
    gpu_tier: str = "rtx_4090_24gb", include_reference_images: bool = False,
) -> dict[str, Any]:
    n = max(1, int(scene_count))
    dur = max(1.0, float(seconds_per_scene))
    tier = GPU_TIERS.get(gpu_tier, GPU_TIERS["rtx_4090_24gb"])
    est_min = round(n * (dur / 5.0) * float(tier["est_min_per_5s_scene"]), 2)
    est_usd = round((est_min / 60.0) * float(tier["indicative_usd_hr"]), 3)
    data_sent = [
        f"{n} prompt(s) texte et paramètres de scène (résolution, seed, durée)",
        "métadonnées de plan DAG (pour reprise idempotente)",
    ]
    if include_reference_images:
        data_sent.append("images de référence explicitement sélectionnées pour la scène (I2V)")
    return {
        "provider": "runpod",
        "gpu_tier": gpu_tier if gpu_tier in GPU_TIERS else "rtx_4090_24gb",
        "gpu_label": tier["label"],
        "scene_count": n,
        "seconds_per_scene": dur,
        "indicative_usd_hr": tier["indicative_usd_hr"],
        "estimated_minutes": est_min,
        "estimated_usd": est_usd,
        "data_sent": data_sent,
        "data_never_sent": ["clés API", "autres projets locaux", "datasets LoRA privés", "historique local"],
        "disclaimer_fr": (
            "Estimation indicative non garantie (les temps GPU réels dépendent du modèle, du téléchargement à froid et du tarif RunPod). "
            "Aucune donnée n'est envoyée sans votre consentement explicite."
        ),
    }


def _job_id_for(project_id: str, scene_ids: list[str], gpu_tier: str) -> str:
    sig = f"{project_id}|{'/'.join(sorted(scene_ids))}|{gpu_tier}"
    return "cld-" + hashlib.sha256(sig.encode("utf-8")).hexdigest()[:12]


def create_or_resume_job(
    home: Path,
    *,
    project_id: str,
    scene_ids: list[str],
    completed_scene_ids: list[str] | None = None,
    seconds_per_scene: float = 5.0,
    gpu_tier: str | None = None,
    explicit_consent: bool = False,
    include_reference_images: bool = False,
) -> dict[str, Any]:
    """Create or idempotently resume a remote PREMIUM job (never stores secrets, never uploads silently)."""
    st = get_status(home)
    if not st["enabled"]:
        raise PermissionError("Le rendu cloud est désactivé (mode 100 % local). Activez-le explicitement dans Paramètres.")
    if not explicit_consent:
        raise PermissionError("Consentement explicite requis avant tout envoi vers RunPod.")
    if not st["key_configured"]:
        raise PermissionError("Aucune clé RUNPOD_API_KEY configurée localement.")
    tier = gpu_tier if (gpu_tier in GPU_TIERS) else st["gpu_tier"]
    all_ids = [str(s) for s in scene_ids if str(s).strip()]
    done_set = {str(s) for s in (completed_scene_ids or [])}
    if not all_ids:
        raise ValueError("Aucune scène à rendre.")
    jid = _job_id_for(project_id, all_ids, tier)
    jpath = _jobs_dir(home) / f"{jid}.json"
    existing = read_json(jpath)
    if existing and existing.get("status") != "cancelled":
        done_set.update(existing.get("completed_scene_ids", []))
    remaining = [s for s in all_ids if s not in done_set]
    est = estimate_remote_render(
        scene_count=max(1, len(remaining)), seconds_per_scene=seconds_per_scene,
        gpu_tier=tier, include_reference_images=include_reference_images,
    ) if remaining else {"estimated_usd": 0.0, "estimated_minutes": 0.0, "data_sent": []}
    record = {
        "job_id": jid,
        "project_id": project_id,
        "provider": "runpod",
        "pod_url": st["pod_url"],
        "gpu_tier": tier,
        "status": "completed" if not remaining else "queued_ready_for_dispatch",
        "resumed": bool(existing),
        "all_scene_ids": all_ids,
        "completed_scene_ids": sorted(done_set),
        "remaining_scene_ids": remaining,
        "estimate": est,
        "consent_recorded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "network_dispatched": False,
        "note_fr": (
            "Toutes les scènes sont déjà terminées (reprise idempotente, 0 $ estimé)."
            if not remaining else
            "Job préparé et prêt pour exécution sur votre Pod RunPod (voir docs/RUNPOD.md). Aucune clé n'est enregistrée dans ce fichier."
        ),
    }
    write_json(jpath, record)
    return record


def cancel_job(home: Path, job_id: str) -> dict[str, Any]:
    jpath = _jobs_dir(home) / f"{job_id}.json"
    rec = read_json(jpath)
    if not rec:
        raise FileNotFoundError(f"Job cloud introuvable : {job_id}")
    rec["status"] = "cancelled"
    rec["cancelled_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    write_json(jpath, rec)
    return rec
