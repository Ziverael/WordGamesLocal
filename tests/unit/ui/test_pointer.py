from unittest.mock import Mock

import pytest

from word_games.ui import pointer as _pointer


pytestmark = pytest.mark.atomic


@pytest.mark.parametrize(
    ("button", "expected"),
    [
        pytest.param("left", True, id="left-button"),
        pytest.param(None, True, id="finger"),
        pytest.param("right", False, id="right-button"),
        pytest.param("scrollup", False, id="wheel"),
    ],
)
def test_left_button_and_fingers_press(button, expected):
    # when
    is_press = _pointer.is_main_press(Mock(button=button))

    # then
    assert is_press is expected
