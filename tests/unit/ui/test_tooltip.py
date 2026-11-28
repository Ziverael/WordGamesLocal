import pytest
from kivy.core.window import Window
from kivy.uix.widget import Widget

from word_games.ui import tooltip as _tooltip
from word_games.ui.hover import HoverBehavior


pytestmark = pytest.mark.atomic

WINDOW = (800.0, 600.0)
TOOLTIP = (200.0, 60.0)


class TippedWidget(_tooltip.TooltipBehavior, HoverBehavior, Widget): ...


@pytest.fixture
def widget():
    widget = TippedWidget(
        tooltip="Explains the widget", pos=(300, 300), size=(100, 100)
    )
    Window.add_widget(widget)
    yield widget
    widget.hovered = False
    Window.remove_widget(widget)


def shown_tooltips() -> list[str]:
    return [
        child.text
        for child in Window.children
        if isinstance(child, _tooltip.Tooltip)
    ]


@pytest.mark.parametrize(
    ("anchor", "expected"),
    [
        pytest.param(
            _tooltip.Rect(300, 300, 100, 100),
            (250, 300 - _tooltip._GAP - 60),
            id="centred-below",
        ),
        pytest.param(
            _tooltip.Rect(300, 20, 100, 100),
            (250, 20 + 100 + _tooltip._GAP),
            id="above-when-no-room-below",
        ),
        pytest.param(
            _tooltip.Rect(0, 300, 40, 40),
            (_tooltip._MARGIN, 300 - _tooltip._GAP - 60),
            id="kept-inside-left-edge",
        ),
        pytest.param(
            _tooltip.Rect(780, 300, 20, 40),
            (800 - 200 - _tooltip._MARGIN, 300 - _tooltip._GAP - 60),
            id="kept-inside-right-edge",
        ),
    ],
)
def test_tooltip_is_placed_near_its_widget_inside_the_window(anchor, expected):
    # when
    position = _tooltip.place_tooltip(anchor, TOOLTIP, WINDOW)

    # then
    assert position == pytest.approx(expected)


def test_hovering_waits_before_showing_the_tooltip(widget):
    # when
    widget.hovered = True

    # then
    assert (bool(widget._show_later.is_triggered), shown_tooltips()) == (
        True,
        [],
    )


def test_tooltip_shows_after_the_delay(widget):
    # given
    widget.hovered = True

    # when
    widget._show_tooltip()

    # then
    assert shown_tooltips() == ["Explains the widget"]


def test_leaving_cancels_and_hides_the_tooltip(widget):
    # given
    widget.hovered = True
    widget._show_tooltip()

    # when
    widget.hovered = False

    # then
    assert (bool(widget._show_later.is_triggered), shown_tooltips()) == (
        False,
        [],
    )


def test_widget_without_text_shows_no_tooltip(widget):
    # given
    widget.tooltip = ""

    # when
    widget.hovered = True

    # then
    assert bool(widget._show_later.is_triggered) is False


def test_tooltip_waits_one_second():
    # then
    assert _tooltip.TOOLTIP_DELAY_SECONDS == 1.0
