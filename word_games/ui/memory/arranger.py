"""The faces of a game's cards, for the teacher to check and to lay out.

While `movable`, dragging a card onto another swaps them. Clicking one and
then the other does the same, which is easier on a touchpad.
"""

from kivy.properties import BooleanProperty

from word_games.ui.card_grid import CardGrid, CardView


class CardArranger(CardGrid):
    movable = BooleanProperty(defaultvalue=False)

    __events__ = ("on_swap",)

    def __init__(self, **kwargs: object) -> None:
        self._marked: int | None = None
        super().__init__(**kwargs)
        self.bind(movable=lambda *_args: self._mark(None))

    def on_swap(self, one: int, other: int) -> None: ...

    def on_touch_down(self, touch: object) -> bool:
        place = self.find_place(*touch.pos)  # type: ignore[attr-defined]
        if (
            not self.movable
            or place is None
            or getattr(touch, "button", "left") != "left"
        ):
            return bool(super().on_touch_down(touch))
        touch.grab(self)  # type: ignore[attr-defined]
        touch.ud["card"] = place  # type: ignore[attr-defined]
        self._draw_on_top(self.cards[place])
        return True

    def on_touch_move(self, touch: object) -> bool:
        if touch.grab_current is not self:  # type: ignore[attr-defined]
            return bool(super().on_touch_move(touch))
        card = self.cards[touch.ud["card"]]  # type: ignore[attr-defined]
        card.x += touch.dx  # type: ignore[attr-defined]
        card.y += touch.dy  # type: ignore[attr-defined]
        return True

    def on_touch_up(self, touch: object) -> bool:
        if touch.grab_current is not self:  # type: ignore[attr-defined]
            return bool(super().on_touch_up(touch))
        touch.ungrab(self)  # type: ignore[attr-defined]
        dragged = touch.ud["card"]  # type: ignore[attr-defined]
        # Every card in its place first: the dragged one is under the
        # pointer and would hide the card it is dropped on.
        self._place_cards()
        self._drop(dragged, self.find_place(*touch.pos))  # type: ignore[attr-defined]
        return True

    def _drop(self, dragged: int, target: int | None) -> None:
        if target is None:
            return
        if target != dragged:
            self._swap(dragged, target)
        elif self._marked is None:
            self._mark(dragged)
        elif self._marked == dragged:
            self._mark(None)
        else:
            self._swap(self._marked, dragged)

    def _swap(self, one: int, other: int) -> None:
        self._mark(None)
        self.dispatch("on_swap", one, other)

    def _mark(self, place: int | None) -> None:
        self._marked = place
        for index, card in enumerate(self.cards):
            card.highlighted = index == place

    def _draw_on_top(self, card: CardView) -> None:
        """Moves the drawing only; `cards` keeps the order of the places."""
        self.canvas.remove(card.canvas)
        self.canvas.add(card.canvas)
