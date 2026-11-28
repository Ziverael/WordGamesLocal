"""Crossword: words placed horizontal or vertical on a grid, each with a clue.

The public content tells the student where each word goes and how long it
is; the letters themselves are only in the sealed answer key.
"""

from collections import Counter
from collections.abc import Iterable, Iterator
from enum import StrEnum, auto
from typing import Annotated, Final, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    NonNegativeInt,
    PositiveInt,
    model_validator,
)

from word_games.game.model import (
    GameEntry,
    SplitContent,
    raise_if_duplicated_item_ids,
)


DEFAULT_GRID_SIDE: Final[PositiveInt] = 15
MIN_GRID_SIDE: Final[PositiveInt] = 2
MAX_GRID_SIDE: Final[PositiveInt] = 64


class Direction(StrEnum):
    vertical = auto()
    horizontal = auto()


type Cell = tuple[int, int]
type GridSide = Annotated[int, Field(ge=MIN_GRID_SIDE, le=MAX_GRID_SIDE)]


class CrosswordLayout(StrEnum):
    freeform = auto()
    codeword = auto()
    blocked_grid = auto()


def number_start_cells(starts: Iterable[Cell]) -> dict[Cell, int]:
    """Printed-crossword numbering: start cells in reading order."""
    return {
        cell: number for number, cell in enumerate(sorted(set(starts)), start=1)
    }


def step(cell: Cell, direction: Direction, distance: int = 1) -> Cell:
    row, column = cell
    if direction == Direction.horizontal:
        return row, column + distance
    return row + distance, column


class CrosswordEntry(GameEntry):
    number: PositiveInt
    clue: str = Field(min_length=1)
    answer: str = Field(min_length=2)
    row: NonNegativeInt
    column: NonNegativeInt
    direction: Direction

    def iter_cells(self) -> Iterator[tuple[Cell, str]]:
        start = (self.row, self.column)
        for distance, letter in enumerate(self.answer):
            yield step(start, self.direction, distance), letter


class Crossword(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    layout: CrosswordLayout = CrosswordLayout.freeform
    rows: GridSide = DEFAULT_GRID_SIDE
    columns: GridSide = DEFAULT_GRID_SIDE
    entries: list[CrosswordEntry] = Field(min_length=1)

    @model_validator(mode="after")
    def _item_ids_and_numbers_are_unique(self) -> Self:
        """A blocked grid is numbered like a printed crossword, where an
        across and a down word starting in one cell share the number."""
        raise_if_duplicated_item_ids(entry.item_id for entry in self.entries)
        shared = self.layout is CrosswordLayout.blocked_grid
        numbers = Counter(
            (entry.number, entry.direction if shared else None)
            for entry in self.entries
        )
        if duplicated := sorted(
            number for (number, _), count in numbers.items() if count > 1
        ):
            msg = f"Word numbers must be unique, duplicated: {duplicated}."
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _blocked_grid_is_numbered_in_reading_order(self) -> Self:
        if self.layout is not CrosswordLayout.blocked_grid:
            return self
        numbers = number_start_cells(
            (entry.row, entry.column) for entry in self.entries
        )
        for entry in self.entries:
            if entry.number != numbers[entry.row, entry.column]:
                msg = (
                    f"Word {entry.number} should be numbered"
                    f" {numbers[entry.row, entry.column]}: a blocked grid is"
                    " numbered in reading order."
                )
                raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _entries_fit_and_agree(self) -> Self:
        """Two words crossing in a cell must put the same letter there."""
        letters: dict[Cell, str] = {}
        for entry in self.entries:
            for (row, column), letter in entry.iter_cells():
                if not (0 <= row < self.rows and 0 <= column < self.columns):
                    msg = f"Word {entry.number} does not fit in the grid."
                    raise ValueError(msg)
                if letters.setdefault((row, column), letter) != letter:
                    msg = f"Word {entry.number} disagrees with a crossing word."
                    raise ValueError(msg)
        return self

    def split_answers(self) -> SplitContent:
        public_entries: list[JsonValue] = [
            {
                **entry.model_dump(exclude={"answer"}),
                "length": len(entry.answer),
            }
            for entry in self.entries
        ]
        return SplitContent(
            public={
                "layout": self.layout.value,
                "rows": self.rows,
                "columns": self.columns,
                "entries": public_entries,
            },
            answer_key={entry.item_id: entry.answer for entry in self.entries},
        )
