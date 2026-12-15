"""A grid of square cells that turns input into events, shared by the
crossword editor and the crossword player.

It holds no rules. Clicks, letters and keys are dispatched as events and
the screen around it decides what they do. Subclasses draw their own
content in `_redraw` with the primitives here, which cache rendered text so
a large grid redraws quickly.
"""

from typing import Final

from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, InstructionGroup, Line, Rectangle
from kivy.graphics.texture import Texture
from kivy.metrics import dp
from kivy.properties import NumericProperty, ObjectProperty, OptionProperty
from kivy.uix.behaviors import FocusBehavior
from kivy.uix.widget import Widget

from word_games.game.crossword import Direction
from word_games.game.grid import Cell
from word_games.ui.colour import Rgba
from word_games.ui.geometry import Point
from word_games.ui.hover import HoverBehavior
from word_games.ui.keyboard import is_ctrl_held
from word_games.ui.palette import palette


CELL_SIZE: Final = dp(34)
MIN_ZOOM: Final = 0.5
MAX_ZOOM: Final = 2.0
ZOOM_STEP: Final = 0.1
_ZOOM_KEYS: Final[dict[str, int]] = {
    "=": 1,
    "+": 1,
    "numpadadd": 1,
    "-": -1,
    "numpadsubstract": -1,
}
_ARROW_STEPS: Final[dict[str, tuple[int, int]]] = {
    "up": (-1, 0),
    "down": (1, 0),
    "left": (0, -1),
    "right": (0, 1),
}
_FINISH_KEYS: Final = frozenset({"enter", "numpadenter"})
# Touchscreens and pens report no button, so only these are ignored.
_IGNORED_BUTTONS: Final = frozenset(
    {"right", "middle", "scrollup", "scrolldown", "scrollleft", "scrollright"}
)


class CellGrid(HoverBehavior, FocusBehavior, Widget):
    """Zoomable: `zoom` scales the cells and everything drawn in them, and
    Ctrl with plus, minus or 0 changes it from the keyboard."""

    active = ObjectProperty(None, allownone=True)
    direction = OptionProperty(Direction.horizontal, options=list(Direction))
    zoom = NumericProperty(1.0)

    __events__: tuple[str, ...] = (
        "on_cell_pressed",
        "on_letter",
        "on_backspace",
        "on_finish",
        "on_toggle_direction",
        "on_move",
    )

    def __init__(self, **kwargs: object) -> None:
        # Set before Widget.__init__, which applies `kwargs`: a subclass's
        # property handler (e.g. a new puzzle) may already fit the cells.
        self._shape = (0, 0)
        self._textures: dict[tuple[str, float, Rgba], Texture] = {}
        super().__init__(**kwargs)
        self.bind(active=self._redraw, direction=self._redraw, pos=self._redraw)
        self.bind(zoom=self._apply_zoom)
        palette.bind(theme_name=self._redraw)

    def on_touch_down(self, touch: object) -> bool:
        if not self.collide_point(*touch.pos):  # type: ignore[attr-defined]
            return super().on_touch_down(touch)
        if getattr(touch, "button", None) in _IGNORED_BUTTONS:
            return False
        # FocusBehavior focuses the grid and marks the touch, so Kivy does
        # not unfocus it again when the button is released.
        super().on_touch_down(touch)
        cell = self._locate_cell(*touch.pos)  # type: ignore[attr-defined]
        self.dispatch("on_cell_pressed", cell, is_ctrl_held())
        return True

    def keyboard_on_textinput(self, _window: object, text: str) -> None:
        for character in text:
            if character == " ":
                self.dispatch("on_toggle_direction")
            else:
                self.dispatch("on_letter", character)

    def keyboard_on_key_down(
        self,
        window: object,
        keycode: tuple[int, str],
        text: str,
        modifiers: list[str],
    ) -> bool:
        name = keycode[1]
        if "ctrl" in modifiers and (name in _ZOOM_KEYS or name == "0"):
            self.zoom_by(_ZOOM_KEYS.get(name, 0))
            if name == "0":
                self.zoom = 1.0
        elif name in {"backspace", "delete"}:
            self.dispatch("on_backspace")
        elif name in _FINISH_KEYS:
            self.dispatch("on_finish")
        elif name in _ARROW_STEPS:
            self.dispatch("on_move", _ARROW_STEPS[name])
        else:
            return super().keyboard_on_key_down(
                window, keycode, text, modifiers
            )
        return True

    def keyboard_on_key_up(
        self, window: object, keycode: tuple[int, str]
    ) -> bool:
        """Kivy lets go of the keyboard when Esc is released. Here Esc is
        the program's Back key, which may only ask (see `Navigator`); if
        the answer is to stay, typing carries on. Leaving a screen
        releases the keyboard instead."""
        if keycode[1] == "escape":
            return True
        return bool(super().keyboard_on_key_up(window, keycode))

    def on_cell_pressed(self, cell: Cell, ctrl: bool) -> None: ...  # noqa: FBT001

    def on_letter(self, letter: str) -> None: ...

    def on_backspace(self) -> None: ...

    def on_finish(self) -> None: ...

    def on_toggle_direction(self) -> None: ...

    def on_move(self, offset: tuple[int, int]) -> None: ...

    def _redraw(self, *_args: object) -> None: ...

    @property
    def cell_size(self) -> float:
        return CELL_SIZE * self.zoom

    def zoom_by(self, steps: int) -> None:
        zoom = round(self.zoom + steps * ZOOM_STEP, 2)
        self.zoom = min(MAX_ZOOM, max(MIN_ZOOM, zoom))

    def _scale(self, length: float) -> float:
        return length * self.zoom

    def _apply_zoom(self, *_args: object) -> None:
        self._fit_cells(*self._shape)
        self._redraw()

    def _fit_cells(self, rows: int, columns: int) -> None:
        self._shape = (rows, columns)
        self.size = (columns * self.cell_size, rows * self.cell_size)

    def _locate_cell(self, x: float, y: float) -> Cell:
        column = int((x - self.x) // self.cell_size)
        row = int((self.top - y) // self.cell_size)
        return row, column

    def _compute_cell_origin(self, cell: Cell) -> Point:
        row, column = cell
        return self.x + column * self.cell_size, self.top - (
            row + 1
        ) * self.cell_size

    def _fill(self, group: InstructionGroup, cell: Cell, rgba: Rgba) -> None:
        group.add(Color(rgba=rgba))
        group.add(
            Rectangle(
                pos=self._compute_cell_origin(cell), size=(self.cell_size,) * 2
            )
        )

    def _outline(self, group: InstructionGroup, cell: Cell, rgba: Rgba) -> None:
        group.add(Color(rgba=rgba))
        group.add(
            Line(
                rectangle=(
                    *self._compute_cell_origin(cell),
                    self.cell_size,
                    self.cell_size,
                ),
                width=1,
            )
        )

    def _draw_grid_lines(
        self, group: InstructionGroup, rows: int, columns: int
    ) -> None:
        group.add(Color(rgba=palette.border))
        for row in range(rows + 1):
            y = self.top - row * self.cell_size
            group.add(Line(points=[self.x, y, self.right, y], width=1))
        for column in range(columns + 1):
            x = self.x + column * self.cell_size
            group.add(Line(points=[x, self.y, x, self.top], width=1))

    def _draw_text(  # noqa: PLR0913
        self,
        group: InstructionGroup,
        text: str,
        font_size: float,
        rgba: Rgba,
        x: float,
        y: float,
        *,
        centred: bool = False,
    ) -> None:
        texture = self._render(text, font_size, rgba)
        if centred:
            x += (self.cell_size - texture.width) / 2
            y += (self.cell_size - texture.height) / 2
        group.add(Color(1, 1, 1, 1))
        group.add(Rectangle(texture=texture, pos=(x, y), size=texture.size))

    def _render(self, text: str, font_size: float, rgba: Rgba) -> Texture:
        """Cached: a 64 x 64 grid repeats few distinct letters."""
        key = (text, font_size, tuple(rgba))
        if key not in self._textures:
            label = CoreLabel(
                text=text, font_size=font_size, bold=True, color=rgba
            )
            label.refresh()
            self._textures[key] = label.texture
        return self._textures[key]

    def _draw_cursor(self, group: InstructionGroup) -> None:
        if self.active is None:
            return
        x, y = self._compute_cell_origin(self.active)
        group.add(Color(rgba=palette.accent))
        group.add(
            Line(
                rectangle=(
                    x + 1,
                    y + 1,
                    self.cell_size - 2,
                    self.cell_size - 2,
                ),
                width=dp(2),
            )
        )
