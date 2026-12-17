"""Phosphene adapter — Apple Silicon local AI video studio (REAL HTTP API).

Contract (phosphene.video/docs/api/, Dec 2026 — reviewed against the user's
successful reference run: MacBook Air M2 16 GB, Phosphene 5.2.10, LTX 2.5
4-bit 27.5 GB, 1280x720, 5 s, quality "balanced", 9 min 08 s, ~4.1 MB):

- one local HTTP server, form-encoded POST bodies, HTTP/1.0, no auth
  (loopback only). Ports: 8198 (Pinokio), 8199 (dev), 8930-8999 (Mac app),
  ``LTX_PORT`` override; discovery via ``~/.phosphene/servers/<port>.json``.
- ``GET /agents/info``  — app/version/engines availability.
- ``POST /queue/add``   — ``mode`` (t2v|i2v|extend|keyframe|...), ``prompt``,
  ``width``/``height`` (multiples of 32), ``frames`` (``frames % 8 == 1``;
  121 = 5 s @24 fps), ``quality`` (quick|balanced|standard|high), ``seed``,
  ``enhance``, ``image`` (absolute path, required for i2v), ``label``.
  Returns ``{"ok": true, "id": "j-..."}``.
- ``GET /status``       — panel state: ``current.progress`` (pct, phase,
  elapsed_sec, remaining_sec, eta_sec) and ``history[]`` rows with
  ``status`` (done|failed|cancelled|stopped|error), ``elapsed_sec``
  (REAL generation time) and ``output_path``.
- ``POST /stop``        — cancel the running job. ``/queue/pause|resume``.
- HTTP 451 ``licence_required`` — a model licence must be accepted **inside
  Phosphene**; VYROLA NEVER accepts a licence on the user's behalf.

Licences: Phosphene code = MIT. Model weights keep their own licences —
LTX-2.x Community Licence is the EU-usable option; the MiniMax H3 community
licence does NOT cover the EU / UK / South Korea / US. Integration disclosure:
"Video rendering provided by Phosphene (MIT, Apple Silicon) when installed."
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .base import EngineStatus, GenerationRequest, GenerationResult, VideoEngine

DISCLOSURE_EN = "Video rendering provided by Phosphene (MIT, Apple Silicon) when installed."
DISCLOSURE_FR = "Le rendu vidéo est fourni par Phosphene (MIT, Apple Silicon) lorsqu'il est installé."
LICENSE_EN = ("Phosphene code: MIT. Model licences differ: LTX-2.x usable in the EU; "
              "MiniMax H3 is NOT licensed for the EU/UK/South Korea/US.")
LICENSE_FR = ("Code Phosphene : MIT. Licences des modèles variables : LTX-2.5 utilisable dans l'UE ; "
              "MiniMax H3 n'est PAS licencié pour l'UE/R.-U./Corée du Sud/États-Unis.")

TERMINAL_STATES = ("done", "failed", "cancelled", "stopped", "error")
_DISCOVER_CACHE: tuple[float, str, dict | None, tuple[str, str]] | None = None


def frames_for_seconds(seconds: float, fps: int = 24) -> int:
    """Phosphene frame rule: frames % 8 == 1 (121 = 5 s, 241 = 10 s @24 fps)."""
    raw = max(1, round(float(seconds) * fps))
    return int(round((raw - 1) / 8) * 8) + 1


def _round32(value: int) -> int:
    return max(32, int(round(value / 32)) * 32)


def _candidate_urls() -> list[str]:
    urls: list[str] = []
    explicit = os.environ.get("PHOSPHENE_URL", "").strip()
    if explicit:
        urls.append(explicit.rstrip("/"))
    discovery = Path(os.environ.get("PHOSPHENE_DISCOVERY_DIR",
                                    str(Path.home() / ".phosphene" / "servers")))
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


def _request(url: str, *, data: bytes | None = None, timeout: float = 5.0,
             headers: dict | None = None) -> tuple[int, dict]:
    request = urllib.request.Request(url, data=data,
                                     headers=headers or {"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode()
            raw = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", raw)   # API docs' encoding caveat
            return response.status, json.loads(raw, strict=False)
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", exc.read().decode()),
                                 strict=False)
        except ValueError:
            payload = {"error": str(exc)}
        return exc.code, payload
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return 0, {"error": str(exc)}


class PhospheneEngine(VideoEngine):
    name = "phosphene"
    label = "Phosphene (Apple Silicon, MLX)"

    def discover(self, *, force: bool = False) -> tuple[str, dict] | tuple[str, None]:
        """Locate a running Phosphene instance with a 5s cache and fast OS guard.
        On non-macOS hosts without PHOSPHENE_URL, skips the 72-port loopback sweep
        entirely so /api/vyrola/engines stays instant."""
        global _DISCOVER_CACHE
        now = time.monotonic()
        explicit = os.environ.get("PHOSPHENE_URL", "").strip()
        disc_dir = os.environ.get("PHOSPHENE_DISCOVERY_DIR", "").strip()
        cache_key = (explicit, disc_dir)
        if not force and _DISCOVER_CACHE is not None and (now - _DISCOVER_CACHE[0]) < 5.0 and _DISCOVER_CACHE[3] == cache_key:
            return _DISCOVER_CACHE[1], _DISCOVER_CACHE[2]
        is_mac_arm = hasattr(os, "uname") and os.uname().sysname == "Darwin" and os.uname().machine == "arm64"
        if not explicit and not is_mac_arm:
            _DISCOVER_CACHE = (now, "", None, cache_key)
            return "", None
        for url in _candidate_urls():
            code, info = _request(f"{url}/agents/info", timeout=0.35)
            if code == 200 and isinstance(info, dict) and info.get("app") == "phosphene":
                _DISCOVER_CACHE = (now, url, info, cache_key)
                return url, info
        _DISCOVER_CACHE = (now, "", None, cache_key)
        return "", None

    def detect(self) -> EngineStatus:
        url, info = self.discover()
        if not info:
            mac = hasattr(os, "uname") and os.uname().sysname == "Darwin"
            arch = os.uname().machine if hasattr(os, "uname") else ""
            if mac and arch == "arm64":
                return EngineStatus(name=self.name, label=self.label, status="theoretical",
                                    license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                                    disclosure_en=DISCLOSURE_EN, disclosure_fr=DISCLOSURE_FR,
                                    detail_en=("Phosphene fits this Apple Silicon Mac but is not running. "
                                               "Start the Phosphene app to enable local AI video "
                                               "(LTX 2.5 reference: 5 s / 1280x720 in ~9 min on M2)."),
                                    detail_fr=("Phosphene est compatible avec ce Mac Apple Silicon mais n'est "
                                               "pas lancé. Démarrez l'application Phosphene pour activer la "
                                               "vidéo IA locale (référence LTX 2.5 : 5 s / 1280x720 en ~9 min "
                                               "sur M2)."))
            return EngineStatus(name=self.name, label=self.label, status="incompatible",
                                license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                                detail_en="Phosphene runs on Apple Silicon Macs only.",
                                detail_fr="Phosphene ne fonctionne que sur les Mac Apple Silicon.")
        engines = info.get("engines") or {}
        ready = [key for key, spec in engines.items() if isinstance(spec, dict) and spec.get("available")]
        return EngineStatus(name=self.name, label=self.label, status="installed_untested",
                            installed=True, running=True, version=str(info.get("version", "")),
                            url=url, models=ready,
                            license_note_en=LICENSE_EN, license_note_fr=LICENSE_FR,
                            disclosure_en=DISCLOSURE_EN, disclosure_fr=DISCLOSURE_FR,
                            detail_en=f"Phosphene {info.get('version', '')} at {url} — engines: {', '.join(ready) or 'none'}.",
                            detail_fr=f"Phosphene {info.get('version', '')} sur {url} — moteurs : {', '.join(ready) or 'aucun'}.")

    def capabilities(self) -> dict:
        return {"start_end_frames": True, "extend": True, "audio": True, "lip_sync": True,
                "max_seconds": 120, "batch": True, "pause": True, "keyframes": True,
                "qualities": ["quick", "balanced", "standard", "high"]}

    # ---------------------------------------------------------- generation
    def submit(self, request: GenerationRequest, *, mode: str = "", engine: str = "ltx") -> GenerationResult:
        """Queue one render through ``POST /queue/add`` (form-encoded)."""
        url, info = self.discover()
        if not info:
            status = self.detect()
            return GenerationResult(ok=False, engine=self.name,
                                    message_en=status.detail_en, message_fr=status.detail_fr)
        quality = request.quality if request.quality in ("quick", "balanced", "standard", "high") \
            else {"fast": "quick", "ultra": "high"}.get(request.quality, request.quality)
        width, height = _parse_resolution(request.resolution, request.seconds,
                                          width=request.width, height=request.height, aspect=request.aspect)
        form = {
            "mode": mode or ("i2v" if request.start_image else "t2v"),
            "prompt": request.prompt,
            "width": str(width), "height": str(height),
            "frames": str(frames_for_seconds(request.seconds)),
            "frame_rate": str(request.fps or 24),
            "quality": quality,
            "seed": str(request.seed or -1),
            "enhance": "false",                       # never rewrite the creator's prompt
            "label": "VYROLA",
        }
        if engine:
            form["engine"] = str(engine)
        if request.end_image and Path(request.end_image).is_file():
            form["end_image"] = str(Path(request.end_image).resolve())
        if request.audio and Path(request.audio).is_file():
            form["audio"] = str(Path(request.audio).resolve())
        if (width, height) != _parse_resolution("native", request.seconds) and height < 720:
            pass
        if (request.resolution or "").lower() in ("720p", "hd"):
            # 720 is NOT divisible by 32: render at 1280x704 and fit to 720p in
            # post-process, exactly like the reference run (1280x720 output).
            form["upscale"] = "fit_720p"
            form["upscale_method"] = "lanczos"
        if request.start_image:
            image_path = Path(request.start_image)
            if not image_path.is_file():
                return GenerationResult(ok=False, engine=self.name,
                                        message_en=f"Source image not found: {image_path.name}",
                                        message_fr=f"Image source introuvable : {image_path.name}")
            form["image"] = str(image_path.resolve())
        code, data = _request(f"{url}/queue/add",
                              data=urllib.parse.urlencode(form).encode(), timeout=60.0)
        if code == 451:
            return GenerationResult(ok=False, engine=self.name,
                                    message_en=("A model licence must be accepted inside Phosphene first "
                                                "(VYROLA never accepts it for you)."),
                                    message_fr=("Une licence de modèle doit être acceptée dans Phosphene "
                                                "(VYROLA ne l'accepte jamais à votre place)."))
        if code != 200 or not data.get("ok"):
            message = str(data.get("error", f"HTTP {code}"))
            return GenerationResult(ok=False, engine=self.name,
                                    message_en=f"Phosphene refused the job: {message}",
                                    message_fr=f"Phosphene a refusé le travail : {message}")
        job_id = str(data.get("id", ""))
        return GenerationResult(ok=True, engine=self.name, job_id=job_id, motion_kind="ai",
                                seconds=request.seconds, resolution=f"{width}x{height}",
                                message_en=f"Queued in Phosphene (job {job_id}).",
                                message_fr=f"File d'attente Phosphene (travail {job_id}).")

    def generate(self, request: GenerationRequest) -> GenerationResult:
        return self.submit(request)

    def progress(self, job_id: str) -> dict:
        return self.job_status(job_id)

    def status(self) -> dict:
        """Full panel state (``GET /status``) with control chars stripped."""
        url, _ = self.discover()
        if not url:
            return {"error": "Phosphene is not running"}
        code, data = _request(f"{url}/status", data=None, timeout=15.0)
        if code != 200:
            return {"error": str(data.get("error", f"HTTP {code}"))}
        return data

    def job_status(self, job_id: str) -> dict:
        """Locate one job in ``current``/``queue``/``history`` — real fields only."""
        state = self.status()
        current = state.get("current") or {}
        if current.get("id") == job_id:
            progress = current.get("progress") or {}
            return {"state": "running",
                    "pct": progress.get("pct"), "phase": progress.get("phase_label") or progress.get("phase"),
                    "elapsed_sec": progress.get("elapsed_sec"), "eta_sec": progress.get("eta_sec")}
        for job in state.get("queue") or []:
            if job.get("id") == job_id:
                return {"state": "queued"}
        for job in state.get("history") or []:
            if job.get("id") == job_id:
                return {"state": job.get("status", "unknown"),
                        "elapsed_sec": job.get("elapsed_sec"),
                        "output_path": job.get("output_path"), "error": job.get("error")}
        return {"state": "unknown"}

    def wait(self, job_id: str, *, timeout: float = 3600.0, poll: float = 20.0,
             on_progress=None) -> dict:
        """Poll ``/status`` until the job is terminal. Returns the history row."""
        started = time.time()
        while time.time() - started < timeout:
            info = self.job_status(job_id)
            if on_progress and info.get("state") == "running":
                on_progress(info)
            if info.get("state") in TERMINAL_STATES:
                return info
            time.sleep(poll)
        return {"state": "timeout", "error": f"no terminal state after {timeout:.0f}s"}

    def import_result(self, job: dict, destination: str | Path) -> Path | None:
        """Copy a finished render into the VYROLA library (same Mac)."""
        source = job.get("output_path") or ""
        if not source or not Path(source).is_file():
            return None
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        return destination

    def stop(self, job_id: str) -> bool:
        url, _ = self.discover()
        if not url:
            return False
        code, data = _request(f"{url}/stop?id={urllib.parse.quote(job_id)}",
                              data=b"", timeout=15.0)
        return code == 200 and bool(data.get("ok"))

    def set_paused(self, paused: bool) -> bool:
        url, _ = self.discover()
        if not url:
            return False
        action = "pause" if paused else "resume"
        code, data = _request(f"{url}/queue/{action}", data=b"", timeout=15.0)
        return code == 200


def _parse_resolution(resolution: str, seconds: float, *,
                      width: int = 0, height: int = 0, aspect: str = "") -> tuple[int, int]:
    if width > 0 and height > 0:
        return _round32(width), _round32(height)
    raw = (resolution or "720p").strip().lower()
    if "x" in raw:
        try:
            w_s, h_s = raw.split("x", 1)
            return _round32(int(w_s)), _round32(int(h_s))
        except ValueError:
            pass
    asp = (aspect or "16:9").strip()
    by_aspect = {
        "16:9": {"480p": (864, 480), "720p": (1280, 704), "1080p": (1280, 704), "4k": (1280, 704)},
        "9:16": {"480p": (480, 864), "720p": (704, 1280), "1080p": (704, 1280), "4k": (704, 1280)},
        "1:1":  {"480p": (576, 576), "720p": (768, 768),  "1080p": (768, 768),  "4k": (768, 768)},
        "4:5":  {"480p": (512, 640), "720p": (704, 896),  "1080p": (704, 896),  "4k": (704, 896)},
    }
    w, h = by_aspect.get(asp, by_aspect["16:9"]).get(raw, (1280, 704))
    return _round32(w), _round32(h)
