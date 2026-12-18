"""MAGIC MULTILINGUAL — 12-language verified locale engine, RTL & 5-layer separation.

Separates five independent language layers:
1. ``ui``           — studio interface & chrome
2. ``content``      — scenario, prompts & on-screen captions
3. ``narration``    — spoken voiceover / TTS
4. ``descriptions`` — publication titles & descriptions
5. ``hashtags``     — platform hashtags (full Unicode support incl. Arabic/CJK/Polish)

**Strict activation rule:** A language is activated (returned by
``active_languages()``) **only** when its JSON locale file passes
``audit_locales()`` with 0 missing keys, 0 empty values, 0 placeholder tokens,
and 0 suspicious untranslated English copies. Incomplete languages are never
advertised as available.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

LOCALES_DIR = Path(__file__).resolve().parent / "locales"

LANGUAGE_LAYERS = ("ui", "content", "narration", "descriptions", "hashtags")

SUPPORTED_LANGUAGES: dict[str, dict[str, Any]] = {
    "fr": {"code": "fr", "native_name": "Français", "english_name": "French", "dir": "ltr", "bcp47": "fr-FR", "script": "Latin"},
    "en": {"code": "en", "native_name": "English", "english_name": "English", "dir": "ltr", "bcp47": "en-US", "script": "Latin"},
    "de": {"code": "de", "native_name": "Deutsch", "english_name": "German", "dir": "ltr", "bcp47": "de-DE", "script": "Latin"},
    "es": {"code": "es", "native_name": "Español", "english_name": "Spanish", "dir": "ltr", "bcp47": "es-ES", "script": "Latin"},
    "it": {"code": "it", "native_name": "Italiano", "english_name": "Italian", "dir": "ltr", "bcp47": "it-IT", "script": "Latin"},
    "pt": {"code": "pt", "native_name": "Português", "english_name": "Portuguese", "dir": "ltr", "bcp47": "pt-PT", "script": "Latin"},
    "nl": {"code": "nl", "native_name": "Nederlands", "english_name": "Dutch", "dir": "ltr", "bcp47": "nl-NL", "script": "Latin"},
    "pl": {"code": "pl", "native_name": "Polski", "english_name": "Polish", "dir": "ltr", "bcp47": "pl-PL", "script": "Latin"},
    "ar": {"code": "ar", "native_name": "العربية", "english_name": "Arabic", "dir": "rtl", "bcp47": "ar-SA", "script": "Arabic"},
    "zh": {"code": "zh", "native_name": "中文", "english_name": "Chinese", "dir": "ltr", "bcp47": "zh-CN", "script": "Han"},
    "ja": {"code": "ja", "native_name": "日本語", "english_name": "Japanese", "dir": "ltr", "bcp47": "ja-JP", "script": "Japanese"},
    "ko": {"code": "ko", "native_name": "한국어", "english_name": "Korean", "dir": "ltr", "bcp47": "ko-KR", "script": "Hangul"},
}

# Short universal brand/technical terms allowed to stay identical to English.
_UNIVERSAL_ALLOWLIST = {
    "Magic Create", "Studio Pro", "Storyboard", "Storyboards", "Full HD", "Zoom",
    "Video", "Audio", "Media", "Format", "Style", "Timbre", "Vibrato", "Export",
    "EXPRESS", "TURBO", "PREMIUM", "CINEMA", "AUTO", "Pause", "Start", "Home",
    "Hashtags", "Interface", "Camera", "Engine", "Cinema", "Decor", "Tempo",
    "Magic Continuity", "Magic Queue", "Magic Highlight", "Magic Concert",
    "OK", "MP4", "VYROLA", "FR", "EN", "DE", "ES", "IT", "PT", "NL", "PL", "AR", "ZH", "JA", "KO",
}

_PLACEHOLDER_MARKERS = ("TODO", "TBD", "FIXME", "XXX", "[UNTRANSLATED]", "[[", "]]")


def normalize_lang_code(raw: str | None) -> str:
    code = (raw or "").strip().lower().replace("_", "-")
    if code in SUPPORTED_LANGUAGES:
        return code
    short = code.split("-")[0] if code else ""
    return short if short in SUPPORTED_LANGUAGES else ""


@lru_cache(maxsize=16)
def _read_locale_file(code: str) -> dict[str, str]:
    path = LOCALES_DIR / f"{code}.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def audit_locales() -> dict[str, Any]:
    """Verify every one of the 12 locale files against the canonical ``en`` master."""
    master = _read_locale_file("en")
    master_keys = set(master)
    report: dict[str, dict[str, Any]] = {}
    for code, meta in SUPPORTED_LANGUAGES.items():
        data = _read_locale_file(code)
        present = set(data)
        missing = sorted(master_keys - present)
        extra = sorted(present - master_keys)
        empty = sorted(k for k in master_keys & present if not data[k].strip())
        placeholders = sorted(
            k for k in master_keys & present
            if any(tok in data[k] for tok in _PLACEHOLDER_MARKERS)
        )
        untranslated: list[str] = []
        if code != "en":
            for k in sorted(master_keys & present):
                v = data[k].strip()
                ev = master[k].strip()
                if not v or v != ev or v in _UNIVERSAL_ALLOWLIST:
                    continue
                if len(ev) >= 16:
                    untranslated.append(k)
        # Non-Latin languages should actually contain non-ASCII script characters in prose
        script_ok = True
        if code in ("ar", "zh", "ja", "ko"):
            non_ascii_keys = sum(1 for v in data.values() if any(ord(ch) > 127 for ch in v))
            script_ok = non_ascii_keys >= max(10, int(len(master_keys) * 0.7))

        verified = (
            bool(master_keys)
            and not missing
            and not empty
            and not placeholders
            and not untranslated
            and script_ok
        )
        coverage = round((len(master_keys) - len(missing) - len(empty)) / len(master_keys) * 100.0, 1) if master_keys else 0.0
        report[code] = {
            **meta,
            "total_keys": len(master_keys),
            "present_keys": len(master_keys & present),
            "missing_count": len(missing),
            "missing": missing[:20],
            "extra_count": len(extra),
            "empty_count": len(empty),
            "placeholders_count": len(placeholders),
            "untranslated_suspects": untranslated[:20],
            "script_ok": script_ok,
            "coverage_pct": coverage,
            "verified": verified,
            "active": verified,
        }
    active = [c for c, info in report.items() if info["verified"]]
    return {
        "master_keys": len(master_keys),
        "total_languages": len(SUPPORTED_LANGUAGES),
        "active_count": len(active),
        "active_languages": active,
        "languages": report,
    }


def active_languages() -> list[str]:
    """Return ONLY fully translated & verified language codes."""
    return list(audit_locales()["active_languages"])


def language_layers(config: dict[str, str] | None = None, *, default_lang: str = "fr") -> dict[str, Any]:
    """Normalize the 5 independent language layers (ui/content/narration/descriptions/hashtags)."""
    base = normalize_lang_code(default_lang) or "en"
    cfg = dict(config or {})
    resolved = {}
    for layer in LANGUAGE_LAYERS:
        cand = normalize_lang_code(cfg.get(layer))
        resolved[layer] = cand or base
    return {
        "layers": resolved,
        "available": list(SUPPORTED_LANGUAGES.keys()),
        "active_ui": active_languages(),
    }


def _layers_path(home: str | Path) -> Path:
    d = Path(home) / "vyrola"
    d.mkdir(parents=True, exist_ok=True)
    return d / "multilingual_layers.json"


def load_saved_layers(home: str | Path, *, default_lang: str = "fr") -> dict[str, Any]:
    """Load persisted 5-layer language preferences under ``home/vyrola/``."""
    from mmv.storage import read_json
    saved = read_json(_layers_path(home))
    cfg = saved if isinstance(saved, dict) else {}
    return language_layers(cfg.get("layers") if isinstance(cfg.get("layers"), dict) else cfg, default_lang=default_lang)


def save_layers(home: str | Path, config: dict[str, str] | None, *, default_lang: str = "fr") -> dict[str, Any]:
    """Validate and persist the 5 independent language layers."""
    from mmv.storage import write_json
    norm = language_layers(config, default_lang=default_lang)
    write_json(_layers_path(home), {"layers": norm["layers"]})
    return norm


def load_locale_bundle(lang: str = "en") -> dict[str, Any]:
    """Return full bundle (``lang``, ``dir``, ``meta``, ``strings``, ``ui``) for an active language."""
    code = normalize_lang_code(lang)
    verified = active_languages()
    if code not in verified:
        code = "en" if "en" in verified else (verified[0] if verified else "en")
    strings = dict(_read_locale_file("en"))
    strings.update(_read_locale_file(code))
    ui = {k[3:]: v for k, v in strings.items() if k.startswith("ui.")}
    meta = dict(SUPPORTED_LANGUAGES.get(code) or SUPPORTED_LANGUAGES["en"])
    return {
        "lang": code,
        "dir": meta["dir"],
        "meta": meta,
        "languages": verified,
        "catalog": [SUPPORTED_LANGUAGES[c] for c in verified if c in SUPPORTED_LANGUAGES],
        "strings": strings,
        "ui": ui,
    }


# Honest theoretical TTS compatibility (actual local availability probed below via voice.py)
_THEORETICAL_TTS = {
    "fr": ["macos_say", "windows_sapi", "piper", "kokoro"],
    "en": ["macos_say", "windows_sapi", "piper", "kokoro"],
    "de": ["macos_say", "windows_sapi", "piper"],
    "es": ["macos_say", "windows_sapi", "piper", "kokoro"],
    "it": ["macos_say", "windows_sapi", "piper", "kokoro"],
    "pt": ["macos_say", "windows_sapi", "piper", "kokoro"],
    "nl": ["macos_say", "windows_sapi", "piper"],
    "pl": ["macos_say", "windows_sapi", "piper"],
    "ar": ["macos_say", "windows_sapi", "piper"],
    "zh": ["macos_say", "windows_sapi", "piper", "kokoro"],
    "ja": ["macos_say", "windows_sapi", "piper", "kokoro"],
    "ko": ["macos_say", "windows_sapi", "piper"],
}


def voice_compatibility_matrix() -> list[dict[str, Any]]:
    """Probe real local TTS engines via ``voice.py`` and pair with the 12 languages."""
    installed_engines: list[str] = []
    piper_langs: set[str] = set()
    try:
        from . import voice
        if voice._macos_say():
            installed_engines.append("macos_say")
        if voice._windows_powershell():
            installed_engines.append("windows_sapi")
        if voice._piper():
            installed_engines.append("piper")
        for m in voice.find_piper_models():
            nm = str(m.get("name") or m.get("path") or "").lower()
            for code in SUPPORTED_LANGUAGES:
                if f"{code}_" in nm or f"{code}-" in nm:
                    piper_langs.add(code)
    except Exception:                                         # noqa: BLE001
        pass

    rows: list[dict[str, Any]] = []
    for code, meta in SUPPORTED_LANGUAGES.items():
        supported = _THEORETICAL_TTS.get(code, [])
        ready = [e for e in supported if e in installed_engines and (e != "piper" or code in piper_langs)]
        rows.append({
            "code": code,
            "native_name": meta["native_name"],
            "bcp47": meta["bcp47"],
            "dir": meta["dir"],
            "supported_engines": supported,
            "installed_local_engines": ready,
            "local_voice_ready": bool(ready),
            "note": (
                "Local OS/CLI engine detected (verify individual voice pack installed)."
                if ready else "No local TTS voice detected on this machine — narration stays disabled or uses external audio."
            ),
        })
    return rows
