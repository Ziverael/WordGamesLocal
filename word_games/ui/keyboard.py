from typing import TYPE_CHECKING, Final

from kivy.base import EventLoop
from kivy.uix.behaviors import FocusBehavior
from kivy.uix.widget import Widget


if TYPE_CHECKING:
    # For annotations only: navigation imports the widgets, which import
    # this module.
    from word_games.ui.navigation import Navigator


_ESCAPE: Final[int] = 27  # Also Back on Android


def esc_behaviour(navigator: "Navigator", _window, key: int, *_args):
    if key != _ESCAPE:
        return False
    if navigator.is_main_menu():
        navigator.request_quit()
        return True
    navigator.go_back()
    return True


def is_ctrl_held() -> bool:
    window = EventLoop.window
    return window is not None and "ctrl" in window.modifiers


def find_focused_widget() -> FocusBehavior | None:
    """The widget holding the keyboard, if any."""
    window = EventLoop.window
    if window is None:
        return None
    return next(
        (
            widget
            for root in window.children
            for widget in root.walk(restrict=True)
            if isinstance(widget, FocusBehavior) and widget.focus
        ),
        None,
    )


def release_focus(widget: Widget) -> None:
    """Takes the keyboard from `widget` and everything in it."""
    for child in widget.walk(restrict=True):
        if isinstance(child, FocusBehavior):
            child.focus = False
