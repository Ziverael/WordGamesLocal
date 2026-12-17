"""Matching player: the board and the result.

The rules live in `word_games.game.matching_play`. Checking runs outside:
`on_submit` carries the answers and the screen answers with `show_result`.
In a game checked at once `on_check` carries every card as it is placed,
`show_check` brings back whether it was right, and the game is graded
when the last card has found its place.
"""

from pathlib import Path
from typing import Final

from kivy.clock import Clock
from kivy.lang import Builder
from kivy.properties import (
    BooleanProperty,
    DictProperty,
    ObjectProperty,
    StringProperty,
)
from kivy.uix.boxlayout import BoxLayout

from word_games.assignment.model import Grading, StudentAnswers
from word_games.game.matching_play import (
    MatchingAttempt,
    has_progress,
    is_over,
    place_card,
    read_answers,
    settle_card,
    start_attempt,
    take_back,
    turn_pile,
)
from word_games.game.model import ItemId
from word_games.i18n import gettext as _
from word_games.i18n import ngettext
from word_games.ui import result_bar, widgets  # noqa: F401  registers kv rules
from word_games.ui.confetti import celebrate
from word_games.ui.matching_play.board import MatchingBoard
from word_games.ui.widgets import ask_to_confirm


# How long a wrong card is seen where it was placed, before it goes back.
_WRONG_SECONDS: Final = 0.7


def describe_submission(unplaced: int) -> str:
    checked = _("Answers cannot be changed once they are checked.")
    if unplaced == 0:
        return _("Grade your answers? {checked}").format(checked=checked)
    return ngettext(
        "{count} card is not placed. Grade anyway? {checked}",
        "{count} cards are not placed. Grade anyway? {checked}",
        unplaced,
    ).format(count=unplaced, checked=checked)


class MatchingPlayer(BoxLayout):
    sheet = ObjectProperty()
    attempt = ObjectProperty(MatchingAttempt())
    marks = DictProperty()
    checking = BooleanProperty(defaultvalue=False)
    checking_card = BooleanProperty(defaultvalue=False)
    submitted = BooleanProperty(defaultvalue=False)
    verdict = StringProperty()
    show_shortcuts = BooleanProperty(defaultvalue=False)

    __events__ = ("on_check", "on_submit", "on_close")

    def __init__(self, **kwargs: object) -> None:
        self._asking_to_submit = False
        super().__init__(**kwargs)
        self.board = MatchingBoard(
            sheet=self.sheet, viewport=self.ids.scroll, size_hint_y=None
        )
        self.board.bind(
            on_match=lambda _board, card, target: self.match(card, target),
            on_take_back=lambda _board, card: self.take_back(card),
            on_turn=lambda _board, steps: self.turn_pile(steps),
            on_finish=lambda _board: self.press_enter(),
        )
        self.bind(
            attempt=self.board.setter("attempt"),
            marks=self.board.setter("marks"),
        )
        self.ids.scroll.add_widget(self.board)
        self.retake()

    def on_check(self, card: ItemId, target: ItemId) -> None: ...

    def on_submit(self, answers: StudentAnswers) -> None: ...

    def on_close(self) -> None: ...

    # Playing

    def take_keyboard(self) -> None:
        self.board.take_keyboard()

    def match(self, card: ItemId, target: ItemId) -> None:
        if self._is_locked():
            return
        before = self.attempt
        self.attempt = place_card(self.sheet, before, card, target)
        if self.attempt is before:
            return
        self.verdict = ""
        if self.sheet.checks_at_once:
            self.checking_card = True
            self.dispatch("on_check", card, target)

    def take_back(self, card: ItemId) -> None:
        if not self._is_locked():
            self.attempt = take_back(self.attempt, card)

    def turn_pile(self, steps: int) -> None:
        if not self._is_locked():
            self.attempt = turn_pile(self.attempt, steps)

    def show_check(self, card: ItemId, right: bool) -> None:  # noqa: FBT001
        """A wrong card stays for a moment, to be seen there."""
        self.marks = {**self.marks, card: right}
        if right:
            self._settle(card, right=True)
            return
        self.verdict = _("“{text}” does not belong there.").format(
            text=self._find_text(card)
        )
        Clock.schedule_once(
            lambda _dt: self._settle(card, right=False), _WRONG_SECONDS
        )

    def show_check_failure(self, card: ItemId, error: Exception) -> None:
        self.checking_card = False
        self.attempt = take_back(self.attempt, card)
        self.show_failure(error)

    def _settle(self, card: ItemId, *, right: bool) -> None:
        self.checking_card = False
        if not right:
            self.marks = {
                other: mark
                for other, mark in self.marks.items()
                if other != card
            }
        self.attempt = settle_card(self.attempt, card, right=right)
        if is_over(self.sheet, self.attempt):
            self._send_answers()

    def _find_text(self, card: ItemId) -> str:
        return next(
            item.text for item in self.sheet.cards if item.item_id == card
        )

    # Grading

    def press_enter(self) -> None:
        """Grades; after the result, closes the game."""
        if self.submitted:
            self.close()
        else:
            self.submit()

    def submit(self) -> None:
        if self._is_locked() or self._asking_to_submit:
            return
        self._asking_to_submit = True
        prompt = ask_to_confirm(
            describe_submission(len(self.attempt.pile)),
            _("Grade"),
            self._send_answers,
        )
        prompt.bind(on_dismiss=self._stop_asking_to_submit)

    def is_in_progress(self) -> bool:
        return not (self.checking or self.submitted) and has_progress(
            self.attempt
        )

    def show_result(self, grading: Grading) -> None:
        self.checking = False
        self.submitted = True
        self.marks = self._mark_cards(grading.correct)
        correct, total = grading.score
        self.verdict = self._describe_score(correct, total)
        self.ids.result.show_score(correct, total)
        self.board.focus = True
        if correct == total:
            celebrate()

    def _mark_cards(self, correct: frozenset[ItemId]) -> dict[ItemId, bool]:
        """Checked at once, every placed card is right by now: one that took
        more tries stays plain, for a cross would say it is wrong."""
        return {
            card: card in correct
            for card in self.attempt.placed
            if card in correct or not self.sheet.checks_at_once
        }

    def _describe_score(self, correct: int, total: int) -> str:
        if correct == total:
            return _("Full score!")
        if self.sheet.checks_at_once:
            return ngettext(
                "{correct} of {total} card right at the first try",
                "{correct} of {total} cards right at the first try",
                total,
            ).format(correct=correct, total=total)
        return ngettext(
            "{correct} of {total} card right",
            "{correct} of {total} cards right",
            total,
        ).format(correct=correct, total=total)

    def show_failure(self, error: Exception) -> None:
        self.checking = False
        self.verdict = _("Your answers could not be checked: {error}").format(
            error=error
        )

    def retake(self) -> None:
        self.submitted = False
        self.verdict = ""
        self.marks = {}
        self.ids.result.clear_score()
        self.attempt = start_attempt(self.sheet)

    def toggle_shortcuts(self) -> None:
        self.show_shortcuts = not self.show_shortcuts

    def close(self) -> None:
        self.dispatch("on_close")

    def _send_answers(self) -> None:
        self._asking_to_submit = False
        if self._is_locked():
            return
        self.checking = True
        self.dispatch("on_submit", read_answers(self.sheet, self.attempt))

    def _stop_asking_to_submit(self, *_args: object) -> None:
        self._asking_to_submit = False

    def _is_locked(self) -> bool:
        return self.checking or self.checking_card or self.submitted

    def _lock_board(self, *_args: object) -> None:
        self.board.locked = self._is_locked()

    on_checking = on_checking_card = on_submitted = _lock_board


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
