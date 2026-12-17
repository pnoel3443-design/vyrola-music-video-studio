"""Local Ollama detection and connection (free, on-device).

Probes the local Ollama server through its **OpenAI-compatible API** first
(``/v1/models``, ``/v1/chat/completions`` — the endpoint served at
``http://127.0.0.1:11434/v1``) and falls back to the native ``/api/*`` API,
plus optional ``ollama list`` CLI discovery so installed models are still
detected accurately when the daemon is stopped.
No key, no cost, no cloud: if the server is not running, detection reports it
and the pipeline falls back to its deterministic modes. Override the endpoint
with ``MMV_OLLAMA_URL`` or ``OLLAMA_HOST``.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request

DEFAULT_URL = "http://127.0.0.1:11434"

# Preference order for local writing: lightweight models first on 16 GB machines,
# keeping Apache-2.0 commercial-safe variants (qwen3:4b, qwen2.5:1.5b, qwen2.5:7b)
# ahead of non-commercial qwen2.5:3b while preserving smallest-first ordering.
PREFERRED_MODELS = (
    "qwen3:4b", "qwen3:1.7b", "qwen2.5:1.5b",
    "llama3.2:3b", "llama3.2", "qwen2.5:7b",
    "phi3:mini", "mistral", "llama3.1", "llama3.2:1b", "gemma2:2b",
    "qwen2.5:3b", "qwen2.5",
)


def normalize_model_tag(name: str) -> str:
    """Normalize an Ollama model tag (strip registry prefix, lowercase)."""
    s = (name or "").strip().lower()
    if s.startswith("registry.ollama.ai/"):
        s = s[len("registry.ollama.ai/"):]
    if s.startswith("library/"):
        s = s[len("library/"):]
    return s


def has_model(models: list[str] | set[str], target: str) -> bool:
    """Return True when ``target`` matches any installed Ollama tag.

    Handles quantization suffixes (e.g. ``qwen2.5:3b-instruct-q4_K_M`` matches
    ``qwen2.5:3b``), ``library/`` prefixes, and case differences, while never
    confusing ``qwen2.5:3b`` with ``qwen2.5:7b`` or ``qwen2.5:32b``.
    """
    t = normalize_model_tag(target)
    if not t:
        return False
    t_base, _, t_tag = t.partition(":")
    for raw in models or []:
        m = normalize_model_tag(raw)
        if not m:
            continue
        if m == t:
            return True
        m_base, _, m_tag = m.partition(":")
        if m_base != t_base:
            continue
        if not t_tag:
            return True
        if m_tag == t_tag:
            return True
        # Match tag prefix followed by separator (-instruct, -q4_K_M, _fp16) — NOT another digit (3b vs 32b).
        if m_tag.startswith(t_tag) and len(m_tag) > len(t_tag) and m_tag[len(t_tag)] in ("-", "_", "."):
            return True
        if t_tag == "latest" and not m_tag:
            return True
    return False


def model_license_info(name: str) -> dict:
    """Return honest commercial license summary for common Ollama model families."""
    m = normalize_model_tag(name)
    base, _, tag = m.partition(":")
    if base == "qwen2.5" and (re.match(r"^(3b|72b)(?:$|-|_)", tag)):
        return {
            "license": "Qwen Research License (non-commercial)",
            "commercial_status": "non_commercial",
            "note_fr": "Attention : Qwen 2.5 3B et 72B sont sous Qwen Research License (non commercial). Pour un produit commercial, privilégiez Qwen 3 4B ou Qwen 2.5 7B/1.5B (Apache-2.0).",
            "note_en": "Warning: Qwen 2.5 3B and 72B use the Qwen Research License (non-commercial). Prefer Qwen 3 4B or Qwen 2.5 7B/1.5B (Apache-2.0) for commercial use.",
        }
    if base in ("qwen3", "qwen2.5", "mistral", "ministral"):
        return {"license": "Apache-2.0", "commercial_status": "ok", "note_fr": "", "note_en": ""}
    if base in ("phi3", "phi4"):
        return {"license": "MIT", "commercial_status": "ok", "note_fr": "", "note_en": ""}
    if base.startswith("llama3"):
        return {
            "license": "Meta Llama 3 Community License",
            "commercial_status": "verify",
            "note_fr": "Vérifiez la licence Meta Llama 3 Community avant redistribution (restriction UE sur certaines variantes multimodales).",
            "note_en": "Review Meta Llama 3 Community License before redistribution (EU restriction on certain multimodal variants).",
        }
    return {"license": "Voir fiche modèle", "commercial_status": "verify", "note_fr": "", "note_en": ""}


def list_cli_models(timeout: float = 2.0) -> list[str]:
    """Read locally pulled models via ``ollama list`` even if the HTTP server is stopped."""
    exe = shutil.which("ollama")
    if not exe:
        return []
    try:
        res = subprocess.run([exe, "list"], capture_output=True, text=True, timeout=timeout)
        if res.returncode != 0:
            return []
        found: list[str] = []
        for idx, line in enumerate(res.stdout.splitlines()):
            line = line.strip()
            if not line or (idx == 0 and line.lower().startswith("name")):
                continue
            tag = line.split()[0].strip()
            if tag and tag not in found:
                found.append(tag)
        return sorted(found)
    except (OSError, subprocess.SubprocessError):
        return []


def base_url() -> str:
    raw = os.environ.get("MMV_OLLAMA_URL") or os.environ.get("OLLAMA_HOST") or DEFAULT_URL
    raw = raw.strip()
    if not raw.startswith("http://") and not raw.startswith("https://"):
        raw = "http://" + raw
    return raw.rstrip("/")


def _openai_url() -> str:
    return base_url() + "/v1"


def _get(path: str, timeout: float = 3.0) -> dict | None:
    try:
        with urllib.request.urlopen(base_url() + path, timeout=timeout) as response:
            return json.loads(response.read().decode())
    except (urllib.error.URLError, OSError, ValueError):
        return None


def _post(path: str, body: dict, timeout: float) -> dict:
    request = urllib.request.Request(
        base_url() + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode())


def detect(timeout: float = 0.8) -> dict:
    """Probe the local Ollama server (OpenAI-compatible first) + optional CLI binary.

    Clearly distinguishes ``running`` (daemon reachable over HTTP) from
    ``binary_installed`` (``ollama`` on PATH) so already-pulled models are
    still detected when Ollama is installed but not currently running.
    """
    binary = shutil.which("ollama")
    version = _get("/api/version", timeout)
    tags = _get("/api/tags", timeout) if version is not None else _get("/api/tags", timeout)
    openai_models = _get("/v1/models", timeout)

    models: list[str] = []
    if isinstance(tags, dict):
        for m in tags.get("models", []):
            name = (m.get("name") or m.get("model") or "").strip()
            if name and name not in models:
                models.append(name)
    if isinstance(openai_models, dict):
        for m in openai_models.get("data", []):
            mid = (m.get("id") or "").strip()
            if mid and mid not in models:
                models.append(mid)

    available = bool(version or tags or openai_models)
    cli_models: list[str] = []
    if binary and not models:
        cli_models = list_cli_models(timeout=min(2.0, max(1.0, timeout)))
        for cm in cli_models:
            if cm not in models:
                models.append(cm)

    sorted_models = sorted(models)
    model_details = [
        {"name": m, "normalized": normalize_model_tag(m), **model_license_info(m)}
        for m in sorted_models
    ]
    return {
        "available": available,
        "running": available,
        "installed": available,
        "binary": binary or "",
        "binary_installed": bool(binary),
        "url": base_url(),
        "openai_url": _openai_url(),
        "openai_compatible": bool(openai_models),
        "version": (version or {}).get("version", ""),
        "models": sorted_models,
        "cli_models": cli_models,
        "model_details": model_details,
        "suggested_model": best_model(sorted_models),
    }


def best_model(models: list[str]) -> str | None:
    """Pick the best suitable local writer model from what is installed (Apache-2.0 preferred)."""
    if not models:
        return None
    for preferred in PREFERRED_MODELS:
        for name in models:
            if has_model([name], preferred):
                return name
    return models[0]


def generate(model: str, prompt: str, *, system: str | None = None,
             temperature: float = 0.7, timeout: float = 180.0) -> str:
    """One generation call to the local Ollama server (free).

    Tries the OpenAI-compatible ``/v1/chat/completions`` endpoint first, then the
    native ``/api/generate`` endpoint. Never fabricates a response: any failure
    raises ``ValueError`` so callers can fall back to deterministic behaviour.
    """
    # 1 — OpenAI-compatible (temperature is a top-level field per OpenAI spec)
    try:
        messages = ([{"role": "system", "content": system}] if system else []) + [
            {"role": "user", "content": prompt}]
        data = _post("/v1/chat/completions",
                     {"model": model, "messages": messages, "stream": False,
                      "temperature": float(temperature)}, timeout)
        text = (((data.get("choices") or [{}])[0].get("message")) or {}).get("content", "").strip()
        if text:
            return text
    except Exception as openai_error:      # noqa: BLE001 — fall back to the native API
        native_error = openai_error
    else:
        native_error = None

    # 2 — native Ollama API
    body = {"model": model, "prompt": prompt, "stream": False,
            "options": {"temperature": float(temperature)}}
    if system:
        body["system"] = system
    try:
        data = _post("/api/generate", body, timeout)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        detail = f"{native_error or ''} / {exc}".strip(" /")
        raise ValueError(f"Ollama call failed: {detail}") from exc
    text = (data.get("response") or "").strip()
    if not text:
        raise ValueError("Ollama returned an empty response")
    return text
