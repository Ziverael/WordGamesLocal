"""Playing a crossword from its public content.

A player never sees the answers. The grid is rebuilt from the public content
(where each word starts, its direction and length, its clue, or a
codeword's letter codes) and what the player types is sent for checking word
by word, the same way the words were sealed.

The public content comes from an imported file, so it is validated again
here: every word must fit the grid, and in a codeword two crossing words
must give their shared cell the same code.

A codeword is played as on paper: a letter belongs to its code, so writing
it in one cell writes it in every cell with that code. Given letters cannot
be changed.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from functools import cached_property
from types import MappingProxyType
from typing import Annotated, Final, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    PositiveInt,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from word_games.error import InvalidGameContentError
from word_games.game.crossword import (
    MAX_GRID_SIDE,
    Code,
    CrosswordLayout,
    Direction,
    GridLetter,
    GridSide,
    step,
)
from word_games.game.grid import Cell
from word_games.game.model import (
    Answer,
    ItemId,
    PublicContent,
    raise_if_duplicated_item_ids,
)
from word_games.i18n import gettext as _


# Every cell can start at most one word per direction.
MAX_WORDS: Final = 2 * MAX_GRID_SIDE * MAX_GRID_SIDE
_MAX_CLUE_LENGTH: Final = 500

type WordLength = Annotated[int, Field(ge=2, le=MAX_GRID_SIDE)]
type CellMarks = Mapping[Cell, bool]

_grid_letter: Final[TypeAdapter[str]] = TypeAdapter(GridLetter)


class PuzzleWord(BaseModel):
    """A word as the player sees it: a clue and a length, or codes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    item_id: ItemId
    row: NonNegativeInt
    column: NonNegativeInt
    direction: Direction
    number: PositiveInt | None = None
    clue: str = Field(default="", max_length=_MAX_CLUE_LENGTH)
    length: WordLength | None = None
    codes: list[Code] | None = Field(
        default=None, min_length=2, max_length=MAX_GRID_SIDE
    )

    @property
    def cells(self) -> tuple[Cell, ...]:
        size = self.length if self.length is not None else len(self.codes or ())
        start = (self.row, self.column)
        return tuple(
            step(start, self.direction, distance) for distance in range(size)
        )


class CrosswordPuzzle(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    layout: CrosswordLayout
    rows: GridSide
    columns: GridSide
    entries: list[PuzzleWord] = Field(min_length=1, max_length=MAX_WORDS)
    starters: dict[Code, GridLetter] = Field(default_factory=dict)

    @cached_property
    def cell_set(self) -> frozenset[Cell]:
        """Computed once: every keystroke looks cells up, and the puzzle
        never changes."""
        return frozenset(cell for entry in self.entries for cell in entry.cells)

    @cached_property
    def code_map(self) -> Mapping[Cell, Code]:
        return MappingProxyType(
            {
                cell: code
                for entry in self.entries
                for cell, code in zip(
                    entry.cells, entry.codes or (), strict=False
                )
            }
        )

    @model_validator(mode="after")
    def _words_match_layout(self) -> Self:
        raise_if_duplicated_item_ids(entry.item_id for entry in self.entries)
        coded = self.layout is CrosswordLayout.codeword
        for entry in self.entries:
            if not _matches_layout(entry, coded=coded):
                msg = f"Word {entry.item_id} does not match the layout."
                raise ValueError(msg)
        if self.starters and not coded:
            msg = "Only a codeword gives letters away."
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _words_fit_the_grid(self) -> Self:
        for entry in self.entries:
            for row, column in entry.cells:
                if not (0 <= row < self.rows and 0 <= column < self.columns):
                    msg = f"Word {entry.item_id} does not fit in the grid."
                    raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _crossing_words_share_codes(self) -> Self:
        codes: dict[Cell, Code] = {}
        for entry in self.entries:
            for cell, code in zip(entry.cells, entry.codes or (), strict=False):
                if codes.setdefault(cell, code) != code:
                    msg = (
                        f"Word {entry.item_id} disagrees with a crossing word."
                    )
                    raise ValueError(msg)
        if not self.starters.keys() <= set(codes.values()):
            msg = "A given letter has a code the grid does not use."
            raise ValueError(msg)
        return self


def _matches_layout(entry: PuzzleWord, *, coded: bool) -> bool:
    """A codeword's words carry codes only; the others a number and a
    length."""
    if coded:
        return (
            entry.codes is not None
            and entry.length is None
            and entry.number is None
        )
    return entry.codes is None and None not in (entry.length, entry.number)


@dataclass(frozen=True)
class CrosswordAttempt:
    """What the player has written so far, and which cells were given."""

    letters: Mapping[Cell, str] = field(default_factory=dict)
    given: frozenset[Cell] = frozenset()


def load_puzzle(content: PublicContent) -> CrosswordPuzzle:
    try:
        return CrosswordPuzzle.model_validate(content)
    except ValidationError as error:
        msg = _("This crossword cannot be played: its grid is not valid.")
        raise InvalidGameContentError(msg) from error


def list_cells(puzzle: CrosswordPuzzle) -> frozenset[Cell]:
    return puzzle.cell_set


def map_codes(puzzle: CrosswordPuzzle) -> Mapping[Cell, Code]:
    return puzzle.code_map


def start_attempt(puzzle: CrosswordPuzzle) -> CrosswordAttempt:
    given = {
        cell: puzzle.starters[code]
        for cell, code in map_codes(puzzle).items()
        if code in puzzle.starters
    }
    return CrosswordAttempt(letters=given, given=frozenset(given))


def enter_letter(
    puzzle: CrosswordPuzzle, attempt: CrosswordAttempt, cell: Cell, text: str
) -> CrosswordAttempt:
    """Anything but a single letter is ignored, as are given cells."""
    letter = to_grid_letter(text)
    if letter is None:
        return attempt
    return _write(attempt, _link_cells(puzzle, attempt, cell), letter)


def erase_letter(
    puzzle: CrosswordPuzzle, attempt: CrosswordAttempt, cell: Cell
) -> CrosswordAttempt:
    return _write(attempt, _link_cells(puzzle, attempt, cell), None)


def to_grid_letter(text: str) -> str | None:
    try:
        return _grid_letter.validate_python(text.upper())
    except ValidationError:
        return None


def _link_cells(
    puzzle: CrosswordPuzzle, attempt: CrosswordAttempt, cell: Cell
) -> frozenset[Cell]:
    """The cells one keystroke writes: in a codeword, all with its code."""
    if cell in attempt.given or cell not in list_cells(puzzle):
        return frozenset()
    codes = map_codes(puzzle)
    if cell not in codes:
        return frozenset({cell})
    return frozenset(
        other for other, code in codes.items() if code == codes[cell]
    )


def _write(
    attempt: CrosswordAttempt, cells: Iterable[Cell], letter: str | None
) -> CrosswordAttempt:
    letters = dict(attempt.letters)
    for cell in cells:
        if letter is None:
            letters.pop(cell, None)
        else:
            letters[cell] = letter
    return replace(attempt, letters=letters)


def read_words(
    puzzle: CrosswordPuzzle, attempt: CrosswordAttempt
) -> dict[ItemId, Answer]:
    """An unfinished word is sent empty: it cannot be right."""
    return {
        entry.item_id: _read_word(entry, attempt.letters)
        for entry in puzzle.entries
    }


def _read_word(entry: PuzzleWord, letters: Mapping[Cell, str]) -> str:
    if not all(cell in letters for cell in entry.cells):
        return ""
    return "".join(letters[cell] for cell in entry.cells)


def has_progress(attempt: CrosswordAttempt) -> bool:
    """Whether the player has written anything; given letters do not
    count."""
    return any(cell not in attempt.given for cell in attempt.letters)


def count_unfinished_words(
    puzzle: CrosswordPuzzle, attempt: CrosswordAttempt
) -> int:
    return sum(
        not all(cell in attempt.letters for cell in entry.cells)
        for entry in puzzle.entries
    )


def read_letter_key(
    puzzle: CrosswordPuzzle, attempt: CrosswordAttempt
) -> dict[Code, str]:
    """A codeword's key as solved so far: every code and its letter, or
    an empty string while the code is unsolved."""
    codes = map_codes(puzzle)
    solved = {codes[cell]: letter for cell, letter in attempt.letters.items()}
    return {code: solved.get(code, "") for code in sorted(set(codes.values()))}


def mark_cells(
    puzzle: CrosswordPuzzle, correct: frozenset[ItemId]
) -> dict[Cell, bool]:
    """True for a cell proven right by at least one correct word through
    it. A right letter in a wrong word is not marked wrong, and a wrong
    word never shows which of its letters are at fault."""
    marks: dict[Cell, bool] = {}
    for entry in puzzle.entries:
        for cell in entry.cells:
            marks[cell] = marks.get(cell, False) or entry.item_id in correct
    return marks


def list_clues(
    puzzle: CrosswordPuzzle, direction: Direction
) -> list[PuzzleWord]:
    return sorted(
        (entry for entry in puzzle.entries if entry.direction == direction),
        key=lambda entry: entry.number or 0,
    )


def find_word(
    puzzle: CrosswordPuzzle, cell: Cell, direction: Direction
) -> PuzzleWord | None:
    return next(
        (
            entry
            for entry in puzzle.entries
            if entry.direction == direction and cell in entry.cells
        ),
        None,
    )


def order_words(puzzle: CrosswordPuzzle) -> list[PuzzleWord]:
    """The order Tab walks the words in: by number, an across word before
    a down word with the same number, as printed crosswords list them. A
    codeword has no numbers, so its words follow the reading order of
    their first cells."""
    return sorted(
        puzzle.entries,
        key=lambda entry: (
            entry.number or 0,
            entry.row,
            entry.column,
            entry.direction != Direction.horizontal,
        ),
    )


def step_word(
    puzzle: CrosswordPuzzle, word: PuzzleWord | None, steps: int
) -> PuzzleWord:
    """The word `steps` after `word` (before it when negative), wrapping
    around the ends. With no word under the cursor, Tab starts at the
    first word and Shift + Tab at the last."""
    words = order_words(puzzle)
    if word is None:
        return words[0] if steps > 0 else words[-1]
    return words[(words.index(word) + steps) % len(words)]


def choose_direction(
    puzzle: CrosswordPuzzle, cell: Cell, preferred: Direction
) -> Direction:
    """Keep writing the way the player was, unless no word goes that way."""
    if find_word(puzzle, cell, preferred) is not None:
        return preferred
    other = (
        Direction.vertical
        if preferred == Direction.horizontal
        else Direction.horizontal
    )
    return other if find_word(puzzle, cell, other) is not None else preferred


def step_in_word(
    puzzle: CrosswordPuzzle, cell: Cell, direction: Direction, distance: int
) -> Cell:
    """The next (or previous) cell of the word, or `cell` at its end."""
    following = step(cell, direction, distance)
    word = find_word(puzzle, cell, direction)
    return following if word is not None and following in word.cells else cell


def move_cursor(
    puzzle: CrosswordPuzzle, cell: Cell, offset: tuple[int, int]
) -> Cell:
    """Arrow keys jump over gaps to the next cell of the puzzle."""
    cells = list_cells(puzzle)
    row, column = cell
    while 0 <= row < puzzle.rows and 0 <= column < puzzle.columns:
        row, column = row + offset[0], column + offset[1]
        if (row, column) in cells:
            return row, column
    return cell
