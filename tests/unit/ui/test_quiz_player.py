from collections.abc import Iterator
from typing import Any
from unittest.mock import Mock

import pytest
from pytest_mock import MockerFixture

from word_games.assignment.model import Assignment, Grading, Score
from word_games.game.quiz_play import Mark, load_sheet
from word_games.ui.quiz_play import player as _player
from word_games.ui.widgets import PillButton


pytestmark = pytest.mark.atomic


@pytest.fixture
def celebrate(mocker: MockerFixture) -> Mock:
    return mocker.patch.object(_player, "celebrate")


def build(celebrate, **settings: object) -> _player.QuizPlayer:
    content: dict[str, Any] = {
        "questions": [
            {"item_id": "q1", "text": "2 + 2?", "options": ["3", "4"]},
            {"item_id": "q2", "text": "1 + 1?", "options": ["2", "5", "7"]},
        ],
        "settings": settings,
    }
    sheet = load_sheet(content)
    return _player.QuizPlayer(sheet=sheet)


@pytest.fixture
def player(celebrate) -> Iterator[_player.QuizPlayer]:
    """It lets go of the keyboard, which every test shares."""
    player = build(celebrate)
    yield player
    player.ids.quiz_keys.focus = False


@pytest.fixture
def checking_player(celebrate) -> Iterator[_player.QuizPlayer]:
    player = build(celebrate, reveal="after_each", allows_going_back=False)
    yield player
    player.ids.quiz_keys.focus = False


def press(player: _player.QuizPlayer, key: str) -> None:
    player.ids.quiz_keys.keyboard_on_key_down(None, (0, key), "", [])


def list_options(
    player: _player.QuizPlayer,
) -> list[tuple[str, str, bool, str]]:
    return [
        (option.letter, option.text, option.chosen, option.mark)
        for option in player._options
    ]


def test_options_are_lettered_by_the_program(player):
    # then
    assert list_options(player) == [
        ("A.", "3", False, ""),
        ("B.", "4", False, ""),
    ]


def test_keys_mark_and_choose_an_option(player):
    # when
    player.take_keyboard()
    press(player, "down")
    press(player, "enter")

    # then
    assert (player.attempt.chosen, player.ids.quiz_keys.focus) == (
        {"q1": 1},
        True,
    )


def test_enter_on_the_chosen_option_goes_on(player):
    # given
    player.press_option(1)

    # when
    press(player, "enter")

    # then
    assert (player.attempt.current, player.position) == (1, "Question 2 of 2")


def test_arrows_go_between_questions(player):
    # given
    press(player, "right")

    # when
    press(player, "left")

    # then
    assert player.attempt.current == 0


def test_choice_is_checked_at_once_when_the_quiz_says_so(checking_player):
    # given
    checked = Mock()
    checking_player.bind(on_check=checked)

    # when
    checking_player.press_option(0)

    # then
    assert (checked.call_args.args[1:], checking_player.checking_choice) == (
        ("q1", ["3", "4"], 0),
        True,
    )


def test_mark_shows_wrong_and_right_options(checking_player):
    # given
    checking_player.press_option(0)

    # when
    checking_player.show_mark("q1", Mark(correct=False, right=1))

    # then
    assert list_options(checking_player) == [
        ("A.", "3", True, "wrong"),
        ("B.", "4", False, "right"),
    ]


def test_checked_answer_cannot_be_changed(checking_player):
    # given
    checking_player.press_option(0)
    checking_player.show_mark("q1", Mark(correct=False, right=1))

    # when
    checking_player.press_option(1)

    # then
    assert checking_player.attempt.chosen == {"q1": 0}


def test_going_back_is_hidden_when_not_allowed(checking_player):
    # when
    checking_player.go_next()

    # then
    assert (checking_player.can_go_back, checking_player.shows_strip) == (
        False,
        False,
    )


def test_next_on_the_last_question_asks_to_grade(player, prompts):
    # given
    player.go_next()

    # when
    player.go_next()

    # then
    assert [prompt.message for prompt in prompts] == [
        "2 questions are not answered. Grade anyway? Answers cannot be"
        " changed once they are checked."
    ]


def test_result_marks_every_question(player, celebrate):
    # given
    player.press_option(1)

    # when
    player.show_result(
        Grading(
            correct=frozenset({"q1"}),
            score=Score(1, 2),
            assignment=Mock(spec=Assignment),
            revealed={"q2": "2"},
        )
    )
    player.go_to(1)

    # then
    assert (
        player.verdict,
        list_options(player),
        [box.state for box in player.ids.strip.boxes],
        celebrate.call_count,
    ) == (
        "1 of 2 questions right",
        [
            ("A.", "2", False, "right"),
            ("B.", "5", False, ""),
            ("C.", "7", False, ""),
        ],
        ["right", "wrong"],
        0,
    )


def test_timer_shows_the_time_left(celebrate):
    # given
    player = build(celebrate, timer={"mode": "per_quiz", "seconds": 90})

    # when
    player._tick(5)

    # then
    assert player.time_left == "Time left: 1:25"


def test_quiz_out_of_time_is_graded(celebrate):
    # given
    player = build(celebrate, timer={"mode": "per_quiz", "seconds": 5})
    graded = Mock()
    player.bind(on_submit=graded)

    # when
    player._tick(6)

    # then
    assert (graded.call_count, player.checking) == (1, True)


def test_last_question_has_no_next_button(player):
    # given
    button = next(
        widget
        for widget in player.walk()
        if isinstance(widget, PillButton) and widget.text == "Next"
    )
    before = (button.opacity, button.disabled)

    # when
    player.go_next()

    # then
    assert (before, (button.opacity, button.disabled, button.width)) == (
        (1, False),
        (0, True, 0),
    )


def test_quiz_grades_itself_once_every_answer_is_shown(
    checking_player, prompts
):
    # given
    graded = Mock()
    checking_player.bind(on_submit=graded)
    checking_player.press_option(1)
    checking_player.show_mark("q1", Mark(correct=True, right=1))
    graded_early = graded.called
    checking_player.go_next()
    checking_player.press_option(0)

    # when
    checking_player.show_mark("q2", Mark(correct=True, right=0))

    # then
    assert (graded_early, graded.call_args.args[1], prompts) == (
        False,
        {"q1": "4", "q2": "2"},
        [],
    )


def test_enter_while_the_last_answer_is_checked_asks_nothing(
    checking_player, prompts
):
    # given
    checking_player.go_next()
    checking_player.press_option(0)

    # when
    press(checking_player, "enter")

    # then
    assert prompts == []
