"""Quiz player: one question at a time, its options, the time, and the
result.

The rules live in `word_games.game.quiz_play`. In a quiz that shows
answers at once, a choice is checked outside, with `on_check`, and answered
with `show_mark`. Grading runs outside too: `on_submit` carries the chosen
options and the screen answers with `show_result`, after which every
question can be looked at again with its right answer.

Keys: up and down pick an option, Enter chooses it, Enter again goes on,
and left and right go to the previous and next question.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Final

from kivy.clock import Clock, ClockEvent
from kivy.lang import Builder
from kivy.properties import (
    BooleanProperty,
    NumericProperty,
    ObjectProperty,
    StringProperty,
)
from kivy.uix.behaviors import ButtonBehavior, FocusBehavior
from kivy.uix.boxlayout import BoxLayout

from word_games.assignment.model import Grading, StudentAnswers
from word_games.game.model import ItemId
from word_games.game.quiz import OPTION_LETTERS
from word_games.game.quiz_play import (
    Mark,
    QuizAttempt,
    can_go_to,
    choose,
    count_unanswered,
    go_to,
    has_progress,
    is_over,
    look_at,
    needs_check_now,
    read_answers,
    read_question,
    read_time_left,
    review_attempt,
    settle_choice,
    spend_time,
    start_attempt,
)
from word_games.i18n import gettext as _
from word_games.i18n import ngettext
from word_games.ui import result_bar, widgets  # noqa: F401  registers kv rules
from word_games.ui.clip_player import play_clip, stop_clip
from word_games.ui.confetti import celebrate
from word_games.ui.effort import format_duration
from word_games.ui.hover import HoverBehavior
from word_games.ui.keyboard import ENTER_KEYS
from word_games.ui.question_strip import (  # noqa: F401  used in kv
    BoxLook,
    QuestionStrip,
)
from word_games.ui.widgets import ask_to_confirm


_TICK_SECONDS: Final = 0.25
_ARROWS: Final = {"up": -1, "down": 1}
_STEPS: Final = {"left": -1, "right": 1}


def describe_submission(unanswered: int) -> str:
    checked = _("Answers cannot be changed once they are checked.")
    if unanswered == 0:
        return _("Grade your answers? {checked}").format(checked=checked)
    return ngettext(
        "{count} question is not answered. Grade anyway? {checked}",
        "{count} questions are not answered. Grade anyway? {checked}",
        unanswered,
    ).format(count=unanswered, checked=checked)


class OptionButton(HoverBehavior, ButtonBehavior, BoxLayout):
    """`mark` is "", "right" or "wrong"; `chosen` and `highlighted` show the
    player's choice and the keyboard's place."""

    letter = StringProperty()
    text = StringProperty()
    chosen = BooleanProperty(defaultvalue=False)
    highlighted = BooleanProperty(defaultvalue=False)
    mark = StringProperty()


class QuizKeys(FocusBehavior, BoxLayout):
    """Holds the options, and the keyboard while the quiz is played."""

    __events__ = ("on_arrow", "on_step", "on_enter")

    def on_arrow(self, offset: int) -> None: ...

    def on_step(self, offset: int) -> None: ...

    def on_enter(self) -> None: ...

    def keyboard_on_key_down(
        self,
        _window: object,
        keycode: tuple[int, str],
        _text: str,
        _modifiers: list[str],
    ) -> bool:
        name = keycode[1]
        if name in _ARROWS:
            self.dispatch("on_arrow", _ARROWS[name])
        elif name in _STEPS:
            self.dispatch("on_step", _STEPS[name])
        elif name in ENTER_KEYS:
            self.dispatch("on_enter")
        else:
            # Tab and the rest stay here: Kivy would hand the keyboard on.
            return name != "escape"
        return True

    def keyboard_on_key_up(
        self, _window: object, keycode: tuple[int, str]
    ) -> bool:
        """Keeps the keyboard when Esc is released, as `CellGrid` does."""
        return keycode[1] == "escape"


class QuizPlayer(BoxLayout):
    sheet = ObjectProperty()
    pictures: Mapping[str, object] = ObjectProperty({})
    sounds: Mapping[str, Path] = ObjectProperty({})
    attempt = ObjectProperty(QuizAttempt())
    highlighted = NumericProperty(None, allownone=True)
    checking_choice = BooleanProperty(defaultvalue=False)
    checking = BooleanProperty(defaultvalue=False)
    submitted = BooleanProperty(defaultvalue=False)
    verdict = StringProperty()
    show_shortcuts = BooleanProperty(defaultvalue=False)
    position = StringProperty()
    time_left = StringProperty()
    question_text = StringProperty()
    picture = ObjectProperty(None, allownone=True)
    has_sound = BooleanProperty(defaultvalue=False)
    can_go_back = BooleanProperty(defaultvalue=False)
    is_last = BooleanProperty(defaultvalue=False)
    shows_strip = BooleanProperty(defaultvalue=False)

    __events__ = ("on_check", "on_submit", "on_close")

    def __init__(self, **kwargs: object) -> None:
        self._asking_to_submit = False
        self._ticking: ClockEvent | None = None
        self._options: list[OptionButton] = []
        super().__init__(**kwargs)
        self.retake()

    def on_check(
        self, item_id: ItemId, options: list[str], chosen: int
    ) -> None: ...

    def on_submit(self, answers: StudentAnswers) -> None: ...

    def on_close(self) -> None: ...

    # Playing

    def take_keyboard(self) -> None:
        self.ids.quiz_keys.focus = True
        if self.highlighted is None:
            self.highlighted = 0

    def move_highlight(self, offset: int) -> None:
        count = len(read_question(self.sheet, self.attempt).options)
        start = (
            -1
            if self.highlighted is None and offset > 0
            else self.highlighted or 0
        )
        self.highlighted = (start + offset) % count

    def press_option(self, index: int) -> None:
        self.highlighted = index
        self._choose(index)

    def press_enter(self) -> None:
        """Chooses the marked option; on an answered question, goes on."""
        question = read_question(self.sheet, self.attempt)
        answered = question.item_id in self.attempt.chosen
        if self.highlighted is None or (
            answered
            and (
                question.item_id in self.attempt.locked
                or self.attempt.chosen[question.item_id] == self.highlighted
            )
        ):
            self.go_next()
            return
        self._choose(self.highlighted)

    def step(self, offset: int) -> None:
        if offset < 0:
            self.go_back()
        else:
            self.go_next()

    def go_next(self) -> None:
        """After the last question, grades."""
        if self.attempt.current + 1 >= len(self.sheet.questions):
            if not self.submitted:
                self.submit()
            return
        self.go_to(self.attempt.current + 1)

    def go_back(self) -> None:
        self.go_to(self.attempt.current - 1)

    def go_to(self, place: int) -> None:
        if self.checking_choice:
            return
        if self.submitted:
            if 0 <= place < len(self.sheet.questions):
                self.attempt = look_at(self.sheet, self.attempt, place)
            return
        self.attempt = go_to(self.sheet, self.attempt, place)

    def show_mark(self, item_id: ItemId, mark: Mark) -> None:
        self.checking_choice = False
        if not self._is_locked():
            self.attempt = settle_choice(self.attempt, item_id, mark)
            self._grade_if_over()

    def show_choice_failure(self, error: Exception) -> None:
        self.checking_choice = False
        self._show_error(error)

    def play_sound(self) -> None:
        name = read_question(self.sheet, self.attempt).sound
        if name is not None and name in self.sounds:
            play_clip(self.sounds[name])

    # Grading

    def submit(self) -> None:
        if self._is_locked() or self.checking_choice or self._asking_to_submit:
            return
        self._asking_to_submit = True
        prompt = ask_to_confirm(
            describe_submission(count_unanswered(self.sheet, self.attempt)),
            _("Grade"),
            self._send_answers,
        )
        prompt.bind(on_dismiss=self._stop_asking_to_submit)

    def finish(self) -> None:
        if self.submitted:
            self.close()

    def is_in_progress(self) -> bool:
        return not self._is_locked() and has_progress(self.attempt)

    def show_result(self, grading: Grading) -> None:
        """Every question gets its mark, and is open to look at again."""
        self.checking = False
        self.submitted = True
        marks = {
            question.item_id: _mark_from(
                question.options, grading, question.item_id, self.attempt
            )
            for question in self.sheet.questions
        }
        self.attempt = review_attempt(self.attempt, marks)
        correct, total = grading.score
        self.verdict = (
            _("Full score!")
            if correct == total
            else ngettext(
                "{correct} of {total} question right",
                "{correct} of {total} questions right",
                total,
            ).format(correct=correct, total=total)
        )
        self.ids.result.show_score(correct, total)
        self.ids.quiz_keys.focus = True
        if correct == total:
            celebrate()

    def show_failure(self, error: Exception) -> None:
        self.checking = False
        self._show_error(error)

    def retake(self) -> None:
        stop_clip()
        self._stop_clock()
        self.submitted = False
        self.verdict = ""
        self.highlighted = None
        self.ids.result.clear_score()
        self.shows_strip = self.sheet.settings.allows_going_back
        self.attempt = start_attempt(self.sheet)
        if read_time_left(self.sheet, self.attempt) is not None:
            self._ticking = Clock.schedule_interval(self._tick, _TICK_SECONDS)

    def toggle_shortcuts(self) -> None:
        self.show_shortcuts = not self.show_shortcuts

    def close(self) -> None:
        stop_clip()
        self._stop_clock()
        self.dispatch("on_close")

    # Showing

    def on_attempt(self, _player: object, attempt: QuizAttempt) -> None:
        question = read_question(self.sheet, attempt)
        if question.item_id != getattr(self, "_shown", None):
            self._shown = question.item_id
            self.highlighted = None
            self._show_question()
        self._show_options()
        self._show_strip()
        self._show_time()

    def _show_question(self) -> None:
        stop_clip()
        question = read_question(self.sheet, self.attempt)
        total = len(self.sheet.questions)
        self.position = _("Question {number} of {total}").format(
            number=self.attempt.current + 1, total=total
        )
        self.is_last = self.attempt.current + 1 == total
        self.question_text = question.text
        self.picture = self.pictures.get(question.picture or "")
        self.has_sound = question.sound in self.sounds
        self.can_go_back = can_go_to(
            self.sheet, self.attempt, self.attempt.current - 1
        )
        if self.has_sound and not self.submitted:
            self.play_sound()

    def on_highlighted(self, *_args: object) -> None:
        self._show_options()

    def _show_options(self) -> None:
        question = read_question(self.sheet, self.attempt)
        container = self.ids.options
        while len(self._options) > len(question.options):
            container.remove_widget(self._options.pop())
        while len(self._options) < len(question.options):
            button = OptionButton()
            place = len(self._options)
            button.bind(
                on_release=lambda _button, place=place: self.press_option(place)
            )
            self._options.append(button)
            container.add_widget(button)
        chosen = self.attempt.chosen.get(question.item_id)
        mark = self.attempt.marks.get(question.item_id)
        for index, (button, text) in enumerate(
            zip(self._options, question.options, strict=True)
        ):
            button.letter = f"{OPTION_LETTERS[index]}."
            button.text = text
            button.chosen = chosen == index
            button.highlighted = self.highlighted == index
            button.mark = _describe_mark(index, chosen, mark)

    def _show_strip(self) -> None:
        self.ids.strip.show_boxes(
            [
                BoxLook(
                    current=place == self.attempt.current,
                    state=_describe_box(self.attempt, question.item_id),
                )
                for place, question in enumerate(self.sheet.questions)
            ]
        )

    def _show_time(self) -> None:
        left = read_time_left(self.sheet, self.attempt)
        self.time_left = (
            ""
            if left is None or self.submitted
            else _("Time left: {time}").format(time=format_duration(int(left)))
        )

    def _choose(self, index: int) -> None:
        if self._is_locked() or self.checking_choice:
            return
        attempt = choose(self.sheet, self.attempt, index)
        if attempt == self.attempt:
            return
        self.attempt = attempt
        if needs_check_now(self.sheet):
            question = read_question(self.sheet, attempt)
            self.checking_choice = True
            self.dispatch(
                "on_check", question.item_id, list(question.options), index
            )

    def _tick(self, dt: float) -> None:
        if self._is_locked():
            return
        self.attempt = spend_time(self.sheet, self.attempt, dt)
        self._grade_if_over()

    def _grade_if_over(self) -> None:
        if is_over(self.sheet, self.attempt):
            self._send_answers()

    def _send_answers(self) -> None:
        self._asking_to_submit = False
        if self._is_locked():
            return
        self._stop_clock()
        stop_clip()
        self.checking = True
        self.ids.quiz_keys.focus = True
        self.dispatch("on_submit", read_answers(self.sheet, self.attempt))

    def _stop_clock(self) -> None:
        if self._ticking is not None:
            self._ticking.cancel()
            self._ticking = None

    def _show_error(self, error: Exception) -> None:
        self.verdict = _("Your answers could not be checked: {error}").format(
            error=error
        )

    def _stop_asking_to_submit(self, *_args: object) -> None:
        self._asking_to_submit = False

    def _is_locked(self) -> bool:
        return self.checking or self.submitted


def _describe_mark(index: int, chosen: int | None, mark: Mark | None) -> str:
    if mark is None:
        return ""
    if index == mark.right:
        return "right"
    return "wrong" if index == chosen else ""


def _describe_box(attempt: QuizAttempt, item_id: ItemId) -> str:
    if item_id in attempt.marks:
        return "right" if attempt.marks[item_id].correct else "wrong"
    return "answered" if item_id in attempt.chosen else ""


def _mark_from(
    options: list[str], grading: Grading, item_id: ItemId, attempt: QuizAttempt
) -> Mark:
    if item_id in grading.correct:
        return Mark(correct=True, right=attempt.chosen.get(item_id, 0))
    right_text = grading.revealed.get(item_id)
    right = options.index(right_text) if right_text in options else -1
    return Mark(correct=False, right=right)


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
