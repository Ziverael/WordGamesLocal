"""The crossword editor's grid: draws a draft.

It holds no rules. Input arrives as `CellGrid` events; the editor decides
what they do and sets `draft`, `active`, `direction` and `selection` back,
which redraws the grid.

Only cells with content are drawn one by one; the empty grid is a single
rectangle plus its lines, so a 64 x 64 grid redraws quickly.
"""

from typing import TYPE_CHECKING, Final

from kivy.graphics import Color, InstructionGroup, Rectangle
from kivy.metrics import dp, sp
from kivy.properties import ObjectProperty

from word_games.game.crossword import Direction
from word_games.game.crossword_draft import (
    CrosswordDraft,
    number_words,
    uses_codes,
    uses_grid_numbering,
    writing_path,
)
from word_games.ui.cell_grid import CellGrid
from word_games.ui.palette import palette


if TYPE_CHECKING:
    from word_games.game.grid import Cell


_SELECTION_ALPHA: Final = 0.35


class CrosswordGrid(CellGrid):
    draft = ObjectProperty(CrosswordDraft())
    selection = ObjectProperty(frozenset())

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.bind(draft=self._redraw, selection=self._redraw)
        self.on_draft(self, self.draft)
        self._redraw()

    def on_draft(self, _grid: object, draft: CrosswordDraft) -> None:
        self._fit_cells(draft.size.rows, draft.size.columns)

    def _redraw(self, *_args: object) -> None:
        # As we use only one layer this operation is relatively
        # expensive to redraw all elements suggested improvement is
        # to create separated layers and redraw only those which
        # really have changed
        self.canvas.clear()
        group = InstructionGroup()
        self._draw_empty_grid(group)
        self._draw_cell_fills(group)
        self._draw_grid_lines(group, *self.draft.size)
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

    def _draw_letters_and_numbers(self, group: InstructionGroup) -> None:
        for cell, letter in self.draft.letters.items():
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
            label_y = (
                y + self.cell_size - self._scale(sp(11))
                if at_top
                else y + self._scale(dp(1))
            )
            self._draw_text(
                group,
                str(item.number),
                self._scale(sp(9)),
                palette.accent,
                x + self._scale(dp(2)),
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
                self._scale(sp(9)),
                palette.text if given else palette.accent,
                x + self._scale(dp(2)),
                y + self.cell_size - self._scale(sp(11)),
            )
