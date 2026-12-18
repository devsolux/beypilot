"""The spoken language: German by default, English as the fallback, and `auto`
finding the user's language on this computer (beypilot/language.py)."""

import pytest

from beypilot import language
from beypilot.config import Config

LOCALE_VARS = ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")


@pytest.fixture
def system(monkeypatch):
    """No language from the machine running the tests: each test sets its own."""
    for name in LOCALE_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(language, "_mac_languages", lambda: [])
    monkeypatch.setattr(language, "_windows_ui_language", lambda: "")
    return monkeypatch


def test_german_is_the_default_and_english_the_fallback():
    assert language.DEFAULT == "de" and Config().stt_language == "de"
    assert language.FALLBACK == "en"


def test_the_offered_languages_start_with_german_turkish_english():
    assert list(language.LANGUAGES)[:6] == ["de", "tr", "en", "es", "fr", "it"]
    assert language.language_name("de") == "German" and language.language_name("tr") == "Turkish"


def test_codes_normalize_and_auto_means_detect():
    assert language.normalize_language("DE") == "de" and language.normalize_language("de_DE") == "de"
    assert language.normalize_language("auto") == "" and language.normalize_language("") == ""
    with pytest.raises(ValueError, match="such as de, tr or en"):
        language.normalize_language("--bad--")


def test_posix_locale_order_and_placeholders(system):
    system.setenv("LANG", "C.UTF-8")  # not a language
    assert language.system_languages() == []
    system.setenv("LANG", "fr_FR.UTF-8")
    system.setenv("LC_MESSAGES", "it_IT")
    system.setenv("LC_ALL", "")
    system.setenv("LANGUAGE", "tr:de_DE@euro")
    assert language.system_languages() == ["tr", "de", "it", "fr"]


def test_macos_preferred_languages_come_first(system):
    system.setattr("sys.platform", "darwin")
    system.setattr(language, "_mac_languages", lambda: ["tr-TR", "de-DE", "tr"])
    system.setenv("LANG", "en_US.UTF-8")
    assert language.system_languages() == ["tr", "de", "en"]


def test_windows_display_language_comes_first(system):
    system.setattr("sys.platform", "win32")
    system.setattr(language, "_windows_ui_language", lambda: "es_ES")
    assert language.system_languages() == ["es"]


@pytest.mark.parametrize(
    ("wanted", "system_lang", "expected"),
    [
        (["de"], "fr_FR", "de"),  # the setting wins
        (["tr"], "fr_FR.UTF-8", "fr"),  # a language the model lacks: the system's
        ([""], "es_ES", "es"),  # auto: the system's
        ([""], "tr_TR", "en"),  # nothing usable: English
        (["ja"], "", "en"),
    ],
)
def test_pick_the_setting_then_the_system_then_english(system, wanted, system_lang, expected):
    system.setenv("LANG", system_lang)
    assert language.pick(("en", "de", "es", "fr"), wanted) == expected


def test_pick_without_english_takes_the_first_supported(system):
    assert language.pick(("fr", "es")) == "fr"
