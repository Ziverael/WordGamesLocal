"""Crossword player: the board, its clues or letter key, and the result.

The rules live in `word_games.game.crossword_play`; this widget keeps the
cursor and the writing direction and calls a rule for every key. Checking
runs outside: `on_submit` carries the words written, and the screen
answers with `show_result` once the sealed answers have been compared.
Until Retake, the board stays as it was checked.

The shortcuts are listed in the side panel, shown by the screen's "I"
button through `toggle_shortcuts`.
"""

from pathlib import Path

from kivy.factory import Factory
from kivy.lang import Builder
from kivy.properties import BooleanProperty, ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout

from word_games.assignment.model import Grading, StudentAnswers
from word_games.game.crossword import CrosswordLayout, Direction
from word_games.game.crossword_play import (
    CrosswordAttempt,
    choose_direction,
    count_unfinished_words,
    enter_letter,
    erase_letter,
    find_word,
    has_progress,
    list_cells,
    list_clues,
    mark_cells,
    move_cursor,
    read_letter_key,
    read_words,
    start_attempt,
    step_in_word,
    step_word,
)
from word_games.game.grid import Cell
from word_games.i18n import gettext as _
from word_games.i18n import gettext_noop as N_
from word_games.i18n import ngettext
from word_games.ui import result_bar, widgets  # noqa: F401  registers kv rules
from word_games.ui.confetti import celebrate
from word_games.ui.crossword_play.board import (
    CrosswordBoard,  # noqa: F401  used in kv
)
from word_games.ui.widgets import ask_to_confirm


_CLUE_HEADINGS = {
    Direction.horizontal: N_("Across"),
    Direction.vertical: N_("Down"),
}


def describe_submission(unfinished: int) -> str:
    checked = _("Answers cannot be changed once they are checked.")
    if unfinished == 0:
        return _("Grade your answers? {checked}").format(checked=checked)
    return ngettext(
        "{count} word is not complete. Grade anyway? {checked}",
        "{count} words are not complete. Grade anyway? {checked}",
        unfinished,
    ).format(count=unfinished, checked=checked)


class CrosswordPlayer(BoxLayout):
    puzzle = ObjectProperty(None, allownone=True)
    attempt = ObjectProperty(CrosswordAttempt())
    active = ObjectProperty(None, allownone=True)
    direction = ObjectProperty(Direction.horizontal)
    marks = ObjectProperty({})
    checking = BooleanProperty(defaultvalue=False)
    submitted = BooleanProperty(defaultvalue=False)
    verdict = StringProperty()
    show_shortcuts = BooleanProperty(defaultvalue=False)

    __events__ = ("on_submit", "on_close")

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._asking_to_submit = False
        self.retake()

    def on_submit(self, answers: StudentAnswers) -> None: ...

    def on_close(self) -> None: ...

    def press_cell(self, cell: Cell) -> None:
        if self._is_locked() or cell not in list_cells(self.puzzle):
            return
        if cell == self.active:
            self.toggle_direction()
            return
        self.direction = choose_direction(self.puzzle, cell, self.direction)
        self.active = cell

    def write(self, text: str) -> None:
        if self._is_locked() or self.active is None:
            return
        self.attempt = enter_letter(
            self.puzzle, self.attempt, self.active, text
        )
        self.active = step_in_word(self.puzzle, self.active, self.direction, 1)

    def backspace(self) -> None:
        """Erases the cell, or the one before it when it is empty."""
        if self._is_locked() or self.active is None:
            return
        if self.active not in self.attempt.letters:
            self.active = step_in_word(
                self.puzzle, self.active, self.direction, -1
            )
        self.attempt = erase_letter(self.puzzle, self.attempt, self.active)

    def toggle_direction(self) -> None:
        if self._is_locked() or self.active is None:
            return
        other = (
            Direction.vertical
            if self.direction == Direction.horizontal
            else Direction.horizontal
        )
        self.direction = choose_direction(self.puzzle, self.active, other)

    def take_keyboard(self) -> None:
        """Goes to the first word, unless the cursor is in one."""
        self.ids.board.focus = True
        if self.active is None:
            self.jump_to_word(1)

    def jump_to_word(self, steps: int) -> None:
        """Tab: to the first cell of the next word, writing its way."""
        if self._is_locked():
            return
        current = (
            None
            if self.active is None
            else find_word(self.puzzle, self.active, self.direction)
        )
        word = step_word(self.puzzle, current, steps)
        self.direction = word.direction
        self.active = word.cells[0]

    def move(self, offset: tuple[int, int]) -> None:
        if self._is_locked() or self.active is None:
            return
        self.active = move_cursor(self.puzzle, self.active, offset)

    def submit(self) -> None:
        """Asks first: answers cannot be changed once checked."""
        if self._is_locked() or self._asking_to_submit:
            return
        self._asking_to_submit = True
        prompt = ask_to_confirm(
            describe_submission(
                count_unfinished_words(self.puzzle, self.attempt)
            ),
            _("Grade"),
            self._send_answers,
        )
        prompt.bind(on_dismiss=self._stop_asking_to_submit)

    def finish(self) -> None:
        """Enter: submits, and once the result is shown, closes."""
        if self.submitted:
            self.close()
        else:
            self.submit()

    def is_in_progress(self) -> bool:
        """Written in and not yet sent: leaving would lose the answers.
        Once sent they are checked, and a student's score kept, even if the
        player leaves meanwhile."""
        return not self._is_locked() and has_progress(self.attempt)

    def _send_answers(self) -> None:
        self._asking_to_submit = False
        if self._is_locked():
            return
        self.checking = True
        # The board keeps the keyboard, for Enter to close once the result
        # is shown.
        self.ids.board.focus = True
        self.dispatch("on_submit", read_words(self.puzzle, self.attempt))

    def _stop_asking_to_submit(self, *_args: object) -> None:
        self._asking_to_submit = False

    def show_result(self, grading: Grading) -> None:
        self.checking = False
        self.submitted = True
        self.marks = mark_cells(self.puzzle, grading.correct)
        correct, total = grading.score
        self.verdict = (
            _("Full score!")
            if correct == total
            else ngettext(
                "{correct} of {total} word correct",
                "{correct} of {total} words correct",
                total,
            ).format(correct=correct, total=total)
        )
        self.ids.result.show_score(correct, total)
        if correct == total:
            celebrate()

    def show_failure(self, error: Exception) -> None:
        self.checking = False
        self.verdict = _("Your answers could not be checked: {error}").format(
            error=error
        )

    def retake(self) -> None:
        self.attempt = start_attempt(self.puzzle)
        self.marks = {}
        self.active = None
        self.submitted = False
        self.verdict = ""
        self.ids.result.clear_score()
        self._list_clues()

    def toggle_shortcuts(self) -> None:
        """Shown in the side panel, which unfolds if it was folded away."""
        self.show_shortcuts = not self.show_shortcuts
        if self.show_shortcuts and self.ids.side_panel.is_folded:
            self.ids.side_panel.toggle()

    def close(self) -> None:
        self.dispatch("on_close")

    def _is_locked(self) -> bool:
        return self.checking or self.submitted

    def on_attempt(self, *_args: object) -> None:
        if self.puzzle.layout is CrosswordLayout.codeword:
            self._list_clues()

    def _list_clues(self) -> None:
        """Clues by direction, or a codeword's letter key as solved so far."""
        container = self.ids.clues
        container.clear_widgets()
        if self.puzzle.layout is CrosswordLayout.codeword:
            container.add_widget(Factory.ClueHeading(text=_("Letter key")))
            for code, letter in read_letter_key(
                self.puzzle, self.attempt
            ).items():
                container.add_widget(
                    Factory.ClueLine(text=f"{code}    {letter or '·'}")
                )
            return
        for direction, heading in _CLUE_HEADINGS.items():
            clues = list_clues(self.puzzle, direction)
            if not clues:
                continue
            container.add_widget(Factory.ClueHeading(text=_(heading)))
            for entry in clues:
                container.add_widget(
                    Factory.ClueLine(
                        text=f"{entry.number}. {entry.clue} ({len(entry.cells)})"
                    )
                )


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
