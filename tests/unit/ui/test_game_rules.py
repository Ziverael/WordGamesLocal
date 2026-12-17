import pytest

from word_games.game.crossword import CrosswordLayout
from word_games.game.matching import MatchingLayout
from word_games.game.model import GameType
from word_games.ui import game_rules as _game_rules


pytestmark = pytest.mark.atomic


def test_every_game_and_layout_has_rules():
    # then
    assert (
        _game_rules.GAME_RULES.keys(),
        _game_rules.SUBTYPE_RULES.keys(),
    ) == (set(GameType), {*CrosswordLayout, *MatchingLayout})


@pytest.mark.parametrize(
    ("game_type", "subtype", "expected"),
    [
        pytest.param(
            GameType.crossword,
            CrosswordLayout.codeword,
            _game_rules.SUBTYPE_RULES[CrosswordLayout.codeword],
            id="subtype-rules-come-first",
        ),
        pytest.param(
            GameType.crossword,
            None,
            _game_rules.GAME_RULES[GameType.crossword],
            id="no-subtype",
        ),
        pytest.param(
            GameType.crossword,
            "unknown",
            _game_rules.GAME_RULES[GameType.crossword],
            id="unknown-subtype",
        ),
        pytest.param(
            GameType.memory,
            None,
            _game_rules.GAME_RULES[GameType.memory],
            id="game-without-subtypes",
        ),
    ],
)
def test_find_game_rules(game_type, subtype, expected):
    # when
    rules = _game_rules.find_game_rules(game_type, subtype)

    # then
    assert rules == expected
