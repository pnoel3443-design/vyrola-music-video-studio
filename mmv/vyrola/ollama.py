"""Local Ollama detection and connection (free, on-device).

Probes the local Ollama server through its **OpenAI-compatible API** first
(``/v1/models``, ``/v1/chat/completions`` — the endpoint served at
``http://127.0.0.1:11434/v1``) and falls back to the native ``/api/*`` API.
No key, no cost, no cloud: if the server is not running, detection reports it
and the pipeline falls back to its deterministic modes. Override the endpoint
with ``MMV_OLLAMA_URL`` or ``OLLAMA_HOST``.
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
    """Probe the local Ollama server (OpenAI-compatible first). Reports versions and models."""
    version = _get("/api/version", timeout)
    tags = _get("/api/tags", timeout) if version is not None else _get("/api/tags", timeout)
    openai_models = _get("/v1/models", timeout)

    models: list[str] = []
    if isinstance(tags, dict):
        models = [m.get("name", "") for m in tags.get("models", []) if m.get("name")]
    if not models and isinstance(openai_models, dict):
        models = [m.get("id", "") for m in openai_models.get("data", []) if m.get("id")]

    available = bool(version or tags or openai_models)
    return {
        "available": available,
        "installed": available,
        "url": base_url(),
        "openai_url": _openai_url(),
        "openai_compatible": bool(openai_models),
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
