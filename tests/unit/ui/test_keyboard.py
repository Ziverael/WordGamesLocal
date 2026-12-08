from unittest.mock import Mock

import pytest

from word_games.ui import keyboard as _keyboard


pytestmark = pytest.mark.atomic

TAB = 9


class PlayableScreen:
    def __init__(self) -> None:
        self.entered = 0

    def take_keyboard(self) -> None:
        self.entered += 1


@pytest.mark.parametrize(
    ("key", "modifiers", "expected"),
    [
        pytest.param(TAB, [], (True, 1), id="tab"),
        pytest.param(TAB, ["shift"], (True, 1), id="shift-tab"),
        pytest.param(TAB, ["numlock"], (True, 1), id="lock-keys-ignored"),
        pytest.param(TAB, ["alt"], (False, 0), id="switching-windows"),
        pytest.param(ord("a"), [], (False, 0), id="another-key"),
    ],
)
def test_tab_gives_the_screen_the_keyboard(key, modifiers, expected):
    # given
    screen = PlayableScreen()
    navigator = Mock(current_screen=screen)

    # when
    handled = _keyboard.tab_behaviour(navigator, None, key, 0, None, modifiers)

    # then
    assert (handled, screen.entered) == expected


def test_tab_is_left_alone_on_other_screens():
    # given
    navigator = Mock(current_screen=object())

    # when
    handled = _keyboard.tab_behaviour(navigator, None, TAB)

    # then
    assert handled is False
