"""Playing a quiz from its public content.

The player never holds the answers. A choice is checked outside, by the
sealed key; `settle_choice` takes the answer. In a quiz that shows answers
at once, a question is locked when its choice is checked: seeing that it was
wrong, the player could otherwise change it. A question whose time ran out
is locked unanswered.

Time is spent by `spend_time`, from whatever clock the screen has.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import NamedTuple, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)

from word_games.clip import ClipName
from word_games.error import InvalidGameContentError
from word_games.game.model import (
    ItemId,
    PublicContent,
    raise_if_duplicated_item_ids,
)
from word_games.game.quiz import (
    MAX_QUESTIONS,
    MIN_QUESTIONS,
    QuestionContent,
    QuizSettings,
    RevealMode,
    TimerMode,
)
from word_games.i18n import gettext as _
from word_games.picture import PictureName


class QuizSheet(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    questions: list[QuestionContent] = Field(
        min_length=MIN_QUESTIONS, max_length=MAX_QUESTIONS
    )
    settings: QuizSettings = QuizSettings()

    @model_validator(mode="after")
    def _item_ids_are_unique(self) -> Self:
        raise_if_duplicated_item_ids(q.item_id for q in self.questions)
        return self


class Mark(NamedTuple):
    """`right` is the place of the right option."""

    correct: bool
    right: int


@dataclass(frozen=True)
class QuizAttempt:
    current: int = 0
    chosen: Mapping[ItemId, int] = field(default_factory=dict)
    locked: frozenset[ItemId] = frozenset()
    marks: Mapping[ItemId, Mark] = field(default_factory=dict)
    time_left: Mapping[ItemId, float] = field(default_factory=dict)
    quiz_time_left: float = 0


def load_sheet(content: PublicContent) -> QuizSheet:
    try:
        return QuizSheet.model_validate(content)
    except ValidationError as error:
        msg = _("This quiz cannot be played: its questions are not valid.")
        raise InvalidGameContentError(msg) from error


def list_sheet_pictures(sheet: QuizSheet) -> frozenset[PictureName]:
    return frozenset(q.picture for q in sheet.questions if q.picture)


def list_sheet_sounds(sheet: QuizSheet) -> frozenset[ClipName]:
    return frozenset(q.sound for q in sheet.questions if q.sound)


def start_attempt(sheet: QuizSheet) -> QuizAttempt:
    timer = sheet.settings.timer
    return QuizAttempt(
        time_left={q.item_id: float(timer.seconds) for q in sheet.questions},
        quiz_time_left=float(timer.seconds),
    )


def read_question(sheet: QuizSheet, attempt: QuizAttempt) -> QuestionContent:
    return sheet.questions[attempt.current]


def choose(sheet: QuizSheet, attempt: QuizAttempt, option: int) -> QuizAttempt:
    """Ignored on a locked question and for an option it does not have."""
    question = read_question(sheet, attempt)
    if question.item_id in attempt.locked or not (
        0 <= option < len(question.options)
    ):
        return attempt
    return replace(attempt, chosen={**attempt.chosen, question.item_id: option})


def needs_check_now(sheet: QuizSheet) -> bool:
    return sheet.settings.reveal is RevealMode.after_each


def settle_choice(
    attempt: QuizAttempt, item_id: ItemId, mark: Mark
) -> QuizAttempt:
    return replace(
        attempt,
        locked=attempt.locked | {item_id},
        marks={**attempt.marks, item_id: mark},
    )


def can_go_to(sheet: QuizSheet, attempt: QuizAttempt, place: int) -> bool:
    """Forward always; back only in a quiz that allows it."""
    if not 0 <= place < len(sheet.questions):
        return False
    return place > attempt.current or sheet.settings.allows_going_back


def go_to(sheet: QuizSheet, attempt: QuizAttempt, place: int) -> QuizAttempt:
    if not can_go_to(sheet, attempt, place):
        return attempt
    return replace(attempt, current=place)


def review_attempt(
    attempt: QuizAttempt, marks: Mapping[ItemId, Mark]
) -> QuizAttempt:
    """After grading: every question marked, none open to change."""
    return replace(attempt, marks=marks, locked=frozenset(marks))


def look_at(sheet: QuizSheet, attempt: QuizAttempt, place: int) -> QuizAttempt:
    """After grading any question can be looked at, in any order."""
    if not 0 <= place < len(sheet.questions):
        return attempt
    return replace(attempt, current=place)


def spend_time(
    sheet: QuizSheet, attempt: QuizAttempt, seconds: float
) -> QuizAttempt:
    """A question out of time is locked, and the next one shown."""
    match sheet.settings.timer.mode:
        case TimerMode.per_quiz:
            return replace(
                attempt,
                quiz_time_left=max(0.0, attempt.quiz_time_left - seconds),
            )
        case TimerMode.per_question:
            return _spend_question_time(sheet, attempt, seconds)
        case _:
            return attempt


def _spend_question_time(
    sheet: QuizSheet, attempt: QuizAttempt, seconds: float
) -> QuizAttempt:
    item_id = read_question(sheet, attempt).item_id
    if item_id in attempt.locked:
        return attempt
    left = max(0.0, attempt.time_left[item_id] - seconds)
    attempt = replace(attempt, time_left={**attempt.time_left, item_id: left})
    if left > 0:
        return attempt
    attempt = replace(
        attempt,
        locked=attempt.locked | {item_id},
    )
    return go_to(sheet, attempt, attempt.current + 1)


def read_time_left(sheet: QuizSheet, attempt: QuizAttempt) -> float | None:
    match sheet.settings.timer.mode:
        case TimerMode.per_quiz:
            return attempt.quiz_time_left
        case TimerMode.per_question:
            return attempt.time_left[read_question(sheet, attempt).item_id]
        case _:
            return None


def is_over(sheet: QuizSheet, attempt: QuizAttempt) -> bool:
    """Nothing is left to answer: the quiz ran out of time, or every
    question the player can still get to is locked. An answer that is only
    chosen can still be changed, so then the player ends the quiz."""
    if (
        sheet.settings.timer.mode is TimerMode.per_quiz
        and attempt.quiz_time_left <= 0
    ):
        return True
    return all(
        question.item_id in attempt.locked
        for place, question in enumerate(sheet.questions)
        if place == attempt.current or can_go_to(sheet, attempt, place)
    )


def read_answers(sheet: QuizSheet, attempt: QuizAttempt) -> dict[ItemId, str]:
    """The text of each chosen option; a question left out is empty."""
    return {
        q.item_id: q.options[attempt.chosen[q.item_id]]
        if q.item_id in attempt.chosen
        else ""
        for q in sheet.questions
    }


def count_unanswered(sheet: QuizSheet, attempt: QuizAttempt) -> int:
    return sum(q.item_id not in attempt.chosen for q in sheet.questions)


def has_progress(attempt: QuizAttempt) -> bool:
    return bool(attempt.chosen or attempt.locked)
