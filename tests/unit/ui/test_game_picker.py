import pytest

from word_games.i18n import Language
from word_games.ui.game_catalog import GAME_TILES
from word_games.ui.screens import game_picker as _game_picker
from word_games.ui.translator import translator


pytestmark = pytest.mark.atomic


def test_tiles_follow_a_language_change():
    # given
    screen = _game_picker.GamePickerScreen()
    screen.list_tiles("New Game", GAME_TILES[:1])

    # when
    translator.language = Language.pl

    # then
    assert (
        screen.heading,
        [tile.title for tile in screen.ids.grid.children],
    ) == ("Nowa gra", ["Krzyżówka"])
