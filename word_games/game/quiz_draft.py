"""Editing rules for a quiz a teacher is writing.

Every question keeps a `key` from when it was added. The editor colours
questions by it, so a question moved to another place is still recognised
there, while the numbers always follow the order.
"""

from dataclasses import dataclass, field, replace
from typing import Final

from word_games.clip import ClipName
from word_games.error import QuizEditError
from word_games.game.quiz import (
    MAX_OPTION_LENGTH,
    MAX_OPTIONS,
    MAX_QUESTION_LENGTH,
    MAX_QUESTIONS,
    MAX_TIME_LIMIT,
    MIN_OPTIONS,
    MIN_TIME_LIMIT,
    OPTION_LETTERS,
    Quiz,
    QuizQuestion,
    QuizSettings,
    QuizTimer,
    RevealMode,
    TimerMode,
)
from word_games.i18n import gettext as _
from word_games.picture import PictureName


_STARTING_OPTIONS: Final = 4

type QuestionKey = int


@dataclass(frozen=True)
class DraftQuestion:
    key: QuestionKey
    text: str = ""
    picture: PictureName | None = None
    sound: ClipName | None = None
    options: tuple[str, ...] = ("",) * _STARTING_OPTIONS
    correct: int | None = None


@dataclass(frozen=True)
class QuizDraft:
    questions: tuple[DraftQuestion, ...] = (DraftQuestion(0),)
    settings: QuizSettings = field(default_factory=QuizSettings)


def add_question(draft: QuizDraft) -> QuizDraft:
    if len(draft.questions) >= MAX_QUESTIONS:
        msg = _("A quiz can have at most {count} questions.").format(
            count=MAX_QUESTIONS
        )
        raise QuizEditError(msg)
    key = max((question.key for question in draft.questions), default=-1) + 1
    return replace(draft, questions=(*draft.questions, DraftQuestion(key)))


def remove_question(draft: QuizDraft, key: QuestionKey) -> QuizDraft:
    if len(draft.questions) == 1:
        msg = _("A quiz has at least one question.")
        raise QuizEditError(msg)
    return replace(
        draft,
        questions=tuple(q for q in draft.questions if q.key != key),
    )


def move_question(draft: QuizDraft, key: QuestionKey, place: int) -> QuizDraft:
    """To `place` among the others, counted from 0."""
    moved = find_question(draft, key)
    others = [question for question in draft.questions if question.key != key]
    others.insert(max(0, min(place, len(others))), moved)
    return replace(draft, questions=tuple(others))


def find_question(draft: QuizDraft, key: QuestionKey) -> DraftQuestion:
    return next(question for question in draft.questions if question.key == key)


def set_text(draft: QuizDraft, key: QuestionKey, text: str) -> QuizDraft:
    return _change(draft, key, text=text)


def set_picture(
    draft: QuizDraft, key: QuestionKey, picture: PictureName | None
) -> QuizDraft:
    """A picture takes the place of a sound."""
    if picture is None:
        return _change(draft, key, picture=None)
    return _change(draft, key, picture=picture, sound=None)


def set_sound(
    draft: QuizDraft, key: QuestionKey, sound: ClipName | None
) -> QuizDraft:
    """A sound takes the place of a picture."""
    if sound is None:
        return _change(draft, key, sound=None)
    return _change(draft, key, sound=sound, picture=None)


def set_option(
    draft: QuizDraft, key: QuestionKey, index: int, text: str
) -> QuizDraft:
    options = list(find_question(draft, key).options)
    options[index] = text
    return _change(draft, key, options=tuple(options))


def move_option(
    draft: QuizDraft, key: QuestionKey, index: int, place: int
) -> QuizDraft:
    """To `place` among the other options, counted from 0. The right
    answer moves with its option, so the letters change but not the
    answer."""
    question = find_question(draft, key)
    order = [other for other in range(len(question.options)) if other != index]
    order.insert(max(0, min(place, len(order))), index)
    correct = (
        None if question.correct is None else order.index(question.correct)
    )
    return _change(
        draft,
        key,
        options=tuple(question.options[old] for old in order),
        correct=correct,
    )


def set_option_count(
    draft: QuizDraft, key: QuestionKey, count: int
) -> QuizDraft:
    """Options past the new count are dropped, and with them the choice of
    the right one if it was among them."""
    if not MIN_OPTIONS <= count <= MAX_OPTIONS:
        msg = _("A question has from {least} to {most} options.").format(
            least=MIN_OPTIONS, most=MAX_OPTIONS
        )
        raise QuizEditError(msg)
    question = find_question(draft, key)
    options = (*question.options[:count], *("",) * count)[:count]
    correct = question.correct
    if correct is not None and correct >= count:
        correct = None
    return _change(draft, key, options=options, correct=correct)


def set_correct(draft: QuizDraft, key: QuestionKey, index: int) -> QuizDraft:
    return _change(draft, key, correct=index)


def set_reveal(draft: QuizDraft, reveal: RevealMode) -> QuizDraft:
    return _change_settings(draft, reveal=reveal)


def toggle_going_back(draft: QuizDraft) -> QuizDraft:
    return _change_settings(
        draft, allows_going_back=not draft.settings.allows_going_back
    )


def set_timer(draft: QuizDraft, mode: TimerMode, seconds: int) -> QuizDraft:
    if not MIN_TIME_LIMIT <= seconds <= MAX_TIME_LIMIT:
        msg = _("The time limit can be from {least} to {most} seconds.").format(
            least=MIN_TIME_LIMIT, most=MAX_TIME_LIMIT
        )
        raise QuizEditError(msg)
    return _change_settings(draft, timer=QuizTimer(mode=mode, seconds=seconds))


def is_empty(question: DraftQuestion) -> bool:
    """Nothing written or added yet: removing it loses nothing."""
    return not (
        question.text.strip()
        or question.picture
        or question.sound
        or any(option.strip() for option in question.options)
    )


def find_problem(question: DraftQuestion) -> str | None:
    """What keeps the question from being saved, or None."""
    return _find_content_problem(question) or _find_option_problem(question)


def _find_content_problem(question: DraftQuestion) -> str | None:
    if not (question.text.strip() or question.picture or question.sound):
        return _("it needs a text, a picture or a sound.")
    if len(question.text) > MAX_QUESTION_LENGTH:
        return _("its text is too long.")
    return None


def _find_option_problem(question: DraftQuestion) -> str | None:
    options = [option.strip() for option in question.options]
    if missing := [
        OPTION_LETTERS[index] for index, text in enumerate(options) if not text
    ]:
        return _("option {letters} is empty.").format(
            letters=", ".join(missing)
        )
    if len({option.casefold() for option in options}) != len(options):
        return _("two of its options are the same.")
    if any(len(option) > MAX_OPTION_LENGTH for option in options):
        return _("an option is too long.")
    if question.correct is None:
        return _("mark which option is right.")
    return None


def build_quiz(draft: QuizDraft) -> Quiz:
    for number, question in enumerate(draft.questions, start=1):
        if problem := find_problem(question):
            msg = _("Question {number}: {problem}").format(
                number=number, problem=problem
            )
            raise QuizEditError(msg)
    return Quiz(
        questions=[
            QuizQuestion(
                item_id=f"q{number}",
                text=question.text.strip(),
                picture=question.picture,
                sound=question.sound,
                options=list(question.options),
                correct_option=question.correct or 0,
            )
            for number, question in enumerate(draft.questions, start=1)
        ],
        settings=draft.settings,
    )


def reopen_quiz(quiz: Quiz) -> QuizDraft:
    """The draft `build_quiz` made the quiz from."""
    return QuizDraft(
        questions=tuple(
            DraftQuestion(
                key=key,
                text=question.text,
                picture=question.picture,
                sound=question.sound,
                options=tuple(question.options),
                correct=question.correct_option,
            )
            for key, question in enumerate(quiz.questions)
        ),
        settings=quiz.settings,
    )


def list_pictures(draft: QuizDraft) -> frozenset[PictureName]:
    return frozenset(q.picture for q in draft.questions if q.picture)


def list_sounds(draft: QuizDraft) -> frozenset[ClipName]:
    return frozenset(q.sound for q in draft.questions if q.sound)


def _change(draft: QuizDraft, key: QuestionKey, **changes: object) -> QuizDraft:
    return replace(
        draft,
        questions=tuple(
            replace(question, **changes) if question.key == key else question  # type: ignore[arg-type]
            for question in draft.questions
        ),
    )


def _change_settings(draft: QuizDraft, **changes: object) -> QuizDraft:
    return replace(draft, settings=draft.settings.model_copy(update=changes))
