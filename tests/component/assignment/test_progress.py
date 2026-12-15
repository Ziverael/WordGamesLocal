from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from word_games.assignment import controller as _controller
from word_games.assignment.model import SCHEMA_VERSION, Assignment, Progress
from word_games.assignment.protection import seal_answer_key
from word_games.assignment.storage import load_assignment, save_assignment
from word_games.game.model import GameType


pytestmark = pytest.mark.controller

ALL_RIGHT = {"cat": "CAT", "cow": "COW"}
ONE_RIGHT = {"cat": "CAT", "cow": "COT"}


@pytest.fixture
def game_file(tmp_path, fast_scrypt_params, mocker: MockerFixture) -> Path:
    mocker.patch.object(
        _controller,
        "seal_answer_key",
        side_effect=lambda key, **options: seal_answer_key(
            key, fast_scrypt_params, **options
        ),
    )
    content = {
        "entries": [
            {
                "item_id": "cat",
                "number": 1,
                "clue": "Purrs",
                "answer": "CAT",
                "row": 0,
                "column": 0,
                "direction": "horizontal",
            },
            {
                "item_id": "cow",
                "number": 2,
                "clue": "Moos",
                "answer": "COW",
                "row": 0,
                "column": 0,
                "direction": "vertical",
            },
        ],
    }
    path = tmp_path / "Animals.json"
    save_assignment(
        _controller.create_assignment("Animals", GameType.crossword, content),
        path,
    )
    return path


def submit(path: Path, answers: dict[str, str]) -> Assignment:
    return _controller.grade_and_record_attempt(
        load_assignment(path), answers, path
    ).assignment


@pytest.mark.parametrize(
    ("attempts", "expected"),
    [
        pytest.param([ONE_RIGHT], 1, id="first-attempt"),
        pytest.param([ONE_RIGHT, ALL_RIGHT], 2, id="better-attempt"),
        pytest.param([ALL_RIGHT, ONE_RIGHT], 2, id="worse-attempt-kept-out"),
    ],
)
def test_best_score_is_kept_in_the_game_file(game_file, attempts, expected):
    # given
    for answers in attempts[:-1]:
        submit(game_file, answers)

    # when
    returned = submit(game_file, attempts[-1])

    # then
    assert (returned.progress, load_assignment(game_file).progress) == (
        Progress(best=expected),
        Progress(best=expected),
    )


def test_version_1_file_is_upgraded_when_its_score_is_recorded(game_file):
    # given
    version_1 = load_assignment(game_file).model_copy(
        update={"schema_version": 1}
    )
    save_assignment(version_1, game_file)

    # when
    submit(game_file, ONE_RIGHT)

    # then
    assert load_assignment(game_file).schema_version == SCHEMA_VERSION


def test_test_play_leaves_the_game_file_untouched(game_file):
    # given
    before = game_file.read_bytes()

    # when
    _controller.grade_attempt(load_assignment(game_file), ALL_RIGHT)

    # then
    assert game_file.read_bytes() == before
