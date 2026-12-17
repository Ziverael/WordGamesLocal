"""The board of a matching game: pieces dragged, tapped or moved by keys.

It holds no rules. It reports what the player did and is given the next
`attempt`; every piece then slides to its new place in a straight line at
an even speed. A piece let go where nothing fits slides back.

A tap on a piece picks it up, and a tap on its match puts it there, which
is easier on a touchpad than dragging. Near the upper or lower edge
of what is seen, a dragged piece scrolls the board.
"""

from pathlib import Path
from typing import TYPE_CHECKING, Final

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, InstructionGroup, Line
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    DictProperty,
    NumericProperty,
    ObjectProperty,
    StringProperty,
)
from kivy.uix.behaviors import FocusBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget

from word_games.game.matching import MatchingLayout
from word_games.game.matching_play import MatchingAttempt, list_placed
from word_games.game.model import ItemId
from word_games.ui import widgets  # noqa: F401  registers the kv widgets
from word_games.ui.keyboard import ARROW_STEPS, ENTER_KEYS
from word_games.ui.matching_play.arrangement import (
    Arrangement,
    Frame,
    arrange,
    measure_piece_width,
)
from word_games.ui.matching_play.outline import PieceEdge
from word_games.ui.matching_play.piece import (
    MovablePiece,
    PieceView,
    measure_piece_height,
)
from word_games.ui.palette import palette
from word_games.ui.pointer import is_main_press


if TYPE_CHECKING:
    from word_games.ui.geometry import Point, Rect


MOVE_SECONDS: Final = 0.3
_DRAG_DISTANCE: Final = dp(6)
_SCROLL_EDGE: Final = dp(48)
_SCROLL_SPEED: Final = dp(420)


class PilePanel(BoxLayout):
    count = NumericProperty()

    __events__ = ("on_turn",)

    def on_turn(self, steps: int) -> None: ...


class MatchingBoard(FocusBehavior, Widget):
    """`viewport` is the scroll view the board is in."""

    sheet = ObjectProperty()
    attempt = ObjectProperty(MatchingAttempt())
    marks = DictProperty()
    locked = BooleanProperty(defaultvalue=False)
    viewport = ObjectProperty(None, allownone=True)
    picked = StringProperty(None, allownone=True)
    active = StringProperty(None, allownone=True)

    __events__ = ("on_match", "on_take_back", "on_turn", "on_finish")

    def __init__(self, **kwargs: object) -> None:
        self._pieces: dict[ItemId, PieceView] = {}
        self._arrangement: Arrangement | None = None
        self._panel: PilePanel | None = None
        self._slots = InstructionGroup()
        self._dragged: ItemId | None = None
        self._grip: Point = (0, 0)
        self._pointer: Point = (0, 0)
        super().__init__(**kwargs)
        self.canvas.before.add(self._slots)
        self._build_pieces()
        self._lay_out_later = Clock.create_trigger(self._lay_out_at_once)
        self.bind(
            attempt=self._show_attempt,
            marks=self._show_looks,
            picked=self._show_looks,
            active=self._show_looks,
            locked=self._let_go,
            width=self._lay_out_later,
            viewport=self._follow_viewport,
        )
        palette.bind(theme_name=self._lay_out_later)
        self._follow_viewport()
        self._lay_out_later()

    def on_match(self, card: ItemId, target: ItemId) -> None: ...

    def on_take_back(self, card: ItemId) -> None: ...

    def on_turn(self, steps: int) -> None: ...

    def on_finish(self) -> None: ...

    # Placing the pieces

    def _build_pieces(self) -> None:
        in_columns = self.sheet.layout is MatchingLayout.side_by_side
        for target in self.sheet.targets:
            view = MovablePiece if in_columns else PieceView
            self._pieces[target.item_id] = view(
                text=target.text,
                edge=PieceEdge.knob if in_columns else PieceEdge.plain,
            )
        for card in self.sheet.cards:
            self._pieces[card.item_id] = MovablePiece(
                text=card.text,
                is_card=True,
                edge=PieceEdge.socket if in_columns else PieceEdge.plain,
            )
        if not in_columns:
            self._panel = PilePanel()
            self._panel.bind(on_turn=lambda _p, steps: self._turn(steps))
            self.add_widget(self._panel)
        for piece in self._pieces.values():
            self.add_widget(piece)

    def _follow_viewport(self, *_args: object) -> None:
        if self.viewport is not None:
            self.viewport.bind(
                scroll_y=self._lay_out_at_once, height=self._lay_out_later
            )

    def _show_attempt(self, _board: object, attempt: MatchingAttempt) -> None:
        self.picked = None
        if self.active in attempt.settled:
            self.active = None
        self._lay_out(MOVE_SECONDS)
        self._show_looks()

    def _lay_out_at_once(self, *_args: object) -> None:
        self._lay_out(0)

    def _lay_out(self, seconds: float) -> None:
        if self.width <= 0:
            return
        unit = dp(1)
        width = measure_piece_width(self.sheet, self.width, unit)
        texts = [item.text for item in (*self.sheet.targets, *self.sheet.cards)]
        piece_height = measure_piece_height(texts, width)
        frame = Frame(self.width, piece_height, unit, self._measure_scrolled())
        self._arrangement = arrange(self.sheet, self.attempt, frame)
        seen = self.viewport.height if self.viewport is not None else 0
        self.height = max(self._arrangement.height, seen)
        for item, spot in self._arrangement.pieces.items():
            self._send(item, spot, seconds)
        self._place_panel()
        self._draw_slots()
        self._stack_pieces()

    def _send(self, item: ItemId, spot: "Rect", seconds: float) -> None:
        piece = self._pieces[item]
        piece.size = spot.width, spot.height
        if item == self._dragged:
            return
        x, y = spot.x + self.x, self.top - spot.y - spot.height
        Animation.cancel_all(piece, "x", "y")
        if seconds == 0:
            piece.pos = x, y
        elif (piece.x, piece.y) != (x, y):
            Animation(x=x, y=y, duration=seconds, transition="linear").start(
                piece
            )

    def _place_panel(self) -> None:
        if self._panel is None or self._arrangement is None:
            return
        spot = self._arrangement.pile_panel
        if spot is None:
            return
        self._panel.size = spot.width, spot.height
        self._panel.pos = self.x, self.top - spot.y - spot.height
        self._panel.count = len(self.attempt.pile)

    def _draw_slots(self) -> None:
        self._slots.clear()
        if self._arrangement is None:
            return
        self._slots.add(Color(rgba=palette.border))
        for slot in self._arrangement.slots:
            self._slots.add(
                Line(
                    rounded_rectangle=(
                        self.x + slot.x,
                        self.top - slot.y - slot.height,
                        slot.width,
                        slot.height,
                        dp(8),
                    ),
                    width=dp(1),
                )
            )

    def _stack_pieces(self) -> None:
        """Drawn last is on top: the pile over what is scrolled under it,
        its first card over the others, and the dragged one over all."""
        order: list[Widget] = [
            *(self._pieces[target.item_id] for target in self.sheet.targets),
            *(self._pieces[card] for card in self.attempt.placed),
            *([self._panel] if self._panel is not None else []),
            *(self._pieces[card] for card in reversed(self.attempt.pile)),
        ]
        for widget in order:
            self._draw_on_top(widget)
        if self._dragged is not None:
            self._draw_on_top(self._pieces[self._dragged])

    def _draw_on_top(self, widget: Widget) -> None:
        self.canvas.remove(widget.canvas)
        self.canvas.add(widget.canvas)

    def _show_looks(self, *_args: object) -> None:
        for item, piece in self._pieces.items():
            piece.picked = item == self.picked
            piece.active = item == self.active and not self.locked
            piece.mark = (
                ""
                if item not in self.marks
                else ("right" if self.marks[item] else "wrong")
            )

    def _measure_scrolled(self) -> float:
        if self.viewport is None:
            return 0
        hidden = max(0.0, self.height - self.viewport.height)
        return hidden * (1 - min(1.0, max(0.0, self.viewport.scroll_y)))

    # Mouse and touch

    def on_touch_down(self, touch: object) -> bool:
        if super().on_touch_down(touch):
            return True
        if not self.collide_point(*touch.pos):  # type: ignore[attr-defined]
            return False
        if self.locked or not is_main_press(touch):
            return False
        item = self.find_item(touch.pos)  # type: ignore[attr-defined]
        if item is None:
            self.picked = None
            return False
        touch.grab(self)  # type: ignore[attr-defined]
        touch.ud["piece"] = item  # type: ignore[attr-defined]
        touch.ud["start"] = touch.pos  # type: ignore[attr-defined]
        return True

    def on_touch_move(self, touch: object) -> bool:
        if touch.grab_current is not self:  # type: ignore[attr-defined]
            return bool(super().on_touch_move(touch))
        x, y = touch.pos  # type: ignore[attr-defined]
        item = touch.ud["piece"]  # type: ignore[attr-defined]
        start_x, start_y = touch.ud["start"]  # type: ignore[attr-defined]
        if (
            self._dragged is None
            and not self.locked
            and self._is_movable(item)
            and max(abs(x - start_x), abs(y - start_y)) > _DRAG_DISTANCE
        ):
            self._start_drag(item, (start_x, start_y))
        if self._dragged == item:
            self._pointer = self.to_window(x, y)
            self._drag_to((x, y))
        return True

    def on_touch_up(self, touch: object) -> bool:
        if touch.grab_current is not self:  # type: ignore[attr-defined]
            return bool(super().on_touch_up(touch))
        touch.ungrab(self)  # type: ignore[attr-defined]
        item = touch.ud["piece"]  # type: ignore[attr-defined]
        if self._dragged == item:
            self._drop(item, touch.pos)  # type: ignore[attr-defined]
        elif not self.locked:
            self._tap(item)
        return True

    def find_item(self, point: "Point") -> ItemId | None:
        """The pile's top card hides the others, and its panel what is
        scrolled under it."""
        arrangement = self._arrangement
        if arrangement is None:
            return None
        spot = self._to_spot(point)
        panel = arrangement.pile_panel
        if panel is not None and panel.holds(spot):
            top = next(iter(self.attempt.pile), None)
            return (
                top
                if top is not None and arrangement.pieces[top].holds(spot)
                else None
            )
        hidden = set() if panel is None else set(self.attempt.pile)
        return next(
            (
                item
                for item, place in arrangement.pieces.items()
                if item not in hidden and place.holds(spot)
            ),
            None,
        )

    def _to_spot(self, point: "Point") -> "Point":
        return point[0] - self.x, self.top - point[1]

    def _is_movable(self, item: ItemId) -> bool:
        if self._is_target(item):
            return self.sheet.layout is MatchingLayout.side_by_side
        return item not in self.attempt.settled

    def _is_target(self, item: ItemId) -> bool:
        return any(target.item_id == item for target in self.sheet.targets)

    def _start_drag(self, item: ItemId, grabbed_at: "Point") -> None:
        piece = self._pieces[item]
        Animation.cancel_all(piece, "x", "y")
        self.picked = item
        self._dragged = item
        self._grip = grabbed_at[0] - piece.x, grabbed_at[1] - piece.y
        self._draw_on_top(piece)
        Clock.schedule_interval(self._scroll_at_edge, 0)

    def _drag_to(self, point: "Point") -> None:
        if self._dragged is None:
            return
        self._pieces[self._dragged].pos = (
            point[0] - self._grip[0],
            point[1] - self._grip[1],
        )

    def _scroll_at_edge(self, dt: float) -> None:
        view = self.viewport
        if view is None or self.height <= view.height:
            return
        _x, y = view.parent.to_widget(*self._pointer)
        if y > view.top - _SCROLL_EDGE:
            direction = 1
        elif y < view.y + _SCROLL_EDGE:
            direction = -1
        else:
            return
        moved = direction * _SCROLL_SPEED * dt / (self.height - view.height)
        view.scroll_y = min(1.0, max(0.0, view.scroll_y + moved))
        self._drag_to(self.to_widget(*self._pointer))

    def _stop_drag(self) -> None:
        self._dragged = None
        Clock.unschedule(self._scroll_at_edge)

    def _let_go(self, *_args: object) -> None:
        """Locked while a piece is in the hand: it slides back."""
        if self.locked and self._dragged is not None:
            self._stop_drag()
            self.picked = None
            self._lay_out(MOVE_SECONDS)
        self._show_looks()

    def _drop(self, item: ItemId, point: "Point") -> None:
        self._stop_drag()
        self.picked = None
        before = self.attempt
        match = self._find_match(item, self._to_spot(point))
        if match is not None:
            self.dispatch("on_match", *match)
        else:
            self._take_back(item)
        if self.attempt is before:
            self._lay_out(MOVE_SECONDS)

    def _find_match(
        self, item: ItemId, spot: "Point"
    ) -> tuple[ItemId, ItemId] | None:
        """The card and the target brought together at `spot`."""
        arrangement = self._arrangement
        if arrangement is None:
            return None
        if arrangement.pile_panel and arrangement.pile_panel.holds(spot):
            return None
        if self._is_target(item):
            cards = (card.item_id for card in self.sheet.cards)
            return next(
                (
                    (card, item)
                    for card in cards
                    if arrangement.pieces[card].holds(spot)
                ),
                None,
            )
        return next(
            (
                (item, target)
                for target, zone in arrangement.zones.items()
                if zone.holds(spot)
            ),
            None,
        )

    def _take_back(self, item: ItemId) -> None:
        cards = list_placed(self.attempt, item) if self._is_target(item) else []
        card = next(iter(cards), item)
        if card in self.attempt.placed:
            self.dispatch("on_take_back", card)

    # Tapping, and the same from the keyboard

    def _tap(self, item: ItemId) -> None:
        """Picks a piece up; on a second one, puts the two together."""
        if self.picked is None:
            self.picked = item if self._is_movable(item) else None
            return
        picked, self.picked = self.picked, None
        if picked == item:
            return
        if self._is_target(picked):
            picked, item = item, picked
        if self._is_target(picked):
            return
        target = (
            item if self._is_target(item) else self.attempt.placed.get(item)
        )
        if target is not None:
            self.dispatch("on_match", picked, target)
        else:
            self.picked = item

    def take_keyboard(self) -> None:
        self.focus = True
        if self.active is None:
            self.active = next(iter(self._list_stops()), None)

    def _list_stops(self) -> list[ItemId]:
        """Where the keys lead: to the cards, and with one picked up, to the
        targets."""
        if self.picked is not None:
            return [target.item_id for target in self.sheet.targets]
        waiting = (
            self.attempt.pile
            if self.sheet.layout is MatchingLayout.side_by_side
            else self.attempt.pile[:1]
        )
        placed = [
            card
            for target in self.sheet.targets
            for card in list_placed(self.attempt, target.item_id)
            if card not in self.attempt.settled
        ]
        return [*waiting, *placed]

    def _step(self, offset: int) -> None:
        stops = self._list_stops()
        if not stops:
            return
        place = stops.index(self.active) if self.active in stops else -1
        start = place if place >= 0 or offset > 0 else 0
        self._activate(stops[(start + offset) % len(stops)])

    def _activate(self, item: ItemId | None) -> None:
        self.active = item
        if item is None or self.viewport is None or self._arrangement is None:
            return
        if self.height > self.viewport.height and item not in self.attempt.pile:
            panel = self._arrangement.pile_panel
            covered = 0 if panel is None else panel.height
            self.viewport.scroll_to(
                self._pieces[item], padding=covered / dp(1) + 8
            )

    def _turn(self, steps: int) -> None:
        if not self.locked:
            self.dispatch("on_turn", steps)
            self._activate(next(iter(self.attempt.pile), None))

    def _press_space(self) -> None:
        if self.active is None:
            self.take_keyboard()
            return
        if self.picked is None:
            self.picked = self.active
            self._activate(next(iter(self._list_stops()), None))
            return
        self._tap(self.active)
        self._activate(next(iter(self._list_stops()), None))

    def _press_backspace(self) -> None:
        if self.picked is not None:
            self.active, self.picked = self.picked, None
        elif self.active is not None:
            self._take_back(self.active)

    def keyboard_on_key_down(
        self,
        _window: object,
        keycode: tuple[int, str],
        _text: str,
        _modifiers: list[str],
    ) -> bool:
        name = keycode[1]
        if name in ENTER_KEYS:
            self.dispatch("on_finish")
        elif name in {"escape", "tab"}:
            # Esc leaves the game. Tab stays: Kivy would move the keyboard.
            return name == "tab"
        elif not self.locked:
            self._press_key(name)
        return True

    def _press_key(self, name: str) -> None:
        if name in {"up", "down"} and self._panel and self.picked is None:
            self._turn(1 if name == "down" else -1)
        elif name in ARROW_STEPS:
            self._step(sum(ARROW_STEPS[name]))
        elif name == "spacebar":
            self._press_space()
        elif name == "backspace":
            self._press_backspace()

    def keyboard_on_key_up(
        self, _window: object, _keycode: tuple[int, str]
    ) -> bool:
        """Keeps the keyboard when Esc is released, as `CellGrid` does."""
        return True


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
