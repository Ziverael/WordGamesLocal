"""The program's own text in the language the user picked.

Translations are gettext catalogs under `locale/`: `word_games.pot` lists
every message, each language has its `.po` file to translate, and a `.mo`
file compiled from it is what the program reads (see `just translations`).
English is the language of the source, so it needs no catalog, and a
message with no translation is shown in English.

How text is marked, so that `pybabel extract` finds it:
- `gettext` (imported as `_`) and `ngettext` translate when called. Use
  them for text made at the moment it is shown: prompts, errors, hints.
- `gettext_noop` (imported as `N_`) only marks a constant, such as a game's
  name. It is translated where it is shown, so it follows a language
  change made while the program runs.
- In `.kv` files, `tr._("…")` and `tr.ngettext(…)` from
  `word_games.ui.translator`, which redraws the text on a language change.

A message with values uses named fields, formatted after translating:
`_("Saved to {path}.").format(path=path)`. A translator may move the
fields around a sentence, which an f-string would not allow.

Only the user interface is translated. What a teacher writes (titles,
clues, answers) is shown as written, and game files hold no interface
text, so they stay the same in every language.

The module holds no Kivy, so domain code may translate its messages too.
Validation details inside the models stay in English: they never reach
the user, who sees the translated error that wraps them.
"""

import gettext as gettext_module
import locale
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum, auto
from functools import cache
from pathlib import Path
from types import MappingProxyType
from typing import Final


class Language(StrEnum):
    en = auto()
    pl = auto()


SOURCE_LANGUAGE: Final = Language.en
# Each name in its own language: a user who cannot read the current one
# still finds theirs.
LANGUAGE_NAMES: Final[Mapping[Language, str]] = MappingProxyType(
    {Language.en: "English", Language.pl: "Polski"}
)
DOMAIN: Final = "word_games"
LOCALE_DIR: Final = Path(__file__).with_name("locale")

# The variables gettext itself reads, in its order.
_LANGUAGE_VARIABLES: Final = ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")
# Windows names locales in English, e.g. "Polish_Poland".
_LANGUAGE_ALIASES: Final[Mapping[str, Language]] = MappingProxyType(
    {
        "en": Language.en,
        "english": Language.en,
        "pl": Language.pl,
        "polish": Language.pl,
    }
)
_LOCALE_SEPARATORS: Final = re.compile(r"[_.@:\-]")


@dataclass
class _ActiveLanguage:
    language: Language = SOURCE_LANGUAGE


_active: Final = _ActiveLanguage()


@cache
def load_translation(language: Language) -> gettext_module.NullTranslations:
    """Read once per language. A language without a compiled catalog
    falls back to the English of the source."""
    return gettext_module.translation(
        DOMAIN, LOCALE_DIR, languages=[language], fallback=True
    )


def activate(language: Language) -> None:
    _active.language = language


def read_active_language() -> Language:
    return _active.language


def gettext(message: str) -> str:
    return translate(_active.language, message)


def ngettext(singular: str, plural: str, count: int) -> str:
    return translate_plural(_active.language, singular, plural, count)


def translate(language: Language, message: str) -> str:
    """An empty message stays empty. gettext would return the catalog's
    header for it, and a constant shown through `_` may be empty."""
    if not message:
        return message
    return load_translation(language).gettext(message)


def translate_plural(
    language: Language, singular: str, plural: str, count: int
) -> str:
    """Polish has three plural forms; the catalog picks the right one."""
    return load_translation(language).ngettext(singular, plural, count)


def gettext_noop(message: str) -> str:
    return message


def detect_language(
    environment: Mapping[str, str] = os.environ,
) -> Language:
    """The computer's language, if the program has it, else English.

    Read as gettext does, from the first of its variables that is set.
    Programs started from the Windows or macOS desktop usually have none,
    so the locale Python started with comes last.
    """
    candidates = [environment.get(name, "") for name in _LANGUAGE_VARIABLES]
    candidates.append(locale.getlocale()[0] or "")
    for candidate in candidates:
        if (language := _match_language(candidate)) is not None:
            return language
    return SOURCE_LANGUAGE


def _match_language(locale_name: str) -> Language | None:
    """ "pl_PL.UTF-8", "pl:en" or "Polish_Poland" all name Polish."""
    code = _LOCALE_SEPARATORS.split(locale_name.strip().lower(), maxsplit=1)[0]
    return _LANGUAGE_ALIASES.get(code)
