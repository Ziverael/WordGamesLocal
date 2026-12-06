"""Student client: import an assignment file and play it.

Started by `word_games.student.main`, once the sound device is open.

This module must never import teacher-only code. PyInstaller bundles
whatever is reachable from here, so an import of the editor would ship
the authoring screens to students.
"""

from kivy.app import App

from word_games.config.storage import load_settings
from word_games.i18n import gettext as _
from word_games.ui.navigation import Navigator
from word_games.ui.preferences import apply_saved_settings
from word_games.ui.screens.player import PlayerScreen
from word_games.ui.screens.saved_games import SavedGamesScreen
from word_games.ui.screens.settings import SettingsScreen
from word_games.ui.screens.student_home import StudentHomeScreen
from word_games.ui.shared_route import SharedRoute
from word_games.ui.student_route import StudentRoute
from word_games.ui.translator import translator
from word_games.ui.window import connect_window


def build_navigator() -> Navigator:
    navigator = Navigator(StudentRoute.home)
    navigator.add_widget(StudentHomeScreen(name=StudentRoute.home))
    navigator.add_widget(SettingsScreen(name=StudentRoute.settings))
    navigator.add_widget(SavedGamesScreen(name=SharedRoute.saved_games))
    navigator.add_widget(
        PlayerScreen(name=SharedRoute.player, records_progress=True)
    )
    return navigator


class StudentApp(App):
    def build(self) -> Navigator:
        self._show_title()
        translator.bind(language=self._show_title)
        navigator = build_navigator()
        connect_window(navigator)
        return navigator

    def _show_title(self, *_args: object) -> None:
        self.title = _("Word Games - Student")


def start() -> None:
    apply_saved_settings(load_settings())
    StudentApp().run()
