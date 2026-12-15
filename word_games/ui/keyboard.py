from collections.abc import Collection
from typing import TYPE_CHECKING, Final, Protocol, runtime_checkable

from kivy.base import EventLoop
from kivy.uix.behaviors import FocusBehavior
from kivy.uix.widget import Widget


if TYPE_CHECKING:
    # For annotations only: navigation imports the widgets, which import
    # this module.
    from word_games.ui.navigation import Navigator


# Key names, as a focused widget gets them.
ENTER_KEYS: Final = frozenset({"enter", "numpadenter"})
# Rows down and columns right that an arrow moves by in a grid.
ARROW_STEPS: Final[dict[str, tuple[int, int]]] = {
    "up": (-1, 0),
    "down": (1, 0),
    "left": (0, -1),
    "right": (0, 1),
}
# Key codes, as the window gets them.
_ESCAPE: Final[int] = 27  # Also Back on Android
_TAB: Final[int] = 9
_COMMAND_MODIFIERS: Final = frozenset({"ctrl", "alt", "meta"})


@runtime_checkable
class TakesKeyboard(Protocol):
    """A screen that can be used from the keyboard without a click first."""

    def take_keyboard(self) -> None: ...


def esc_behaviour(navigator: "Navigator", _window, key: int, *_args):
    if key != _ESCAPE:
        return False
    if navigator.is_main_menu():
        navigator.request_quit()
        return True
    navigator.go_back()
    return True


def tab_behaviour(
    navigator: "Navigator",
    _window: object,
    key: int,
    _scancode: object = None,
    _text: object = None,
    modifiers: Collection[str] = (),
    **_kwargs: object,
) -> bool:
    """Kivy sends keys to the focused widget, and until something is clicked
    there is none. Only then does Tab get here: it enters the screen."""
    if key != _TAB or _COMMAND_MODIFIERS & set(modifiers):
        return False
    screen = navigator.current_screen
    if not isinstance(screen, TakesKeyboard):
        return False
    screen.take_keyboard()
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
