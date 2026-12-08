"""Saved games in the teacher client, where they can be edited too.

Its layout is the shared one, `saved_games.kv`.
"""

from functools import partial

from word_games.assignment.authoring import EditableGame, open_for_editing
from word_games.i18n import gettext_noop as N_
from word_games.ui.background import run_in_background
from word_games.ui.card_grid import MAX_CARD_PIXELS
from word_games.ui.screens.saved_games import SavedGameEntry, SavedGamesScreen
from word_games.ui.teacher_route import TeacherRoute


class TeacherGamesScreen(SavedGamesScreen):
    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.heading = N_("Play & Edit")
        self.editable = True

    def edit(self, entry: SavedGameEntry) -> None:
        run_in_background(
            partial(open_for_editing, entry.path, MAX_CARD_PIXELS),
            on_done=self._open_editor,
            on_error=self._explain,
        )

    def _open_editor(self, saved: EditableGame) -> None:
        """Unless the teacher went elsewhere while the game was loading."""
        if self.manager.current != self.name:
            return
        self.manager.get_screen(TeacherRoute.editor).edit_saved_game(saved)
        self.manager.show(TeacherRoute.editor)

    def _explain(self, error: Exception) -> None:
        self.message = str(error)
