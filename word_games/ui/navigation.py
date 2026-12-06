"""Moving between screens, and quitting.

A screen with work that leaving would lose says so in
`describe_unsaved_work`, as a sentence, or None when nothing would be lost.
Going back from it, and quitting the program, then ask first. Every way of
leaving goes through here: the header's back button, Esc, a screen's own
Close, and the window's close button. A screen left behind gives up the
keyboard, so no key reaches a screen no longer shown.
"""

from typing import Protocol, runtime_checkable

from kivy.app import App
from kivy.uix.screenmanager import ScreenManager

from word_games.i18n import gettext as _
from word_games.ui.keyboard import release_focus
from word_games.ui.widgets import ask_to_confirm


@runtime_checkable
class HoldsUnsavedWork(Protocol):
    def describe_unsaved_work(self) -> str | None: ...


class Navigator(ScreenManager):
    """Remembers the screens visited, so every screen can go back.

    `current` is the Kivy property of ScreenManager. It is annotated here
    only because Kivy ships no type hints.
    """

    current: str

    def __init__(self, main_menu_screen: str, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.main_menu_screen = main_menu_screen
        self._visited: list[str] = []
        self._asking_to_quit = False

    def show(self, screen_name: str) -> None:
        self._visited.append(self.current)
        release_focus(self.current_screen)
        self.transition.direction = "left"
        self.current = screen_name

    def go_back(self) -> None:
        if not self._visited:
            return
        unsaved = self._find_unsaved_work()
        if unsaved is None:
            self._return()
            return
        ask_to_confirm(
            _("{unsaved} Leave anyway?").format(unsaved=unsaved),
            _("Leave"),
            self._return,
        )

    def request_quit(self) -> None:
        """Always asks; a second request while it asks is ignored."""
        if self._asking_to_quit:
            return
        unsaved = self._find_unsaved_work()
        message = (
            _("Quit Word Games?")
            if unsaved is None
            else _("{unsaved} Quit Word Games anyway?").format(unsaved=unsaved)
        )
        self._asking_to_quit = True
        prompt = ask_to_confirm(message, _("Quit"), App.get_running_app().stop)
        prompt.bind(on_dismiss=self._stop_asking_to_quit)

    def is_main_menu(self) -> bool:
        return self.current == self.main_menu_screen

    def _return(self) -> None:
        release_focus(self.current_screen)
        self.transition.direction = "right"
        self.current = self._visited.pop()

    def _find_unsaved_work(self) -> str | None:
        screen = self.current_screen
        if isinstance(screen, HoldsUnsavedWork):
            return screen.describe_unsaved_work()
        return None

    def _stop_asking_to_quit(self, *_args: object) -> None:
        self._asking_to_quit = False
