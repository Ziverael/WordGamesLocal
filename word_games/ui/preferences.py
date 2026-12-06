"""User preferences in effect right now, other than colours and language.

Like `palette`, these are Kivy properties, so widgets that use them follow
changes made in Settings. Saved values are applied once at start-up.
"""

from typing import Final

from kivy.event import EventDispatcher
from kivy.properties import BooleanProperty

from word_games.config.app import AppSettings
from word_games.i18n import detect_language
from word_games.ui.palette import palette
from word_games.ui.translator import translator


class ActivePreferences(EventDispatcher):
    use_system_cursor = BooleanProperty(defaultvalue=False)


preferences: Final = ActivePreferences()


def apply_saved_settings(settings: AppSettings) -> None:
    palette.apply_theme(settings.theme)
    translator.language = settings.language or detect_language()
    preferences.use_system_cursor = settings.use_system_cursor
