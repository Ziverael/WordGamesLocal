"""Crossword: words placed horizontal or vertical on a grid.

The public content tells the student where each word goes and how long it
is; the letters themselves are only in the sealed answer key.

A freeform or blocked-grid crossword gives a clue for every word. A
codeword gives none: each letter is shown as its number from the letter key
(`codes`), and the starter letters are given away. The answer key still
holds whole words, because a sealed single letter could be found in at most
26 guesses.
"""

import unicodedata
from collections import Counter
from collections.abc import Iterable, Iterator
from enum import StrEnum, auto
from typing import Annotated, Any, Final, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    JsonValue,
    NonNegativeInt,
    PositiveInt,
    StringConstraints,
    model_validator,
)

from word_games.game.grid import Cell
from word_games.game.model import (
    GameEntry,
    SplitContent,
    raise_if_duplicated_item_ids,
)
from word_games.i18n import gettext_noop as N_


DEFAULT_GRID_SIDE: Final[PositiveInt] = 15
MIN_GRID_SIDE: Final[PositiveInt] = 2
MAX_GRID_SIDE: Final[PositiveInt] = 64


class Direction(StrEnum):
    vertical = auto()
    horizontal = auto()


# Untranslated; translated where shown.
DIRECTION_NAMES: Final = {
    Direction.horizontal: N_("Across"),
    Direction.vertical: N_("Down"),
}


def _is_nfc(value: Any):
    return (
        unicodedata.normalize("NFC", value) if isinstance(value, str) else value
    )


def _is_upper_letter(c: str) -> str:
    if unicodedata.category(c) not in ("Lu", "Lo"):
        msg = "must be an uppercase letter (or a caseless letter, e.g. CJK)"
        raise ValueError(msg)
    return c


type Code = PositiveInt
type GridLetter = Annotated[
    str,
    BeforeValidator(_is_nfc),
    StringConstraints(min_length=1, max_length=1),
    AfterValidator(_is_upper_letter),
]
type GridSide = Annotated[int, Field(ge=MIN_GRID_SIDE, le=MAX_GRID_SIDE)]


class CrosswordLayout(StrEnum):
    freeform = auto()
    codeword = auto()
    blocked_grid = auto()


def numbers_follow_grid(layout: CrosswordLayout) -> bool:
    """Blocked grids and codewords are numbered like printed crosswords,
    where an across and a down word starting in one cell share a number."""
    return layout in {CrosswordLayout.blocked_grid, CrosswordLayout.codeword}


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
    clue: str = ""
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
    codes: dict[GridLetter, Code] = Field(default_factory=dict)
    starters: list[GridLetter] = Field(default_factory=list)

    @model_validator(mode="after")
    def _item_ids_and_numbers_are_unique(self) -> Self:
        raise_if_duplicated_item_ids(entry.item_id for entry in self.entries)
        shared = numbers_follow_grid(self.layout)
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
        if not numbers_follow_grid(self.layout):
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

    @model_validator(mode="after")
    def _clues_match_layout(self) -> Self:
        if self.layout is CrosswordLayout.codeword:
            return self
        for entry in self.entries:
            if not entry.clue.strip():
                msg = f"Word {entry.number} needs a clue."
                raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _codes_match_letters(self) -> Self:
        if self.layout is not CrosswordLayout.codeword:
            if self.codes or self.starters:
                msg = "Only a codeword has a letter key and given letters."
                raise ValueError(msg)
            return self
        letters = {letter for entry in self.entries for letter in entry.answer}
        if self.codes.keys() != letters:
            msg = "The letter key must number every letter in the grid."
            raise ValueError(msg)
        if sorted(self.codes.values()) != list(range(1, len(letters) + 1)):
            msg = f"The letter key must use the numbers 1 to {len(letters)}."
            raise ValueError(msg)
        if not self.starters or not set(self.starters) <= letters:
            msg = "Give the student at least one letter from the grid."
            raise ValueError(msg)
        return self

    def split_answers(self) -> SplitContent:
        public: dict[str, JsonValue] = {
            "layout": self.layout.value,
            "rows": self.rows,
            "columns": self.columns,
            "entries": [self._describe_publicly(e) for e in self.entries],
        }
        if self.layout is CrosswordLayout.codeword:
            public["starters"] = {
                str(self.codes[letter]): letter for letter in self.starters
            }
        return SplitContent(
            public=public,
            answer_key={entry.item_id: entry.answer for entry in self.entries},
        )

    def _describe_publicly(self, entry: CrosswordEntry) -> JsonValue:
        if self.layout is CrosswordLayout.codeword:
            return {
                **entry.model_dump(exclude={"answer", "clue", "number"}),
                "codes": [self.codes[letter] for letter in entry.answer],
            }
        return {
            **entry.model_dump(exclude={"answer"}),
            "length": len(entry.answer),
        }
