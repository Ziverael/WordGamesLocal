"""The cards a player turns over, by mouse, touch or keyboard."""

from typing import Final

from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty
from kivy.uix.behaviors import FocusBehavior

from word_games.game.memory_play import MemoryAttempt
from word_games.ui.card_grid import CardGrid


_ARROW_STEPS: Final[dict[str, tuple[int, int]]] = {
    "up": (-1, 0),
    "down": (1, 0),
    "left": (0, -1),
    "right": (0, 1),
}
_FINISH_KEYS: Final = frozenset({"enter", "numpadenter"})


class MemoryCards(FocusBehavior, CardGrid):
    attempt = ObjectProperty(MemoryAttempt())
    active = NumericProperty(None, allownone=True)
    locked = BooleanProperty(defaultvalue=False)

    __events__ = (
        "on_card_pressed",
        "on_turn",
        "on_move",
        "on_finish",
        "on_tab",
    )

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.bind(
            attempt=self.show_attempt,
            active=self.show_attempt,
            locked=self.show_attempt,
        )

    def on_card_pressed(self, place: int) -> None: ...

    def on_turn(self) -> None: ...

    def on_move(self, offset: tuple[int, int]) -> None: ...

    def on_finish(self) -> None: ...

    def on_tab(self) -> None: ...

    def show_attempt(self, *_args: object) -> None:
        for place, (view, card) in enumerate(
            zip(self.cards, self.attempt.cards, strict=False)
        ):
            view.found = card.item_id in self.attempt.partners
            view.face_up = view.found or card.item_id in self.attempt.turned
            view.highlighted = place == self.active and not self.locked

    def on_touch_down(self, touch: object) -> bool:
        if not self.collide_point(*touch.pos):  # type: ignore[attr-defined]
            return bool(super().on_touch_down(touch))
        if getattr(touch, "button", "left") != "left":
            return False
        super().on_touch_down(touch)
        place = self.find_place(*touch.pos)  # type: ignore[attr-defined]
        if place is not None:
            self.dispatch("on_card_pressed", place)
        return True

    def keyboard_on_key_down(
        self,
        window: object,
        keycode: tuple[int, str],
        text: str,
        modifiers: list[str],
    ) -> bool:
        name = keycode[1]
        if name in _ARROW_STEPS:
            self.dispatch("on_move", _ARROW_STEPS[name])
        elif name == "spacebar":
            self.dispatch("on_turn")
        elif name in _FINISH_KEYS:
            self.dispatch("on_finish")
        elif name == "tab":
            # Not passed on: Kivy would move the keyboard to another widget.
            self.dispatch("on_tab")
        else:
            return bool(
                super().keyboard_on_key_down(window, keycode, text, modifiers)
            )
        return True

    def keyboard_on_key_up(
        self, window: object, keycode: tuple[int, str]
    ) -> bool:
        """Keeps the keyboard when Esc is released, as `CellGrid` does."""
        if keycode[1] == "escape":
            return True
        return bool(super().keyboard_on_key_up(window, keycode))
