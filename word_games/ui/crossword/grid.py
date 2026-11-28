"""The crossword grid: draws a draft and turns input into events.

It holds no rules. Clicks, letters and keys are dispatched as events; the
editor decides what they do and sets `draft`, `active`, `direction` and
`selection` back, which redraws the grid.

Only cells with content are drawn one by one; the empty grid is a single
rectangle plus its lines, so a 64 x 64 grid redraws quickly.
"""

from typing import Final

from kivy.base import EventLoop
from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, InstructionGroup, Line, Rectangle
from kivy.graphics.texture import Texture
from kivy.metrics import dp, sp
from kivy.properties import ObjectProperty, OptionProperty
from kivy.uix.behaviors import FocusBehavior
from kivy.uix.widget import Widget

from word_games.game.crossword import Cell, Direction
from word_games.game.crossword_draft import (
    DIRECTIONS,
    CrosswordDraft,
    number_words,
    uses_codes,
    uses_grid_numbering,
    writing_path,
)
from word_games.ui.hover import HoverBehavior
from word_games.ui.palette import palette


CELL_SIZE: Final = dp(34)
_SELECTION_ALPHA: Final = 0.35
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


class CrosswordGrid(HoverBehavior, FocusBehavior, Widget):
    draft = ObjectProperty(CrosswordDraft())
    active = ObjectProperty(None, allownone=True)
    direction = OptionProperty(Direction.horizontal, options=DIRECTIONS)
    selection = ObjectProperty(frozenset())

    __events__ = (
        "on_cell_pressed",
        "on_letter",
        "on_backspace",
        "on_finish",
        "on_toggle_direction",
        "on_move",
    )

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._textures: dict[tuple[str, float, tuple[float, ...]], Texture] = {}
        self.bind(
            draft=self._redraw,
            active=self._redraw,
            direction=self._redraw,
            selection=self._redraw,
            pos=self._redraw,
        )
        palette.bind(theme_name=self._redraw)
        self.on_draft(self, self.draft)
        self._redraw()

    def on_touch_down(self, touch: object) -> bool:
        if not self.collide_point(*touch.pos):  # type: ignore[attr-defined]
            return super().on_touch_down(touch)
        if getattr(touch, "button", None) in _IGNORED_BUTTONS:
            return False
        # FocusBehavior focuses the grid and marks the touch, so Kivy does
        # not unfocus it again when the button is released.
        super().on_touch_down(touch)
        cell = self._locate_cell(*touch.pos)  # type: ignore[attr-defined]
        self.dispatch("on_cell_pressed", cell, _is_ctrl_held())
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
        if name in {"backspace", "delete"}:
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

    def on_cell_pressed(self, cell: Cell, ctrl: bool) -> None: ...  # noqa: FBT001

    def on_letter(self, letter: str) -> None: ...

    def on_backspace(self) -> None: ...

    def on_finish(self) -> None: ...

    def on_toggle_direction(self) -> None: ...

    def on_move(self, offset: tuple[int, int]) -> None: ...

    def on_draft(self, _grid: object, draft: CrosswordDraft) -> None:
        self.size = (
            draft.size.columns * CELL_SIZE,
            draft.size.rows * CELL_SIZE,
        )

    def _locate_cell(self, x: float, y: float) -> Cell:
        column = int((x - self.x) // CELL_SIZE)
        row = int((self.top - y) // CELL_SIZE)
        return row, column

    def _compute_cell_origin(self, cell: Cell) -> tuple[float, float]:
        row, column = cell
        return self.x + column * CELL_SIZE, self.top - (row + 1) * CELL_SIZE

    def _redraw(self, *_args: object) -> None:
        # As we use only one layer this operation is relatively
        # expensive to redraw all elements suggested improvement is
        # to create separated layers and redraw only those which
        # really have changed
        self.canvas.clear()
        group = InstructionGroup()
        self._draw_empty_grid(group)
        self._draw_cell_fills(group)
        self._draw_grid_lines(group)
        self._draw_letters_and_numbers(group)
        self._draw_cursor(group)
        self.canvas.add(group)

    def _draw_empty_grid(self, group: InstructionGroup) -> None:
        """In a blocked grid every empty cell is a black block."""
        blocked = uses_grid_numbering(self.draft)
        group.add(Color(rgba=palette.block if blocked else palette.background))
        group.add(Rectangle(pos=self.pos, size=self.size))

    def _draw_cell_fills(self, group: InstructionGroup) -> None:
        """Letters given to a codeword's student stand out."""
        starters = self.draft.starters
        for cell, letter in self.draft.letters.items():
            given = letter in starters
            self._fill(
                group, cell, palette.highlight if given else palette.surface
            )
        if self.active is not None:
            for cell in writing_path(
                self.draft.size, self.active, self.direction
            ):
                self._fill(group, cell, palette.surface_pressed)
        selected = (*palette.accent[:3], _SELECTION_ALPHA)
        for cell in self.selection:
            self._fill(group, cell, selected)

    def _fill(
        self, group: InstructionGroup, cell: Cell, rgba: tuple[float, ...]
    ) -> None:
        group.add(Color(rgba=rgba))
        group.add(
            Rectangle(
                pos=self._compute_cell_origin(cell), size=(CELL_SIZE,) * 2
            )
        )

    def _draw_grid_lines(self, group: InstructionGroup) -> None:
        group.add(Color(rgba=palette.border))
        rows, columns = self.draft.size
        for row in range(rows + 1):
            y = self.top - row * CELL_SIZE
            group.add(Line(points=[self.x, y, self.right, y], width=1))
        for column in range(columns + 1):
            x = self.x + column * CELL_SIZE
            group.add(Line(points=[x, self.y, x, self.top], width=1))

    def _draw_letters_and_numbers(self, group: InstructionGroup) -> None:
        for cell, letter in self.draft.letters.items():
            x, y = self._compute_cell_origin(cell)
            self._draw_text(
                group, letter, sp(18), palette.text, x, y, centred=True
            )
        if uses_codes(self.draft):
            self._draw_codes(group)
            return
        shared_numbers = uses_grid_numbering(self.draft)
        labelled: set[tuple[Cell, bool]] = set()
        for item in number_words(self.draft):
            cell, direction = item.word.key
            at_top = shared_numbers or direction == Direction.vertical
            if (cell, at_top) in labelled:
                continue
            labelled.add((cell, at_top))
            x, y = self._compute_cell_origin(cell)
            label_y = y + CELL_SIZE - sp(11) if at_top else y + dp(1)
            self._draw_text(
                group,
                str(item.number),
                sp(9),
                palette.accent,
                x + dp(2),
                label_y,
            )

    def _draw_codes(self, group: InstructionGroup) -> None:
        """On a given letter's highlight the accent is too faint, so its
        code takes the text colour."""
        for cell, letter in self.draft.letters.items():
            x, y = self._compute_cell_origin(cell)
            given = letter in self.draft.starters
            self._draw_text(
                group,
                str(self.draft.codes[letter]),
                sp(9),
                palette.text if given else palette.accent,
                x + dp(2),
                y + CELL_SIZE - sp(11),
            )

    def _draw_text(  # noqa: PLR0913
        self,
        group: InstructionGroup,
        text: str,
        font_size: float,
        rgba: tuple[float, ...],
        x: float,
        y: float,
        *,
        centred: bool = False,
    ) -> None:
        texture = self._render(text, font_size, rgba)
        if centred:
            x += (CELL_SIZE - texture.width) / 2
            y += (CELL_SIZE - texture.height) / 2
        group.add(Color(1, 1, 1, 1))
        group.add(Rectangle(texture=texture, pos=(x, y), size=texture.size))

    def _render(
        self, text: str, font_size: float, rgba: tuple[float, ...]
    ) -> Texture:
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
                rectangle=(x + 1, y + 1, CELL_SIZE - 2, CELL_SIZE - 2),
                width=dp(2),
            )
        )


def _is_ctrl_held() -> bool:
    window = EventLoop.window
    return window is not None and "ctrl" in window.modifiers
