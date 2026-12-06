"""The interface language, for `.kv` rules to follow.

A kv rule `text: tr._("Submit")` is evaluated once, unless it reads a
property that changes. `_` here is such a property: the gettext function of
the current language, replaced when `language` changes, so every rule that
calls it is evaluated again and the whole interface switches at once, as
it does for a new colour theme.

Python code translates with `word_games.i18n`, which this keeps in step.
"""

from collections.abc import Callable
from functools import partial
from typing import Final

from kivy.event import EventDispatcher
from kivy.properties import AliasProperty, OptionProperty

from word_games.i18n import (
    SOURCE_LANGUAGE,
    Language,
    activate,
    translate,
    translate_plural,
)


class Translator(EventDispatcher):
    language = OptionProperty(SOURCE_LANGUAGE, options=list(Language))

    def _read_gettext(self) -> Callable[[str], str]:
        return partial(translate, self.language)

    def _read_ngettext(self) -> Callable[[str, str, int], str]:
        return partial(translate_plural, self.language)

    _ = AliasProperty(_read_gettext, None, bind=["language"], cache=True)
    ngettext = AliasProperty(
        _read_ngettext, None, bind=["language"], cache=True
    )

    def on_language(self, _translator: object, language: Language) -> None:
        activate(language)


translator: Final = Translator()
