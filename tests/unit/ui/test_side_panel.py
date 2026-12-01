from unittest.mock import Mock

import pytest
from kivy.uix.widget import Widget

from word_games.ui import widgets as _widgets


pytestmark = pytest.mark.atomic

STRIP = 14


@pytest.fixture
def panel() -> _widgets.SidePanel:
    panel = _widgets.SidePanel(
        sizable_from="left",
        size_hint_x=None,
        strip_size=STRIP,
        min_size=STRIP,
        max_size=600,
        width=280,
        unfolded_width=280,
    )
    panel.add_widget(Widget())
    return panel


def double_click(panel: _widgets.SidePanel) -> Mock:
    strip = panel._strip
    return Mock(pos=strip.center, is_double_tap=True)


@pytest.mark.parametrize(
    ("toggles", "expected"),
    [
        pytest.param(1, STRIP, id="folds"),
        pytest.param(2, 280, id="unfolds"),
    ],
)
def test_toggle_folds_and_unfolds(panel, toggles, expected):
    # when
    for _ in range(toggles):
        panel.toggle()

    # then
    assert panel.width == expected


def test_unfolding_restores_the_width_the_player_chose(panel):
    # given
    panel.width = 420
    panel.toggle()

    # when
    panel.toggle()

    # then
    assert panel.width == 420


def test_panel_folded_by_dragging_unfolds_to_its_last_width(panel):
    # given
    panel.width = STRIP

    # when
    panel.toggle()

    # then
    assert panel.width == 280


def test_double_click_on_the_divider_folds_the_panel(panel):
    # when
    handled = panel.strip_down(panel._strip, double_click(panel))

    # then
    assert (handled, panel.width) == (True, STRIP)


def test_second_double_click_brings_the_panel_back(panel):
    # given
    panel.width = 420
    panel.strip_down(panel._strip, double_click(panel))

    # when
    panel.strip_down(panel._strip, double_click(panel))

    # then
    assert panel.width == 420
