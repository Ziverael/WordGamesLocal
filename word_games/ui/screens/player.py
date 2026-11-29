"""Player: loads a saved game to play it.

Playing itself is not built yet; the screen loads and checks the game file
in the background and shows its title.
"""

from functools import partial
from pathlib import Path

from kivy.lang import Builder
from kivy.properties import ObjectProperty, StringProperty
from kivy.uix.screenmanager import Screen

from word_games.assignment.model import Assignment
from word_games.assignment.storage import load_assignment
from word_games.ui import widgets  # noqa: F401  registers the kv widgets
from word_games.ui.background import run_in_background


class PlayerScreen(Screen):
    heading = StringProperty()
    message = StringProperty()
    assignment = ObjectProperty(None, allownone=True)

    def open_game(self, path: Path) -> None:
        self.assignment = None
        self.heading = path.stem
        self.message = "Loading…"
        run_in_background(
            partial(load_assignment, path),
            on_done=self._show_game,
            on_error=self._report_failure,
        )

    def _show_game(self, assignment: Assignment) -> None:
        self.assignment = assignment
        self.heading = assignment.title
        self.message = "Playing this game is not available yet."

    def _report_failure(self, error: Exception) -> None:
        self.message = f"This game cannot be opened: {error}"


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
