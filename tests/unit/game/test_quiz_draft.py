from dataclasses import replace
from typing import Any

import pytest

from word_games.error import QuizEditError
from word_games.game import quiz_draft as _quiz_draft
from word_games.game.quiz import MAX_QUESTIONS, RevealMode, TimerMode
from word_games.game.quiz_draft import DraftQuestion, QuizDraft


pytestmark = pytest.mark.atomic

PICTURE = "a" * 64 + ".jpg"
SOUND = "b" * 64 + ".wav"


def ready(key: int = 0, text: str = "2 + 2?", **changes: Any) -> DraftQuestion:
    return replace(
        DraftQuestion(key, text, options=("3", "4"), correct=1), **changes
    )


def draft_of(*questions: DraftQuestion) -> QuizDraft:
    return QuizDraft(questions=questions)


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        pytest.param(ready(), None, id="ready"),
        pytest.param(ready(text="", picture=PICTURE), None, id="picture-only"),
        pytest.param(ready(text="", sound=SOUND), None, id="sound-only"),
        pytest.param(ready(text=" "), "needs a text", id="nothing-shown"),
        pytest.param(
            ready(options=("3", " ")), "option B is empty", id="empty-option"
        ),
        pytest.param(
            ready(options=("Paris", "paris")), "same", id="same-options"
        ),
        pytest.param(ready(correct=None), "mark which", id="no-right-option"),
        pytest.param(ready(text="x" * 501), "too long", id="long-text"),
    ],
)
def test_problems_of_a_question_are_found(question, expected):
    # when
    problem = _quiz_draft.find_problem(question)

    # then
    assert (
        problem is None,
        expected is None or expected in (problem or ""),
    ) == (
        expected is None,
        True,
    )


def test_picture_and_sound_take_each_others_place():
    # given
    draft = _quiz_draft.set_picture(draft_of(ready()), 0, PICTURE)

    # when
    draft = _quiz_draft.set_sound(draft, 0, SOUND)

    # then
    assert (draft.questions[0].picture, draft.questions[0].sound) == (
        None,
        SOUND,
    )


@pytest.mark.parametrize(
    ("count", "expected"),
    [
        pytest.param(3, (("3", "4", ""), 1), id="more"),
        pytest.param(2, (("3", "4"), 1), id="same"),
    ],
)
def test_option_count_keeps_what_was_written(count, expected):
    # when
    draft = _quiz_draft.set_option_count(draft_of(ready()), 0, count)

    # then
    question = draft.questions[0]
    assert (question.options, question.correct) == expected


def test_dropping_the_right_option_forgets_it():
    # given
    draft = _quiz_draft.set_option_count(draft_of(ready()), 0, 3)
    draft = _quiz_draft.set_correct(draft, 0, 2)

    # when
    draft = _quiz_draft.set_option_count(draft, 0, 2)

    # then
    assert draft.questions[0].correct is None


@pytest.mark.parametrize("count", [1, 7])
def test_option_count_is_limited(count):
    # when
    with pytest.raises(QuizEditError) as error:
        _quiz_draft.set_option_count(draft_of(ready()), 0, count)

    # then
    assert error.match("from 2 to 6")


@pytest.mark.parametrize(
    ("place", "expected"),
    [
        pytest.param(0, [2, 0, 1], id="to-the-start"),
        pytest.param(1, [0, 2, 1], id="between"),
        pytest.param(9, [0, 1, 2], id="past-the-end"),
    ],
)
def test_moved_question_keeps_its_key(place, expected):
    # given
    draft = draft_of(ready(0), ready(1), ready(2))

    # when
    draft = _quiz_draft.move_question(draft, 2, place)

    # then
    assert [question.key for question in draft.questions] == expected


def test_new_question_gets_a_new_key_after_a_removal():
    # given
    draft = _quiz_draft.remove_question(draft_of(ready(0), ready(1)), 1)

    # when
    draft = _quiz_draft.add_question(draft)

    # then
    assert [question.key for question in draft.questions] == [0, 1]


@pytest.mark.parametrize(
    ("draft", "expected"),
    [
        pytest.param(draft_of(ready()), "at least one", id="last-question"),
    ],
)
def test_a_quiz_keeps_one_question(draft, expected):
    # when
    with pytest.raises(QuizEditError) as error:
        _quiz_draft.remove_question(draft, 0)

    # then
    assert error.match(expected)


def test_a_quiz_has_at_most_30_questions():
    # given
    draft = draft_of(*(ready(key) for key in range(MAX_QUESTIONS)))

    # when
    with pytest.raises(QuizEditError) as error:
        _quiz_draft.add_question(draft)

    # then
    assert error.match("at most 30")


@pytest.mark.parametrize("seconds", [4, 7201])
def test_time_limit_is_bounded(seconds):
    # when
    with pytest.raises(QuizEditError):
        _quiz_draft.set_timer(draft_of(ready()), TimerMode.per_quiz, seconds)


def test_unfinished_question_stops_saving():
    # when
    with pytest.raises(QuizEditError) as error:
        _quiz_draft.build_quiz(draft_of(ready(), ready(1, correct=None)))

    # then
    assert error.match("Question 2: mark which option is right.")


def test_reopened_quiz_builds_the_same_quiz():
    # given
    draft = draft_of(ready(), ready(1, text="", picture=PICTURE))
    draft = _quiz_draft.set_reveal(draft, RevealMode.after_each)
    draft = _quiz_draft.set_timer(draft, TimerMode.per_question, 20)
    quiz = _quiz_draft.build_quiz(draft)

    # when
    reopened = _quiz_draft.reopen_quiz(quiz)

    # then
    assert _quiz_draft.build_quiz(reopened) == quiz


@pytest.mark.parametrize(
    ("index", "place", "correct", "expected"),
    [
        pytest.param(0, 2, 1, (("b", "c", "a"), 0), id="first-to-last"),
        pytest.param(2, 0, 1, (("c", "a", "b"), 2), id="last-to-first"),
        pytest.param(1, 1, 1, (("a", "b", "c"), 1), id="same-place"),
        pytest.param(1, 0, 1, (("b", "a", "c"), 0), id="right-one-moved"),
        pytest.param(0, 9, None, (("b", "c", "a"), None), id="past-the-end"),
    ],
)
def test_moved_option_takes_the_right_answer_with_it(
    index, place, correct, expected
):
    # given
    draft = draft_of(ready(options=("a", "b", "c"), correct=correct))

    # when
    draft = _quiz_draft.move_option(draft, 0, index, place)

    # then
    question = _quiz_draft.find_question(draft, 0)
    assert (question.options, question.correct) == expected
