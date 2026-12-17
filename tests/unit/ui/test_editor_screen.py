import pytest

from word_games.game.crossword import CrosswordLayout
from word_games.game.matching import MatchingLayout
from word_games.game.model import GameType
from word_games.ui.game_catalog import GameSelection, find_description
from word_games.ui.screens import editor as _editor


pytestmark = pytest.mark.atomic


def test_crossword_editor_shows_its_subtype_description():
    # given
    screen = _editor.EditorScreen(name="editor")
    selection = GameSelection(GameType.crossword, CrosswordLayout.codeword)

    # when
    screen.edit_new_game(selection)

    # then
    assert screen.ids.content.children[0].description == find_description(
        selection
    )


def test_matching_editor_opens_in_the_chosen_layout():
    # given
    screen = _editor.EditorScreen(name="editor")

    # when
    screen.edit_new_game(
        GameSelection(GameType.matching, MatchingLayout.categories)
    )

    # then
    editor = screen.ids.content.children[0]
    assert (editor.layout, screen.heading) == (
        MatchingLayout.categories,
        "New game: Matching: Categories",
    )
