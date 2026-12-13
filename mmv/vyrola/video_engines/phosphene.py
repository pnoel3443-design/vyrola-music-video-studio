"""Phosphene adapter — Apple Silicon local AI video studio (HTTP API).

Contract (Phosphene docs, Dec 2026): one local HTTP server; discovery via
``~/.phosphene/servers/<port>.json`` (newest alive first), ``PHOSPHENE_URL``,
then ports 8198 (Pinokio), 8199 (dev), 8930-8999 (Mac app). ``GET
/agents/info`` reports engines and availability. Jobs queue through the same
endpoints the app uses (``/queue/add``, ``/status``, ``/file``); model licence
acceptance happens in the Phosphene UI (HTTP 451 until accepted) — VYROLA
never accepts a licence on the user's behalf.

Licences: Phosphene app = MIT. Models keep their own licences — **LTX-2.5 is
the EU-usable option**; the MiniMax H3 community licence does NOT cover the
EU / UK / South Korea / US (relevant for a French user).
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from .base import EngineStatus, GenerationRequest, GenerationResult, VideoEngine

DISCLOSURE_EN = "Video rendering provided by Phosphene (MIT, Apple Silicon) when installed."
DISCLOSURE_FR = "Le rendu vidéo est fourni par Phosphene (MIT, Apple Silicon) lorsqu'il est installé."
LICENSE_EN = ("Phosphene code: MIT. Model licences differ: LTX-2.5 usable in the EU; "
              "MiniMax H3 is NOT licensed for the EU/UK/South Korea/US.")
LICENSE_FR = ("Code Phosphene : MIT. Licences des modèles variables : LTX-2.5 utilisable dans l'UE ; "
              "MiniMax H3 n'est PAS licencié pour l'UE/R.-U./Corée du Sud/États-Unis.")


def _candidate_urls() -> list[str]:
    urls: list[str] = []
    explicit = os.environ.get("PHOSPHENE_URL", "").strip()
    if explicit:
        urls.append(explicit.rstrip("/"))
    discovery = Path(os.environ.get("PHOSPHENE_DISCOVERY_DIR", str(Path.home() / ".phosphene" / "servers")))
    if discovery.is_dir():
        records = sorted(discovery.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        for record in records[:6]:
            try:
                data = json.loads(record.read_text(encoding="utf-8"))
                if data.get("url"):
                    urls.append(str(data["url"]).rstrip("/"))
            except (OSError, ValueError):
                continue
    for port in (8198, 8199, *range(8930, 9000)):
        urls.append(f"http://127.0.0.1:{port}")
    seen, ordered = set(), []
    for url in urls:
        if url not in seen:
            seen.add(url)
            ordered.append(url)
    return ordered


def _get(url: str, timeout: float = 3.0) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return json.loads(response.read().decode())
    except (urllib.error.URLError, OSError, ValueError):
        return None


class PhospheneEngine(VideoEngine):
    name = "phosphene"
    label = "Phosphene (Apple Silicon, MLX)"

    def discover(self) -> tuple[str, dict] | tuple[str, None]:
        for url in _candidate_urls():
            info = _get(f"{url}/agents/info", timeout=2.0)
            if isinstance(info, dict) and info.get("app") == "phosphene":
                return url, info
        return "", None

    def detect(self) -> EngineStatus:
        url, info = self.discover()
        if not info:
            mac = os.uname().sysname == "Darwin" if hasattr(os, "uname") else False
            arch = os.uname().machine if hasattr(os, "uname") else ""
            if mac and arch == "arm64":
                return EngineStatus(name=self.name, label=self.label, status="theoretical",
                                    license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                                    disclosure_en=DISCLOSURE_EN, disclosure_fr=DISCLOSURE_FR,
                                    detail_en=("Phosphene is compatible with this Apple Silicon Mac "
                                               "but is not running. Start the Phosphene app to enable "
                                               "local AI video (models are large downloads, never automatic)."),
                                    detail_fr=("Phosphene est compatible avec ce Mac Apple Silicon mais "
                                               "n'est pas lancé. Démarrez l'application Phosphene pour "
                                               "activer la vidéo IA locale (modèles volumineux, jamais "
                                               "téléchargés automatiquement)."))
            return EngineStatus(name=self.name, label=self.label, status="incompatible",
                                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                                detail_en="Phosphene runs on Apple Silicon Macs only.",
                                detail_fr="Phosphene ne fonctionne que sur les Mac Apple Silicon.")
        engines = info.get("engines") or {}
        ready = [name for name, spec in engines.items() if isinstance(spec, dict) and spec.get("available")]
        return EngineStatus(name=self.name, label=self.label, status="installed_untested",
                            installed=True, running=True,
                            version=str(info.get("version", "")), url=url,
                            models=ready,
                            license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                            disclosure_en=DISCLOSURE_EN, disclosure_fr=DISCLOSURE_FR,
                            detail_en=f"Phosphene running at {url} — engines available: {', '.join(ready) or 'none'}.",
                            detail_fr=f"Phosphene actif sur {url} — moteurs disponibles : {', '.join(ready) or 'aucun'}.")

    def capabilities(self) -> dict:
        return {"start_end_frames": True, "extend": True, "audio": True, "lip_sync": True,
                "max_seconds": 60, "batch": True, "pause": False, "keyframes": True}

    def generate(self, request: GenerationRequest) -> GenerationResult:
        url, info = self.discover()
        if not info:
            return GenerationResult(ok=False, engine=self.name,
                                    message_en="Phosphene is not running on this Mac. Start it first.",
                                    message_fr="Phosphene n'est pas lancé sur ce Mac. Démarrez-le d'abord.")
        # Jobs queue through the studio's own endpoints; the exact payload the
        # UI sends is accepted at /queue/add (Phosphene applies its own checks,
        # including licence gates answered with HTTP 451).
        payload = {
            "prompt": request.prompt,
            "seconds": f"{max(2, int(request.seconds))}s",
            "engine": "ltx",                       # EU-safe default (H3 excluded in the EU)
            "quality": "draft" if request.quality == "fast" else "production",
        }
        if request.start_image:
            upload = _get(f"{url}/upload?file={request.start_image}", timeout=30.0)
            payload["image"] = (upload or {}).get("id", "")
        body = json.dumps(payload).encode()
        try:
            http = urllib.request.Request(f"{url}/queue/add", data=body,
                                          headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(http, timeout=30.0) as response:
                data = json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            if exc.code == 451:
                return GenerationResult(ok=False, engine=self.name,
                                        message_en=("A model licence must be accepted inside Phosphene "
                                                    "before rendering (VYROLA never accepts it for you)."),
                                        message_fr=("Une licence de modèle doit être acceptée dans Phosphene "
                                                    "avant le rendu (VYROLA ne l'accepte jamais à votre place)."))
            return GenerationResult(ok=False, engine=self.name,
                                    message_en=f"Phosphene refused the job (HTTP {exc.code}).",
                                    message_fr=f"Phosphene a refusé le travail (HTTP {exc.code}).")
        except (urllib.error.URLError, OSError, ValueError) as exc:
            return GenerationResult(ok=False, engine=self.name,
                                    message_en=f"Phosphene call failed: {exc}",
                                    message_fr=f"Échec de l'appel à Phosphene : {exc}")
        job_id = str(data.get("job_id") or data.get("id") or "")
        return GenerationResult(ok=True, engine=self.name, job_id=job_id,
                                motion_kind="ai", seconds=request.seconds,
                                message_en=f"Queued in Phosphene (job {job_id}).",
                                message_fr=f"File d'attente Phosphene (travail {job_id}).")

    def job_status(self, job_id: str) -> dict:
        url, _ = self.discover()
        if not url:
            return {"state": "unknown"}
        return _get(f"{url}/status?job={job_id}") or {"state": "unknown"}

    def stop(self, job_id: str) -> bool:
        url, _ = self.discover()
        if not url:
            return False
        try:
            request = urllib.request.Request(f"{url}/queue/stop?job={job_id}", method="POST")
            with urllib.request.urlopen(request, timeout=10.0):
                return True
        except (urllib.error.URLError, OSError):
            return False
