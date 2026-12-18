"""The language the user speaks: Beypilot's default, the codes it offers and
how `auto` finds the user's language on this computer.

German (`DEFAULT`) is the default. `auto` lets a speech service that hears
the language detect it from the audio. Where a language has to be named (a
speech model that must be told, Apple's on-device recognition in the app),
the user's system languages decide, and English (`FALLBACK`) is used when
none of them can be. Command words stay English whatever the language.
"""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Iterable

DEFAULT = "de"
FALLBACK = "en"

# The order the docs, the CLI help and the app show. Any ISO 639-1 code works.
LANGUAGES = {
    "de": "German",
    "tr": "Turkish",
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "it": "Italian",
    "pt": "Portuguese",
    "nl": "Dutch",
    "pl": "Polish",
    "ru": "Russian",
    "uk": "Ukrainian",
    "ar": "Arabic",
    "hi": "Hindi",
    "zh": "Chinese",
    "ja": "Japanese",
    "ko": "Korean",
}
_CODE = re.compile(r"^[a-z]{2,3}$")


def normalize_language(code: str | None) -> str:
    """ "de", "DE", "pt-BR", "pt_BR" -> "de", "de", "pt", "pt". "" or "auto" -> "" (detect).

    Speech-to-text takes the bare ISO 639-1 code; the region only matters to
    the planner, which reads the same language either way."""
    raw = (code or "").strip().lower().replace("_", "-")
    if raw in {"", "auto", "detect"}:
        return ""
    base = raw.split("-", 1)[0]
    if not _CODE.match(base):
        raise ValueError(f"unknown language {code!r}: use an ISO 639-1 code such as de, tr or en, or auto")
    return base


def language_name(code: str | None) -> str:
    base = normalize_language(code)
    return LANGUAGES.get(base, base)


def _base(tag: str) -> str:
    """ "de_DE.UTF-8", "de-DE", "de" -> "de". "", "C" and "POSIX" -> ""."""
    code = tag.split(".", 1)[0].split("@", 1)[0].replace("_", "-").split("-", 1)[0].lower()
    return code if _CODE.match(code) else ""


def _windows_ui_language() -> str:
    """The Windows display language as a locale name ("de_DE"), or ""."""
    try:
        import ctypes
        import locale

        lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()  # type: ignore[attr-defined]
        return locale.windows_locale.get(lcid, "")
    except (AttributeError, OSError):
        return ""


def _mac_languages() -> list[str]:
    """macOS's preferred languages, most wanted first."""
    try:
        from Foundation import NSLocale

        return [str(tag) for tag in NSLocale.preferredLanguages()]
    except ImportError:
        return []


def system_languages() -> list[str]:
    """The user's languages on this computer as ISO 639-1 codes, most wanted
    first and without repeats: macOS's preferred languages or the Windows
    display language, then the POSIX locale (LANGUAGE, LC_ALL, LC_MESSAGES,
    LANG)."""
    tags: list[str] = []
    if sys.platform == "darwin":
        tags += _mac_languages()
    elif sys.platform == "win32":
        tags.append(_windows_ui_language())
    tags += os.environ.get("LANGUAGE", "").split(":")
    tags += [os.environ.get(name, "") for name in ("LC_ALL", "LC_MESSAGES", "LANG")]
    out: list[str] = []
    for tag in tags:
        code = _base(tag)
        if code and code not in out:
            out.append(code)
    return out


def pick(supported: Iterable[str], wanted: Iterable[str] = ()) -> str:
    """The language to name when one must be given: the first of `wanted`
    (the user's setting, most specific first) and then the system languages
    that `supported` has, else English, else the first supported one."""
    known = list(supported)
    for tag in [*wanted, *system_languages()]:
        code = _base(tag)
        if code in known:
            return code
    return FALLBACK if FALLBACK in known else known[0]
