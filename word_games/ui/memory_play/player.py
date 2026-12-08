"""Memory player: the cards, the tries and time so far, and the result.

The rules live in `word_games.game.memory_play`. Whether two cards match is
asked outside, with `on_compare`, and answered with `show_comparison`. The
clock starts with the first card turned and stops with the last pair found,
which submits the game by itself. Submitting earlier asks first.

Once every pair is found the time is compared with `record`, the best one
so far: the gauge shows the time and, under it, the difference, and only a
new record is celebrated. The record is kept here too, so it also works for a teacher,
whose test plays are not saved.
"""

from collections.abc import Mapping
from pathlib import Path
from time import monotonic
from typing import Final

from kivy.clock import Clock, ClockEvent
from kivy.graphics.texture import Texture
from kivy.lang import Builder
from kivy.properties import (
    BooleanProperty,
    NumericProperty,
    ObjectProperty,
    StringProperty,
)
from kivy.uix.boxlayout import BoxLayout

from word_games.assignment.model import Effort, Grading, StudentAnswers
from word_games.game.memory import choose_grid
from word_games.game.memory_play import (
    MemoryAttempt,
    beats_record,
    cancel_try,
    compare_with_record,
    count_found_pairs,
    count_pairs,
    has_progress,
    is_try_complete,
    move_cursor,
    read_pairs,
    settle_try,
    start_attempt,
    turn_back,
    turn_card,
)
from word_games.game.model import ItemId
from word_games.i18n import gettext as _
from word_games.i18n import ngettext
from word_games.picture import PictureName
from word_games.ui import result_bar, widgets  # noqa: F401  registers kv rules
from word_games.ui.card_grid import CardLook
from word_games.ui.confetti import celebrate
from word_games.ui.effort import (
    describe_effort,
    format_difference,
    format_duration,
)
from word_games.ui.memory_play.board import (
    MemoryCards,  # noqa: F401  used in kv
)
from word_games.ui.widgets import ask_to_confirm


_LOOK_SECONDS: Final = 1.5
_TICK_SECONDS: Final = 0.2


def describe_submission(missing: int) -> str:
    return ngettext(
        "{count} pair is not found yet. Submit anyway?",
        "{count} pairs are not found yet. Submit anyway?",
        missing,
    ).format(count=missing)


class MemoryPlayer(BoxLayout):
    board = ObjectProperty()
    pictures: Mapping[PictureName, Texture] = ObjectProperty({})
    attempt = ObjectProperty(MemoryAttempt())
    active = NumericProperty(None, allownone=True)
    record = NumericProperty(None, allownone=True)
    seconds = NumericProperty(0)
    tries = NumericProperty(0)
    found = NumericProperty(0)
    pairs = NumericProperty(0)
    checking = BooleanProperty(defaultvalue=False)
    submitted = BooleanProperty(defaultvalue=False)
    verdict = StringProperty()
    show_shortcuts = BooleanProperty(defaultvalue=False)

    __events__ = ("on_compare", "on_submit", "on_close")

    def __init__(self, **kwargs: object) -> None:
        self._asking_to_submit = False
        self._started_at: float | None = None
        self._ticking: ClockEvent | None = None
        self._turning_back: ClockEvent | None = None
        super().__init__(**kwargs)
        self.retake()

    def on_compare(self, first: ItemId, second: ItemId) -> None: ...

    def on_submit(self, answers: StudentAnswers, effort: Effort) -> None: ...

    def on_close(self) -> None: ...

    def on_attempt(self, _player: object, attempt: MemoryAttempt) -> None:
        self.tries = attempt.tries
        self.pairs = count_pairs(attempt)
        self.found = count_found_pairs(attempt)

    def press_card(self, place: int) -> None:
        if self._is_locked():
            return
        self.active = place
        self.turn_active()

    def turn_active(self) -> None:
        if self._is_locked() or self.active is None:
            return
        attempt = turn_card(
            self.attempt, self.attempt.cards[self.active].item_id
        )
        if attempt == self.attempt:
            return
        self._stop_turning_back()
        self._start_clock()
        self.verdict = ""
        self.attempt = attempt
        if is_try_complete(attempt):
            self.dispatch("on_compare", *attempt.turned)

    def take_keyboard(self) -> None:
        """Marks the card in the top left corner, unless one is marked."""
        self.ids.cards.focus = True
        if self.active is None and not self._is_locked():
            self.active = 0

    def move(self, offset: tuple[int, int]) -> None:
        if self._is_locked():
            return
        cards = len(self.attempt.cards)
        self.active = (
            0
            if self.active is None
            else move_cursor(self.active, offset, choose_grid(cards), cards)
        )

    def show_comparison(self, matches: bool) -> None:  # noqa: FBT001  callback
        if self._is_locked():
            return
        self.attempt = settle_try(self.attempt, matches=matches)
        if not matches:
            self._turning_back = Clock.schedule_once(
                self._turn_back, _LOOK_SECONDS
            )
        elif self.found == self.pairs:
            self._send_pairs()

    def show_comparison_failure(self, error: Exception) -> None:
        self.attempt = cancel_try(self.attempt)
        self._show_error(error)

    def submit(self) -> None:
        if self._is_locked() or self._asking_to_submit:
            return
        if self.found == self.pairs:
            # Only after a check that failed: nothing is left to ask.
            self._send_pairs()
            return
        self._asking_to_submit = True
        prompt = ask_to_confirm(
            describe_submission(self.pairs - self.found),
            _("Submit"),
            self._send_pairs,
        )
        prompt.bind(on_dismiss=self._stop_asking_to_submit)

    def finish(self) -> None:
        """Enter: submits, and once the result is shown, closes."""
        if self.submitted:
            self.close()
        else:
            self.submit()

    def is_in_progress(self) -> bool:
        return not self._is_locked() and has_progress(self.attempt)

    def show_result(self, grading: Grading) -> None:
        self.checking = False
        self.submitted = True
        correct, total = grading.score
        if correct == total:
            self._show_time()
            return
        self.verdict = ngettext(
            "{correct} of {total} pair found: {effort}",
            "{correct} of {total} pairs found: {effort}",
            total,
        ).format(
            correct=correct,
            total=total,
            effort=describe_effort(self._read_effort()),
        )
        self.ids.result.show_score(correct, total)

    def _show_time(self) -> None:
        record, effort = self.record, describe_effort(self._read_effort())
        self.ids.result.show_level(
            compare_with_record(self.seconds, record),
            format_duration(self.seconds),
            format_difference(self.seconds, record),
        )
        if beats_record(self.seconds, record):
            self.record = self.seconds
            self.verdict = _("New record: {effort}").format(effort=effort)
            celebrate()
        else:
            self.verdict = _(
                "All pairs found: {effort}. Your record: {record}"
            ).format(effort=effort, record=format_duration(record))

    def show_failure(self, error: Exception) -> None:
        self.checking = False
        self._show_error(error)

    def retake(self) -> None:
        self._stop_clock()
        self._stop_turning_back()
        self._started_at = None
        self.seconds = 0
        self.active = None
        self.submitted = False
        self.verdict = ""
        self.ids.result.clear_score()
        self._deal(start_attempt(self.board))

    def toggle_shortcuts(self) -> None:
        self.show_shortcuts = not self.show_shortcuts

    def close(self) -> None:
        self.dispatch("on_close")

    def _deal(self, attempt: MemoryAttempt) -> None:
        """New cards replace the old ones, whose faces must not be seen
        while they turn back."""
        cards = self.ids.cards
        cards.show_cards([])
        cards.show_cards(
            [
                CardLook(
                    card.text or "",
                    self.pictures[card.picture] if card.picture else None,
                )
                for card in attempt.cards
            ]
        )
        self.attempt = attempt

    def _send_pairs(self) -> None:
        self._asking_to_submit = False
        if self._is_locked():
            return
        self._stop_clock()
        self._stop_turning_back()
        self.checking = True
        # The cards keep the keyboard, for Enter to close once the result
        # is shown.
        self.ids.cards.focus = True
        self.dispatch(
            "on_submit", read_pairs(self.attempt), self._read_effort()
        )

    def _read_effort(self) -> Effort:
        return Effort(tries=self.attempt.tries, seconds=self.seconds)

    def _show_error(self, error: Exception) -> None:
        self.verdict = _("Your answers could not be checked: {error}").format(
            error=error
        )

    def _start_clock(self) -> None:
        if self._ticking is None:
            # After a failed check the clock goes on from where it stopped.
            self._started_at = monotonic() - self.seconds
            self._ticking = Clock.schedule_interval(self._tick, _TICK_SECONDS)

    def _tick(self, _dt: float) -> None:
        if self._started_at is not None:
            self.seconds = int(monotonic() - self._started_at)

    def _stop_clock(self) -> None:
        if self._ticking is not None:
            self._tick(0)
            self._ticking.cancel()
            self._ticking = None

    def _turn_back(self, _dt: float) -> None:
        self.attempt = turn_back(self.attempt)

    def _stop_turning_back(self) -> None:
        if self._turning_back is not None:
            self._turning_back.cancel()
            self._turning_back = None

    def _stop_asking_to_submit(self, *_args: object) -> None:
        self._asking_to_submit = False

    def _is_locked(self) -> bool:
        return self.checking or self.submitted


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
