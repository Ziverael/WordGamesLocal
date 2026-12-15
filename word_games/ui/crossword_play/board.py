"""The crossword a player fills in.

A freeform crossword shows only the cells its words use, each with its own
border; a blocked grid and a codeword are drawn whole, with every other
cell a block. After checking, `marks` colours each cell right or wrong
(see `mark_cells`), and wrong cells get a corner notch as well; the
letters stay as the player wrote them. Ctrl with the mouse wheel, plus or
minus zooms the grid (see `CellGrid`).
"""

from kivy.graphics import Color, InstructionGroup, Rectangle, Triangle
from kivy.metrics import dp, sp
from kivy.properties import BooleanProperty, ObjectProperty

from word_games.game.crossword import CrosswordLayout, Direction
from word_games.game.crossword_play import (
    CrosswordAttempt,
    CrosswordPuzzle,
    find_word,
    list_cells,
    map_codes,
)
from word_games.game.grid import Cell
from word_games.ui.cell_grid import CellGrid
from word_games.ui.colour import Rgba
from word_games.ui.palette import palette


class CrosswordBoard(CellGrid):
    """Tab and Shift + Tab fire `on_step_word` with +1 or -1 instead of
    moving the keyboard focus to another widget."""

    puzzle = ObjectProperty(None, allownone=True)
    attempt = ObjectProperty(CrosswordAttempt())
    marks = ObjectProperty({})
    locked = BooleanProperty(defaultvalue=False)

    __events__ = ("on_step_word",)

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.bind(
            puzzle=self._redraw,
            attempt=self._redraw,
            marks=self._redraw,
            locked=self._redraw,
        )
        self._redraw()

    def keyboard_on_key_down(
        self,
        window: object,
        keycode: tuple[int, str],
        text: str,
        modifiers: list[str],
    ) -> bool:
        if keycode[1] != "tab":
            return super().keyboard_on_key_down(
                window, keycode, text, modifiers
            )
        self.dispatch("on_step_word", -1 if "shift" in modifiers else 1)
        return True

    def on_step_word(self, steps: int) -> None: ...

    def on_puzzle(self, _board: object, puzzle: CrosswordPuzzle | None) -> None:
        if puzzle is not None:
            self._fit_cells(puzzle.rows, puzzle.columns)

    def _redraw(self, *_args: object) -> None:
        self.canvas.clear()
        if self.puzzle is None:
            return
        group = InstructionGroup()
        cells = list_cells(self.puzzle)
        whole_grid = self.puzzle.layout is not CrosswordLayout.freeform
        if whole_grid:
            group.add(Color(rgba=palette.block))
            group.add(Rectangle(pos=self.pos, size=self.size))
        for cell in cells:
            self._fill(group, cell, self._choose_fill(cell))
        if whole_grid:
            self._draw_grid_lines(group, self.puzzle.rows, self.puzzle.columns)
        else:
            for cell in cells:
                self._outline(group, cell, palette.border)
        self._draw_wrong_notches(group)
        self._draw_labels(group)
        self._draw_letters(group)
        if not self.locked:
            self._draw_cursor(group)
        self.canvas.add(group)

    def _choose_fill(self, cell: Cell) -> Rgba:
        if cell in self.marks:
            return palette.correct if self.marks[cell] else palette.wrong
        if cell in self.attempt.given:
            return palette.highlight
        if not self.locked and cell in self._list_active_word():
            return palette.surface_pressed
        return palette.surface

    def _draw_wrong_notches(self, group: InstructionGroup) -> None:
        """A wrong cell also gets a notch in its top-right corner, so right
        and wrong do not differ by colour alone, which colour-blind players
        may not tell apart."""
        notch = self._scale(dp(10))
        group.add(Color(rgba=palette.text))
        for cell, right in self.marks.items():
            if right:
                continue
            x, y = self._compute_cell_origin(cell)
            right_x, top = x + self.cell_size, y + self.cell_size
            group.add(
                Triangle(
                    points=[
                        right_x - notch,
                        top,
                        right_x,
                        top,
                        right_x,
                        top - notch,
                    ]
                )
            )

    def _list_active_word(self) -> tuple[Cell, ...]:
        if self.active is None:
            return ()
        word = find_word(self.puzzle, self.active, self.direction)
        return () if word is None else word.cells

    def _draw_letters(self, group: InstructionGroup) -> None:
        for cell, letter in self.attempt.letters.items():
            x, y = self._compute_cell_origin(cell)
            self._draw_text(
                group,
                letter,
                self._scale(sp(18)),
                palette.text,
                x,
                y,
                centred=True,
            )

    def _draw_labels(self, group: InstructionGroup) -> None:
        """Codes in a codeword, word numbers otherwise. In a freeform
        crossword an across and a down word starting in one cell have two
        numbers, so the across number goes to the bottom. On a given
        letter's highlight muted text is too faint, so its code takes the
        text colour."""
        if self.puzzle.layout is CrosswordLayout.codeword:
            for cell, code in map_codes(self.puzzle).items():
                self._draw_label(group, cell, str(code), at_top=True)
            return
        shared = self.puzzle.layout is CrosswordLayout.blocked_grid
        for entry in self.puzzle.entries:
            at_top = shared or entry.direction == Direction.vertical
            self._draw_label(
                group,
                (entry.row, entry.column),
                str(entry.number),
                at_top=at_top,
            )

    def _draw_label(
        self, group: InstructionGroup, cell: Cell, text: str, *, at_top: bool
    ) -> None:
        x, y = self._compute_cell_origin(cell)
        self._draw_text(
            group,
            text,
            self._scale(sp(9)),
            palette.text if cell in self.attempt.given else palette.text_muted,
            x + self._scale(dp(2)),
            y + self.cell_size - self._scale(sp(11))
            if at_top
            else y + self._scale(dp(1)),
        )
