"""A row of numbered boxes, one per question, in the quiz editor and the
quiz player.

Pressing a box picks its question. Where `editable`, a box can be dragged
to another place or removed with its ×, and a last box adds a question.
The boxes wrap onto further rows instead of scrolling, so every question
is in sight. In the editor each box keeps the colour of its question,
wherever it is moved, and a question that cannot be saved yet has a red dot on its top
left corner.
The × is always shown, faintly until pointed at: a touchscreen has no
pointer to make it appear.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Final, NamedTuple

from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    ColorProperty,
    StringProperty,
)
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.stacklayout import StackLayout
from kivy.uix.widget import Widget

from word_games.ui import widgets  # noqa: F401  registers the kv widgets
from word_games.ui.colour import Rgba
from word_games.ui.geometry import Point
from word_games.ui.hover import HoverBehavior


# The corner of a box that holds its remove mark.
REMOVE_MARK_SIZE: Final = dp(14)


class BoxLook(NamedTuple):
    """`state` is "", "answered", "right" or "wrong"."""

    shade: Rgba | None = None
    current: bool = False
    problem: bool = False
    state: str = ""


class QuestionBox(HoverBehavior, Widget):
    number = StringProperty()
    shade = ColorProperty((0, 0, 0, 0))
    has_shade = BooleanProperty(defaultvalue=False)
    current = BooleanProperty(defaultvalue=False)
    problem = BooleanProperty(defaultvalue=False)
    state = StringProperty()
    removable = BooleanProperty(defaultvalue=False)

    def is_on_remove_mark(self, x: float, y: float) -> bool:
        """Only the × itself: a click anywhere else opens the question."""
        return (
            self.removable
            and x >= self.right - REMOVE_MARK_SIZE
            and y >= self.top - REMOVE_MARK_SIZE
        )


class AddBox(HoverBehavior, ButtonBehavior, Widget): ...


class QuestionStrip(StackLayout):
    editable = BooleanProperty(defaultvalue=False)

    __events__ = ("on_select", "on_move", "on_remove", "on_add")

    def __init__(self, **kwargs: object) -> None:
        self.boxes: list[QuestionBox] = []
        super().__init__(**kwargs)

    def on_select(self, place: int) -> None: ...

    def on_move(self, place: int, target: int) -> None: ...

    def on_remove(self, place: int) -> None: ...

    def on_add(self) -> None: ...

    def show_boxes(self, looks: Sequence[BoxLook]) -> None:
        row = self
        while len(self.boxes) > len(looks):
            row.remove_widget(self.boxes.pop())
        while len(self.boxes) < len(looks):
            box = QuestionBox()
            self.boxes.append(box)
            row.add_widget(box, index=1 if self.editable else 0)
        for number, (box, look) in enumerate(
            zip(self.boxes, looks, strict=True), start=1
        ):
            box.number = str(number)
            box.has_shade = look.shade is not None
            box.shade = look.shade or (0, 0, 0, 0)
            box.current, box.problem, box.state = (
                look.current,
                look.problem,
                look.state,
            )
            box.removable = self.editable

    def find_place(self, x: float, y: float) -> int:
        """Where a box dropped at (`x`, `y`) goes: before the first box
        that lies on a lower row, or on the same row further right."""
        return next(
            (
                place
                for place, box in enumerate(self.boxes)
                if _comes_before((x, y), box)
            ),
            len(self.boxes),
        )

    def on_touch_down(self, touch: object) -> bool:
        box = self._find_box(touch)
        if box is None:
            return bool(super().on_touch_down(touch))
        place = self.boxes.index(box)
        local = box.to_widget(*touch.pos)  # type: ignore[attr-defined]
        if box.is_on_remove_mark(*local):
            self.dispatch("on_remove", place)
            return True
        touch.grab(self)  # type: ignore[attr-defined]
        touch.ud["question_box"] = place  # type: ignore[attr-defined]
        touch.ud["start"] = touch.pos  # type: ignore[attr-defined]
        return True

    def on_touch_move(self, touch: object) -> bool:
        if touch.grab_current is not self or not self.editable:  # type: ignore[attr-defined]
            return bool(super().on_touch_move(touch))
        box = self.boxes[touch.ud["question_box"]]  # type: ignore[attr-defined]
        box.x += touch.dx  # type: ignore[attr-defined]
        box.y += touch.dy  # type: ignore[attr-defined]
        return True

    def on_touch_up(self, touch: object) -> bool:
        if touch.grab_current is not self:  # type: ignore[attr-defined]
            return bool(super().on_touch_up(touch))
        touch.ungrab(self)  # type: ignore[attr-defined]
        place = touch.ud["question_box"]  # type: ignore[attr-defined]
        start = touch.ud["start"]  # type: ignore[attr-defined]
        drag = _measure_drag(start, touch.pos)  # type: ignore[attr-defined]
        moved = drag > self.boxes[place].width / 2
        self.do_layout()
        if self.editable and moved:
            target = self.find_place(*touch.pos)  # type: ignore[attr-defined]
            # Past itself, a box leaves its own place empty.
            self.dispatch("on_move", place, target - (target > place))
        else:
            self.dispatch("on_select", place)
        return True

    def _find_box(self, touch: object) -> QuestionBox | None:
        return next(
            (
                box
                for box in self.boxes
                if box.collide_point(*box.parent.to_widget(*touch.pos))  # type: ignore[attr-defined]
                and self.collide_point(*touch.pos)  # type: ignore[attr-defined]
            ),
            None,
        )


def _comes_before(point: Point, box: QuestionBox) -> bool:
    left, bottom = box.to_window(box.x, box.y)
    x, y = point
    on_a_row_above = y > bottom + box.height
    return on_a_row_above or (y >= bottom and x < left + box.width / 2)


def _measure_drag(start: Point, end: Point) -> float:
    return max(abs(end[0] - start[0]), abs(end[1] - start[1]))


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
