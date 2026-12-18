"""Multilingual string map tests — 12-language parity, verification, RTL & fallbacks."""
from __future__ import annotations

from mmv.vyrola.i18n import STRINGS, get_language, languages
from mmv.vyrola.multilingual import SUPPORTED_LANGUAGES, audit_locales, load_locale_bundle

EXPECTED_12 = sorted(SUPPORTED_LANGUAGES.keys())


def test_languages():
    assert languages() == EXPECTED_12
    assert len(languages()) == 12


def test_key_parity_between_french_and_english():
    english = set(STRINGS["en"])
    french = set(STRINGS["fr"])
    assert english == french, f"missing in fr: {english - french}; extra in fr: {french - english}"


def test_all_12_locales_verified_100_percent():
    rep = audit_locales()
    assert rep["active_count"] == 12, rep
    assert sorted(rep["active_languages"]) == EXPECTED_12
    for code, info in rep["languages"].items():
        assert info["verified"] is True, (code, info)
        assert info["missing_count"] == 0, (code, info["missing"])
        assert info["empty_count"] == 0, code
        assert info["placeholders_count"] == 0, code
        assert info["untranslated_suspects"] == [], (code, info["untranslated_suspects"])
        assert info["script_ok"] is True, code


def test_no_empty_or_untranslated_placeholders():
    for lang, strings in STRINGS.items():
        for key, value in strings.items():
            assert value.strip(), f"{lang}:{key} is empty"
    assert "Scénario" in STRINGS["fr"]["scenario.title"] or "scénario" in STRINGS["fr"]["scenario.title_em"]
    assert STRINGS["fr"]["nav.singers"] != STRINGS["en"]["nav.singers"]


def test_get_language_fallback_and_rtl():
    assert get_language("fr")["nav.video"] == "Clip musical"
    assert get_language("de")["nav.video"] == "Musikvideo"
    assert get_language("es")["nav.video"] == "Video musical"
    assert get_language("ja")["nav.video"] == "ミュージックビデオ"
    assert get_language("ar")["nav.video"] == "فيديو موسيقي"
    assert load_locale_bundle("ar")["dir"] == "rtl"
    assert load_locale_bundle("fr")["dir"] == "ltr"
    assert get_language("xx")["nav.video"] == "Music Video"     # unknown language -> English base
    assert get_language("fr-CA")["nav.video"] == "Clip musical"  # region tag resolves to base
    assert get_language()["app.title"].startswith("VYROLA")
