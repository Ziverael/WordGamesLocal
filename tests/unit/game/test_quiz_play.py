from typing import Any

import pytest

from word_games.error import InvalidGameContentError
from word_games.game import quiz_play as _quiz_play
from word_games.game.quiz_play import Mark, QuizSheet


pytestmark = pytest.mark.atomic


def sheet_of(questions: int = 3, **settings: object) -> QuizSheet:
    content: dict[str, Any] = {
        "questions": [
            {
                "item_id": f"q{n}",
                "text": f"Q{n}",
                "options": ["a", "b", "c"],
            }
            for n in range(questions)
        ],
        "settings": settings,
    }
    return _quiz_play.load_sheet(content)


def test_choosing_twice_changes_the_answer():
    # given
    sheet = sheet_of()
    attempt = _quiz_play.choose(sheet, _quiz_play.start_attempt(sheet), 0)

    # when
    attempt = _quiz_play.choose(sheet, attempt, 2)

    # then
    assert _quiz_play.read_answers(sheet, attempt) == {
        "q0": "c",
        "q1": "",
        "q2": "",
    }


def test_checked_question_cannot_be_changed():
    # given
    sheet = sheet_of(reveal="after_each")
    attempt = _quiz_play.choose(sheet, _quiz_play.start_attempt(sheet), 0)
    attempt = _quiz_play.settle_choice(
        attempt, "q0", Mark(correct=False, right=1)
    )

    # when
    changed = _quiz_play.choose(sheet, attempt, 1)

    # then
    assert changed == attempt


@pytest.mark.parametrize(
    ("allows_going_back", "place", "expected"),
    [
        pytest.param(True, 0, 0, id="back-allowed"),
        pytest.param(False, 0, 1, id="back-not-allowed"),
        pytest.param(False, 2, 2, id="forward-always"),
        pytest.param(True, 5, 1, id="no-such-question"),
    ],
)
def test_going_to_a_question(allows_going_back, place, expected):
    # given
    sheet = sheet_of(allows_going_back=allows_going_back)
    attempt = _quiz_play.go_to(sheet, _quiz_play.start_attempt(sheet), 1)

    # when
    attempt = _quiz_play.go_to(sheet, attempt, place)

    # then
    assert attempt.current == expected


def test_question_out_of_time_is_locked_and_skipped():
    # given
    sheet = sheet_of(timer={"mode": "per_question", "seconds": 10})
    attempt = _quiz_play.start_attempt(sheet)

    # when
    attempt = _quiz_play.spend_time(sheet, attempt, 10.5)

    # then
    assert (attempt.current, "q0" in attempt.locked, attempt.chosen) == (
        1,
        True,
        {},
    )


def test_question_time_waits_while_away():
    # given
    sheet = sheet_of(timer={"mode": "per_question", "seconds": 10})
    attempt = _quiz_play.spend_time(sheet, _quiz_play.start_attempt(sheet), 4)
    attempt = _quiz_play.go_to(sheet, attempt, 1)

    # when
    attempt = _quiz_play.spend_time(sheet, attempt, 3)

    # then
    assert (attempt.time_left["q0"], attempt.time_left["q1"]) == (6, 7)


@pytest.mark.parametrize(
    ("timer", "spent", "expected"),
    [
        pytest.param(
            {"mode": "per_quiz", "seconds": 30}, 29, False, id="time-left"
        ),
        pytest.param(
            {"mode": "per_quiz", "seconds": 30}, 31, True, id="quiz-out"
        ),
        pytest.param({"mode": "off"}, 999, False, id="no-timer"),
    ],
)
def test_quiz_ends_by_itself_only_when_time_runs_out(timer, spent, expected):
    # given
    sheet = sheet_of(timer=timer)

    # when
    attempt = _quiz_play.spend_time(
        sheet, _quiz_play.start_attempt(sheet), spent
    )

    # then
    assert _quiz_play.is_over(sheet, attempt) is expected


@pytest.mark.parametrize(
    ("going_back", "checked", "current", "expected"),
    [
        pytest.param(True, ["q0", "q1"], 0, True, id="all-checked"),
        pytest.param(True, ["q1"], 1, False, id="can-go-back-to-one"),
        pytest.param(False, ["q1"], 1, True, id="skipped-one-is-out-of-reach"),
        pytest.param(False, ["q0"], 0, False, id="one-still-ahead"),
    ],
)
def test_quiz_ends_when_no_open_question_can_be_reached(
    going_back, checked, current, expected
):
    # given
    sheet = sheet_of(2, reveal="after_each", allows_going_back=going_back)
    attempt = _quiz_play.QuizAttempt(current=current)

    # when
    for item_id in checked:
        attempt = _quiz_play.settle_choice(
            attempt, item_id, Mark(correct=True, right=0)
        )

    # then
    assert _quiz_play.is_over(sheet, attempt) is expected


def test_chosen_answer_that_can_be_changed_does_not_end_the_quiz():
    # given
    sheet = sheet_of(1, reveal="at_end")

    # when
    attempt = _quiz_play.choose(sheet, _quiz_play.start_attempt(sheet), 0)

    # then
    assert _quiz_play.is_over(sheet, attempt) is False


def test_last_question_running_out_of_time_ends_the_quiz():
    # given
    sheet = sheet_of(1, timer={"mode": "per_question", "seconds": 5})

    # when
    attempt = _quiz_play.spend_time(sheet, _quiz_play.start_attempt(sheet), 6)

    # then
    assert _quiz_play.is_over(sheet, attempt) is True


@pytest.mark.parametrize(
    "questions",
    [
        pytest.param([], id="none"),
        pytest.param(
            [{"item_id": "q", "text": "x", "options": ["a"]}], id="one-option"
        ),
        pytest.param(
            [{"item_id": "q", "text": "", "options": ["a", "b"]}],
            id="shows-nothing",
        ),
        pytest.param(
            [
                {
                    "item_id": "q",
                    "text": "x",
                    "options": ["a", "b"],
                    "correct_option": 0,
                }
            ],
            id="carries-the-answer",
        ),
        pytest.param(
            [
                {"item_id": f"q{n}", "text": "x", "options": ["a", "b"]}
                for n in range(31)
            ],
            id="too-many",
        ),
        pytest.param(
            [
                {
                    "item_id": "q",
                    "text": "x",
                    "options": ["a", "b"],
                    "sound": "../a.wav",
                }
            ],
            id="sound-outside-the-file",
        ),
    ],
)
def test_invalid_public_content_is_refused(questions):
    # when / then
    with pytest.raises(InvalidGameContentError):
        _quiz_play.load_sheet({"questions": questions})
