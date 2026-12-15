"""Grids: of letters in a crossword, of cards in memory. A cell is its row
and its column, counted from 0 at the top left."""

from typing import NamedTuple

from pydantic import PositiveInt


type Cell = tuple[int, int]


class GridSize(NamedTuple):
    rows: PositiveInt
    columns: PositiveInt

    def contains(self, cell: Cell) -> bool:
        row, column = cell
        return 0 <= row < self.rows and 0 <= column < self.columns
