"""Hooks between the application window and the UI, shared by both clients.

Importing this module creates the window, so only the client app modules
may import it. They are imported after the sound device is opened (see
`word_games.ui.sound`).

Kivy simulates multitouch with the mouse by default: a right click or a
Ctrl + click leaves a red dot that acts as a second finger. Neither client
uses gestures, and the crossword grid uses Ctrl + click to select cells, so
the simulation is switched off. Kivy reads this setting when `App.run`
starts its input providers, which is after `build` calls `connect_window`.
"""

from functools import partial

from kivy.config import Config
from kivy.core.window import Window

from word_games.ui.cursor import ThemedCursor
from word_games.ui.hover import PointerTracker
from word_games.ui.keyboard import esc_behaviour, tab_behaviour
from word_games.ui.navigation import Navigator
from word_games.ui.palette import palette
from word_games.ui.preferences import preferences


def connect_window(navigator: Navigator) -> None:
    disable_multitouch_simulation()
    Window.clearcolor = palette.background
    palette.bind(background=Window.setter("clearcolor"))
    pointer = PointerTracker(Window, ThemedCursor(Window, palette, preferences))
    navigator.bind(current=lambda *_args: pointer.forget_hovered_widgets())
    Window.bind(on_keyboard=partial(esc_behaviour, navigator))
    Window.bind(on_keyboard=partial(tab_behaviour, navigator))
    Window.bind(on_request_close=partial(_ask_before_closing, navigator))


def _ask_before_closing(
    navigator: Navigator, *_args: object, **_kwargs: object
) -> bool:
    """The window's close button: True keeps the window open, and the
    program quits only once the player confirms."""
    navigator.request_quit()
    return True


def disable_multitouch_simulation() -> None:
    Config.set("input", "mouse", "mouse,disable_multitouch")
