"""Player: loads a saved game and plays it.

The game file is loaded and checked in the background. Crosswords can be
played; other games are not built yet. Answers are compared with the sealed
key in the background too, as scrypt is slow on purpose.

Only the student client keeps the best score in the game file
(`records_progress`). A teacher's test plays leave the file as exported, so
a teacher's score never travels to students.

Under the title are the game's rules, for every game; the "I" button
beside them shows the shortcuts of a game that can be played.
"""

from functools import partial
from pathlib import Path

from kivy.lang import Builder
from kivy.properties import BooleanProperty, ObjectProperty, StringProperty
from kivy.uix.screenmanager import Screen

from word_games.assignment.controller import (
    grade_and_record_attempt,
    grade_attempt,
)
from word_games.assignment.model import Assignment, Grading, StudentAnswers
from word_games.assignment.storage import load_assignment
from word_games.error import InvalidGameContentError
from word_games.game.crossword_play import load_puzzle
from word_games.game.factory import find_subtype
from word_games.game.model import GameType
from word_games.i18n import gettext as _
from word_games.ui import widgets  # noqa: F401  registers the kv widgets
from word_games.ui.background import run_in_background
from word_games.ui.crossword_play.player import CrosswordPlayer
from word_games.ui.game_rules import find_game_rules


class PlayerScreen(Screen):
    heading = StringProperty()
    message = StringProperty()
    rules = StringProperty()
    player = ObjectProperty(None, allownone=True)
    # Follows the player's own, for the "I" button to show it.
    shows_shortcuts = BooleanProperty(defaultvalue=False)
    assignment = ObjectProperty(None, allownone=True)
    records_progress = BooleanProperty(defaultvalue=False)

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._path: Path | None = None

    def describe_unsaved_work(self) -> str | None:
        if self.player is None or not self.player.is_in_progress():
            return None
        return _("Your answers are not submitted and will be lost.")

    def open_game(self, path: Path) -> None:
        self._path = path
        self.assignment = None
        self.player = None
        self.shows_shortcuts = False
        self.rules = ""
        self.ids.game.clear_widgets()
        self.heading = path.stem
        self.message = _("Loading…")
        run_in_background(
            partial(load_assignment, path),
            on_done=self._show_game,
            on_error=self._report_failure,
        )

    def _show_game(self, assignment: Assignment) -> None:
        self.assignment = assignment
        self.heading = assignment.title
        self.rules = find_game_rules(
            assignment.game_type,
            find_subtype(assignment.game_type, assignment.content),
        )
        if assignment.game_type is not GameType.crossword:
            self.message = _("Playing this game is not available yet.")
            return
        try:
            puzzle = load_puzzle(assignment.content)
        except InvalidGameContentError as error:
            self._report_failure(error)
            return
        self.message = ""
        player = CrosswordPlayer(puzzle=puzzle)
        player.bind(
            on_submit=self._check,
            on_close=self._close,
            show_shortcuts=self.setter("shows_shortcuts"),
        )
        self.ids.game.add_widget(player)
        self.player = player

    def _check(self, player: CrosswordPlayer, answers: StudentAnswers) -> None:
        if self.records_progress and self._path is not None:
            task = partial(
                grade_and_record_attempt, self.assignment, answers, self._path
            )
        else:
            task = partial(grade_attempt, self.assignment, answers)
        run_in_background(
            task,
            on_done=partial(self._show_grading, player),
            on_error=player.show_failure,
        )

    def _show_grading(self, player: CrosswordPlayer, grading: Grading) -> None:
        self.assignment = grading.assignment
        player.show_result(grading)

    def _close(self, _player: CrosswordPlayer) -> None:
        self.manager.go_back()

    def _report_failure(self, error: Exception) -> None:
        self.message = _("This game cannot be opened: {error}").format(
            error=error
        )


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
