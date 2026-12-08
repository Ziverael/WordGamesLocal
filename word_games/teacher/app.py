"""Teacher client: author an assignment, test it locally, export it.

Started by `word_games.teacher.main`, once the sound device is open.
"""

from kivy.app import App

from word_games.config.storage import load_settings
from word_games.i18n import gettext as _
from word_games.i18n import gettext_noop as N_
from word_games.ui.game_catalog import GAME_TILES
from word_games.ui.navigation import Navigator
from word_games.ui.preferences import apply_saved_settings
from word_games.ui.screens.editor import EditorScreen
from word_games.ui.screens.game_picker import GamePickerScreen
from word_games.ui.screens.player import PlayerScreen
from word_games.ui.screens.settings import SettingsScreen
from word_games.ui.screens.teacher_games import TeacherGamesScreen
from word_games.ui.screens.teacher_home import TeacherHomeScreen
from word_games.ui.shared_route import SharedRoute
from word_games.ui.teacher_route import TeacherRoute
from word_games.ui.translator import translator
from word_games.ui.window import connect_window


def build_navigator() -> Navigator:
    game_types = GamePickerScreen(name=TeacherRoute.game_types)
    game_types.list_tiles(N_("New Game"), GAME_TILES)
    navigator = Navigator(TeacherRoute.home)
    for screen in (
        TeacherHomeScreen(name=TeacherRoute.home),
        game_types,
        GamePickerScreen(name=TeacherRoute.game_subtypes),
        EditorScreen(name=TeacherRoute.editor),
        SettingsScreen(name=TeacherRoute.settings),
        TeacherGamesScreen(name=SharedRoute.saved_games),
        PlayerScreen(name=SharedRoute.player),
    ):
        navigator.add_widget(screen)
    return navigator


class TeacherApp(App):
    def build(self) -> Navigator:
        self._show_title()
        translator.bind(language=self._show_title)
        navigator = build_navigator()
        connect_window(navigator)
        return navigator

    def _show_title(self, *_args: object) -> None:
        self.title = _("Word Games - Teacher")


def start() -> None:
    apply_saved_settings(load_settings())
    TeacherApp().run()
