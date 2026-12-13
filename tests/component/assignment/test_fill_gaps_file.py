from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from word_games.assignment import authoring as _authoring
from word_games.assignment import controller as _controller
from word_games.assignment.protection import seal_answer_key
from word_games.assignment.storage import load_assignment
from word_games.game.model import GameType


pytestmark = pytest.mark.controller

ANSWERS = ("Zurich", "Geneva", "Lausanne", "Lugano")


@pytest.fixture
def export(tmp_path, mocker: MockerFixture, fast_scrypt_params):
    mocker.patch.object(
        _controller,
        "seal_answer_key",
        side_effect=lambda key, **options: seal_answer_key(
            key, fast_scrypt_params, **options
        ),
    )

    def save(**choices: bool) -> Path:
        sentence = {
            "item_id": "s1",
            "segments": ["From ", " to ", " to ", " to ", "."],
            "answers": list(ANSWERS),
        }
        return _authoring.export_assignment(
            "Trip",
            GameType.fill_gaps,
            {"sentences": [sentence], **choices},
            tmp_path / "Trip.json",
        )

    return save


@pytest.mark.parametrize(
    ("reveals_answers", "expected"),
    [
        pytest.param(True, {"s1-1": "Geneva"}, id="shown"),
        pytest.param(False, {}, id="not-shown"),
    ],
)
def test_only_a_wrong_answer_reveals_the_right_one(
    export, reveals_answers, expected
):
    # given
    assignment = load_assignment(export(reveals_answers=reveals_answers))
    answers = {"s1-0": "zurich", "s1-1": "Bern", "s1-2": "  "}

    # when
    grading = _controller.grade_attempt(assignment, answers)

    # then
    assert (grading.correct, dict(grading.revealed)) == (
        {"s1-0"},
        expected,
    )


@pytest.mark.parametrize("reveals_answers", [True, False])
def test_no_answer_can_be_read_in_the_file(export, reveals_answers):
    # when
    text = export(reveals_answers=reveals_answers).read_text()

    # then
    assert [answer for answer in ANSWERS if answer in text] == []


def test_answers_are_scrambled_only_on_request(export):
    # when
    assignment = load_assignment(export())

    # then
    assert assignment.scrambled_answers == {}


def test_case_sensitive_game_tells_capitals_apart(export):
    # given
    assignment = load_assignment(export(case_sensitive=True))

    # when
    correct = _controller.find_correct_items(
        assignment, {"s1-0": "zurich", "s1-1": "Geneva"}
    )

    # then
    assert correct == {"s1-1"}
