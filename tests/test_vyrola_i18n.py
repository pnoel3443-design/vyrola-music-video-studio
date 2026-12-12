"""Bilingual string map tests — French/English parity, fallbacks."""
from __future__ import annotations

from mmv.vyrola.i18n import STRINGS, get_language, languages


def test_languages():
    assert languages() == ["en", "fr"]


def test_key_parity_between_french_and_english():
    english = set(STRINGS["en"])
    french = set(STRINGS["fr"])
    assert english == french, f"missing in fr: {english - french}; extra in fr: {french - english}"


def test_no_empty_or_untranslated_placeholders():
    for lang, strings in STRINGS.items():
        for key, value in strings.items():
            assert value.strip(), f"{lang}:{key} is empty"
    # The French map must actually contain French accents/words for core keys.
    assert "Scénario" in STRINGS["fr"]["scenario.title"] or "scénario" in STRINGS["fr"]["scenario.title_em"]
    assert STRINGS["fr"]["nav.singers"] != STRINGS["en"]["nav.singers"]


def test_get_language_fallback():
    full = get_language("fr")
    assert full["nav.video"] == "Clip musical"
    fallback = get_language("de")            # unknown language -> English base
    assert fallback["nav.video"] == "Music Video"
    partial = get_language("fr-CA")          # region tags resolve to the base language
    assert partial["nav.video"] == "Clip musical"
    base = get_language()
    assert base["app.title"].startswith("VYROLA")
