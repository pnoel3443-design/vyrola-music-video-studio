"""Ollama detection tests — local HTTP probing, monkeypatched (no network)."""
from __future__ import annotations

import json

import pytest

from mmv.vyrola import ollama


def test_base_url_parsing(monkeypatch):
    monkeypatch.delenv("MMV_OLLAMA_URL", raising=False)
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    assert ollama.base_url() == "http://127.0.0.1:11434"
    monkeypatch.setenv("OLLAMA_HOST", "127.0.0.1:11434")
    assert ollama.base_url() == "http://127.0.0.1:11434"
    monkeypatch.setenv("MMV_OLLAMA_URL", "http://10.0.0.5:11435/")
    assert ollama.base_url() == "http://10.0.0.5:11435"


def test_detect_reports_available_models(monkeypatch):
    responses = {
        "/api/version": {"version": "0.5.4"},
        "/api/tags": {"models": [{"name": "llama3.2:3b"}, {"name": "qwen2.5:7b"}]},
    }

    def fake_urlopen(request, timeout=None):
        url = request.full_url if hasattr(request, "full_url") else request
        for path, payload in responses.items():
            if url.endswith(path):
                class Fake:
                    def read(self):
                        return json.dumps(payload).encode()
                    def __enter__(self):
                        return self
                    def __exit__(self, *args):
                        return False
                return Fake()
        raise OSError("nope")

    monkeypatch.setattr(ollama.urllib.request, "urlopen", fake_urlopen)
    status = ollama.detect()
    assert status["available"] is True
    assert status["version"] == "0.5.4"
    assert status["suggested_model"] == "llama3.2:3b"     # smallest preferred first


def test_detect_reports_unavailable_server(monkeypatch):
    def fake_urlopen(request, timeout=None):
        raise OSError("connection refused")
    monkeypatch.setattr(ollama.urllib.request, "urlopen", fake_urlopen)
    status = ollama.detect()
    assert status["available"] is False
    assert status["models"] == []
    assert status["suggested_model"] is None


def test_best_model_preferences():
    assert ollama.best_model(["qwen2.5:7b", "llama3.2:3b"]) == "llama3.2:3b"
    assert ollama.best_model(["mistral:latest"]) == "mistral:latest"
    assert ollama.best_model([]) is None


def test_generate_raises_on_failure(monkeypatch):
    def fake_urlopen(request, timeout=None):
        raise OSError("connection refused")
    monkeypatch.setattr(ollama.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(ValueError):
        ollama.generate("llama3.2:3b", "hello")
