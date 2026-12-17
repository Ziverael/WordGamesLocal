import pytest

from word_games.error import InvalidGameContentError
from word_games.game import factory as _factory
from word_games.game.model import GameType
from word_games.game.quiz import Quiz


pytestmark = pytest.mark.atomic


def test_every_game_type_is_registered():
    # then
    assert set(_factory.GAME_BUILDERS) == set(GameType)


def test_create_game_builds_registered_class(quiz_content):
    # when
    game = _factory.create_game(GameType.quiz, quiz_content)

    # then
    assert isinstance(game, Quiz)


@pytest.mark.parametrize(
    "content",
    [
        pytest.param({}, id="empty"),
        pytest.param({"questions": "DROP TABLE"}, id="wrong-type"),
        pytest.param(None, id="none"),
    ],
)
def test_create_game_rejects_invalid_content(content):
    # when
    with pytest.raises(InvalidGameContentError) as error:
        _factory.create_game(GameType.quiz, content)

    # then
    assert error.match("quiz")


@pytest.mark.parametrize(
    ("game_type", "content", "expected"),
    [
        pytest.param(
            GameType.crossword, {"layout": "codeword"}, "codeword", id="layout"
        ),
        pytest.param(
            GameType.crossword, {"layout": "spiral"}, None, id="unknown-layout"
        ),
        pytest.param(
            GameType.crossword, {"layout": ["codeword"]}, None, id="not-a-name"
        ),
        pytest.param(GameType.crossword, {}, None, id="no-layout"),
        pytest.param(
            GameType.matching, {"layout": "pile"}, "pile", id="matching"
        ),
        pytest.param(
            GameType.matching,
            {"layout": "codeword"},
            None,
            id="layout-of-another-game",
        ),
        pytest.param(
            GameType.quiz, {"layout": "codeword"}, None, id="no-subtypes"
        ),
    ],
)
def test_subtype_is_read_from_public_content(game_type, content, expected):
    # when
    subtype = _factory.find_subtype(game_type, content)

    # then
    assert subtype == expected
