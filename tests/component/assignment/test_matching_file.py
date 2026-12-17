from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from word_games.assignment import authoring as _authoring
from word_games.assignment import controller as _controller
from word_games.assignment.model import Assignment
from word_games.assignment.protection import seal_answer_key
from word_games.assignment.storage import load_assignment
from word_games.game.matching import Matching
from word_games.game.matching_play import load_matching
from word_games.game.model import GameType


pytestmark = pytest.mark.controller

CONTENT = {
    "layout": "categories",
    "checking": "at_once",
    "groups": [
        {"target": "Fruit", "cards": ["fig", "plum"]},
        {"target": "Pets", "cards": ["cat"]},
    ],
}
BELONGS_TO = {"fig": "Fruit", "plum": "Fruit", "cat": "Pets"}


@pytest.fixture
def game_file(tmp_path, mocker: MockerFixture, fast_scrypt_params) -> Path:
    mocker.patch.object(
        _controller,
        "seal_answer_key",
        side_effect=lambda key, **options: seal_answer_key(
            key, fast_scrypt_params, **options
        ),
    )
    return _authoring.export_assignment(
        "Words", GameType.matching, CONTENT, tmp_path / "Words.json"
    )


def solve(assignment: Assignment) -> dict[str, str]:
    sheet = load_matching(assignment.content)
    targets = {target.text: target.item_id for target in sheet.targets}
    return {
        card.item_id: targets[BELONGS_TO[card.text]] for card in sheet.cards
    }


def test_every_card_in_its_category_is_a_full_score(game_file):
    # given
    assignment = load_assignment(game_file)

    # when
    grading = _controller.grade_attempt(assignment, solve(assignment))

    # then
    assert grading.score == (3, 3)


def test_single_card_is_checked_against_its_place(game_file):
    # given
    assignment = load_assignment(game_file)
    card, right = next(iter(solve(assignment).items()))
    wrong = "t1" if right == "t2" else "t2"

    # when
    checks = [
        _controller.check_placement(assignment, card, target)
        for target in (right, wrong)
    ]

    # then
    assert checks == [True, False]


def test_saved_game_lists_its_layout_and_opens_for_editing(game_file):
    # when
    listed = _controller.summarize_saved_game(
        game_file, load_assignment(game_file)
    )
    opened = _authoring.open_for_editing(game_file, preview_side=100)

    # then
    assert (listed.subtype, listed.total, opened.game) == (
        "categories",
        3,
        Matching.model_validate(CONTENT),
    )
