"""Local Ollama detection and connection (free, on-device).

Probes the standard local Ollama HTTP API. No key, no cost, no cloud:
if the server is not running, detection reports it and the pipeline falls back
to its deterministic modes. Override the endpoint with ``MMV_OLLAMA_URL`` or
``OLLAMA_HOST`` (values may include or omit a scheme).
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

DEFAULT_URL = "http://127.0.0.1:11434"

# Preference order for creative writing on a 16 GB machine: small first.
PREFERRED_MODELS = ("llama3.2:3b", "llama3.2", "qwen2.5:3b", "qwen2.5", "phi3:mini",
                    "mistral", "llama3.1", "llama3.2:1b", "gemma2:2b")


def base_url() -> str:
    raw = os.environ.get("MMV_OLLAMA_URL") or os.environ.get("OLLAMA_HOST") or DEFAULT_URL
    raw = raw.strip()
    if not raw.startswith("http://") and not raw.startswith("https://"):
        raw = "http://" + raw
    return raw.rstrip("/")


def _get(path: str, timeout: float = 3.0) -> dict | None:
    try:
        with urllib.request.urlopen(base_url() + path, timeout=timeout) as response:
            return json.loads(response.read().decode())
    except (urllib.error.URLError, OSError, ValueError):
        return None


def detect(timeout: float = 3.0) -> dict:
    """Probe the local Ollama server. Returns availability, version and model list."""
    version = _get("/api/version", timeout)
    tags = _get("/api/tags", timeout)
    models = [m.get("name", "") for m in (tags or {}).get("models", []) if m.get("name")]
    return {
        "available": bool(version or tags),
        "url": base_url(),
        "version": (version or {}).get("version", ""),
        "models": sorted(models),
        "suggested_model": best_model(models),
    }


def best_model(models: list[str]) -> str | None:
    """Pick the smallest suitable local writer model from what is installed."""
    lowered = [m.lower() for m in models]
    for preferred in PREFERRED_MODELS:
        for index, name in enumerate(lowered):
            if name == preferred or name.startswith(preferred + ":") or preferred.startswith(name):
                return models[index]
    return models[0] if models else None


def generate(model: str, prompt: str, *, system: str | None = None, timeout: float = 180.0) -> str:
    """One non-streaming generation call to the local Ollama server (free)."""
    body = {"model": model, "prompt": prompt, "stream": False}
    if system:
        body["system"] = system
    request = urllib.request.Request(
        base_url() + "/api/generate",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode())
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise ValueError(f"Ollama call failed: {exc}") from exc
    text = (data.get("response") or "").strip()
    if not text:
        raise ValueError("Ollama returned an empty response")
    return text
