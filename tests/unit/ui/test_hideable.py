from unittest.mock import Mock

import pytest
from kivy.uix.button import Button

from word_games.ui import widgets as _widgets


pytestmark = pytest.mark.atomic


@pytest.mark.parametrize(
    ("shown", "expected"),
    [
        pytest.param(True, True, id="shown-takes-the-click"),
        pytest.param(False, False, id="hidden-lets-it-through"),
    ],
)
def test_only_a_shown_box_takes_clicks(shown, expected):
    # given
    box = _widgets.HideableFloat(shown=shown, size=(100, 0))
    box.add_widget(Button(size_hint=(None, None), size=(100, 48)))
    touch = Mock(x=10, y=10, pos=(10, 10), ud={}, is_mouse_scrolling=False)

    # when
    taken = box.on_touch_down(touch)

    # then
    assert taken is expected
