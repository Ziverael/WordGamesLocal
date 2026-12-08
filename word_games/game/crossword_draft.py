"""Editing rules for a crossword a teacher is writing.

A draft is the letters on the grid plus the order and clues of its words.
Words are not stored: any run of two or more neighbouring letters across
or down is a word, so they are found again after every edit. A word is
identified by its start cell and direction; when an edit changes a word,
its number and clue move to the word that replaces it.

Every edit returns a new draft or raises `CrosswordEditError` with a
message for the teacher; the draft passed in is never changed.

Numbering depends on the layout. In a freeform crossword each word has its
own number and the teacher can reorder them. Blocked grids and codewords
are numbered like a printed crossword: start cells in reading order, and an
across and a down word starting in the same cell share the number. Their
empty cells are the black blocks, which printed grids usually keep
symmetric under a half turn; that is only a warning, not a save rule.

A codeword has no clues. Instead the draft keeps its letter key (see
`word_games.game.codeword`) and the letters given to the student; both
follow every edit, so a letter that leaves the grid leaves the key too.

This module contains Lexical objects representing crosswords entries
and logic for searching for answers, validation, cursor manipulation,
editing, and saving draft crossword.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Final, NamedTuple

from word_games.error import CrosswordEditError
from word_games.game.codeword import CodeKey, Letter, deal_codes, keep_codes
from word_games.game.crossword import (
    DEFAULT_GRID_SIDE,
    MAX_GRID_SIDE,
    MIN_GRID_SIDE,
    Cell,
    Crossword,
    CrosswordEntry,
    CrosswordLayout,
    Direction,
    number_start_cells,
    numbers_follow_grid,
    step,
)
from word_games.i18n import gettext as _
from word_games.i18n import gettext_noop as N_


DIRECTIONS: Final[tuple[Direction, ...]] = (
    Direction.horizontal,
    Direction.vertical,
)
MIN_WORD_LENGTH: Final = 2
MAX_GIVEN_SHARE: Final = 0.3
# Untranslated; translated where shown.
DIRECTION_NAMES: Final = {
    Direction.horizontal: N_("Across"),
    Direction.vertical: N_("Down"),
}

type WordKey = tuple[Cell, Direction]
type Letters = Mapping[Cell, str]


class GridSize(NamedTuple):
    rows: int
    columns: int

    def contains(self, cell: Cell) -> bool:
        row, column = cell
        return 0 <= row < self.rows and 0 <= column < self.columns


class Word(NamedTuple):
    direction: Direction
    cells: tuple[Cell, ...]
    text: str

    @property
    def key(self) -> WordKey:
        return self.cells[0], self.direction


DEFAULT_GRID_SIZE: Final = GridSize(DEFAULT_GRID_SIDE, DEFAULT_GRID_SIDE)


class DraftEntry(NamedTuple):
    number: int
    word: Word
    clue: str


@dataclass(frozen=True)
class CrosswordDraft:
    size: GridSize = DEFAULT_GRID_SIZE
    layout: CrosswordLayout = CrosswordLayout.freeform
    letters: Letters = field(default_factory=dict)
    order: tuple[WordKey, ...] = ()
    clues: Mapping[WordKey, str] = field(default_factory=dict)
    codes: CodeKey = field(default_factory=dict)
    starters: frozenset[Letter] = frozenset()


def find_words(letters: Letters) -> tuple[Word, ...]:
    words: list[Word] = []
    for direction in DIRECTIONS:
        for cell in letters:
            if step(cell, direction, -1) in letters:
                continue
            word = _read_word(letters, cell, direction)
            if len(word.cells) >= MIN_WORD_LENGTH:
                words.append(word)
    return tuple(sorted(words, key=lambda word: word.key))


def _read_word(letters: Letters, start: Cell, direction: Direction) -> Word:
    cells = [start]
    while (following := step(cells[-1], direction)) in letters:
        cells.append(following)
    return Word(direction, tuple(cells), "".join(letters[c] for c in cells))


def find_lone_letters(letters: Letters) -> frozenset[Cell]:
    in_words = {cell for word in find_words(letters) for cell in word.cells}
    return frozenset(letters.keys() - in_words)


def uses_grid_numbering(draft: CrosswordDraft) -> bool:
    return numbers_follow_grid(draft.layout)


def uses_codes(draft: CrosswordDraft) -> bool:
    return draft.layout is CrosswordLayout.codeword


def number_words(draft: CrosswordDraft) -> tuple[DraftEntry, ...]:
    return (
        _number_in_reading_order(draft)
        if uses_grid_numbering(draft)
        else _number_in_teacher_order(draft)
    )


def _number_in_teacher_order(draft: CrosswordDraft) -> tuple[DraftEntry, ...]:
    words = {word.key: word for word in find_words(draft.letters)}
    return tuple(
        DraftEntry(number, words[key], draft.clues.get(key, ""))
        for number, key in enumerate(draft.order, start=1)
    )


def _number_in_reading_order(draft: CrosswordDraft) -> tuple[DraftEntry, ...]:
    """Across words first, then down words, each in number order."""
    words = find_words(draft.letters)
    numbers = number_start_cells(word.cells[0] for word in words)
    entries = (
        DraftEntry(numbers[word.cells[0]], word, draft.clues.get(word.key, ""))
        for word in words
    )
    return tuple(
        sorted(entries, key=lambda entry: (entry.word.direction, entry.number))
    )


def describe_entry(draft: CrosswordDraft, entry: DraftEntry) -> str:
    if uses_grid_numbering(draft):
        return _("{number} {direction}").format(
            number=entry.number,
            direction=_(DIRECTION_NAMES[entry.word.direction]),
        )
    return _("word {number}").format(number=entry.number)


def next_cell(size: GridSize, cell: Cell, direction: Direction) -> Cell:
    following = step(cell, direction)
    return following if size.contains(following) else cell


def writing_path(
    size: GridSize, cell: Cell, direction: Direction
) -> tuple[Cell, ...]:
    """The cells from `cell` to the edge of the grid in `direction`."""
    path = [cell]
    while size.contains(following := step(path[-1], direction)):
        path.append(following)
    return tuple(path)


def place_letter(
    draft: CrosswordDraft, cell: Cell, letter: str
) -> CrosswordDraft:
    if not draft.size.contains(cell):
        msg = _("That cell is outside the grid.")
        raise CrosswordEditError(msg)
    if len(letter) != 1 or not letter.isalpha():
        msg = _("Only letters can be written in the grid.")
        raise CrosswordEditError(msg)
    upper = letter.upper()
    return _replace_letters(
        draft, {**draft.letters, cell: upper if len(upper) == 1 else letter}
    )


def delete_letters(
    draft: CrosswordDraft, cells: Iterable[Cell]
) -> CrosswordDraft:
    targets = frozenset(cells) & draft.letters.keys()
    if not targets:
        return draft
    words = find_words(draft.letters)
    for word in words:
        _raise_if_not_removable(word, targets, words)
    remaining = {
        cell: letter
        for cell, letter in draft.letters.items()
        if cell not in targets
    }
    if find_lone_letters(remaining) - find_lone_letters(draft.letters):
        msg = _(
            "That would leave a single letter, and a word needs at least two."
            " Select the whole word to remove it."
        )
        raise CrosswordEditError(msg)
    return _replace_letters(draft, remaining)


def delete_at_cursor(
    draft: CrosswordDraft, cell: Cell, direction: Direction
) -> tuple[CrosswordDraft, Cell]:
    """Backspace: removes the letter under the cursor, or else the one
    before it, and moves the cursor back onto the removed letter.
    """
    if cell in draft.letters:
        return delete_letters(draft, [cell]), cell
    previous = step(cell, direction, -1)
    if previous not in draft.letters:
        return draft, cell
    return delete_letters(draft, [previous]), previous


def _raise_if_not_removable(
    word: Word, targets: frozenset[Cell], words: tuple[Word, ...]
) -> None:
    """Letters may go from the end of a word, or the whole word may go;
    letters it shares with crossing words then stay with those words.
    """
    hit = targets.intersection(word.cells)
    if (
        not hit
        or _is_word_suffix(hit, word)
        or _is_word_covered_beside_shared_cells(hit, word, words)
    ):
        return
    msg = _(
        "Letters can only be removed from the end of a word ({word})."
    ).format(word=word.text)
    raise CrosswordEditError(msg)


def _is_word_suffix(cells: frozenset[Cell], word: Word) -> bool:
    return bool(cells) and cells == set(word.cells[-len(cells) :])


def _is_word_covered_beside_shared_cells(
    cells: frozenset[Cell], word: Word, all_words: tuple[Word, ...]
) -> bool:
    crossing = {
        cell
        for other in all_words
        if other.direction != word.direction
        for cell in other.cells
    }
    lasting_word_cells = set(word.cells) - cells
    return lasting_word_cells <= crossing


def ensure_can_stop_writing(draft: CrosswordDraft) -> None:
    if find_lone_letters(draft.letters):
        msg = _(
            "A word needs at least two letters."
            " Add a letter or delete the single one."
        )
        raise CrosswordEditError(msg)


def renumber(
    draft: CrosswordDraft, key: WordKey, number: int
) -> CrosswordDraft:
    if uses_grid_numbering(draft):
        msg = _("In this crossword the numbers follow the grid.")
        raise CrosswordEditError(msg)
    if not 1 <= number <= len(draft.order):
        msg = _("Word numbers go from 1 to {last}.").format(
            last=len(draft.order)
        )
        raise CrosswordEditError(msg)
    others = [other for other in draft.order if other != key]
    others.insert(number - 1, key)
    return replace(draft, order=tuple(others))


def set_clue(draft: CrosswordDraft, key: WordKey, clue: str) -> CrosswordDraft:
    return replace(draft, clues={**draft.clues, key: clue})


def set_layout(
    draft: CrosswordDraft, layout: CrosswordLayout
) -> CrosswordDraft:
    return _refresh_letter_key(replace(draft, layout=layout))


def toggle_starter(draft: CrosswordDraft, letter: Letter) -> CrosswordDraft:
    if letter not in draft.codes:
        msg = _("That letter is not in the grid.")
        raise CrosswordEditError(msg)
    return replace(draft, starters=draft.starters ^ {letter})


def shuffle_codes(draft: CrosswordDraft) -> CrosswordDraft:
    return replace(draft, codes=deal_codes(draft.codes))


def _refresh_letter_key(draft: CrosswordDraft) -> CrosswordDraft:
    if not uses_codes(draft):
        return replace(draft, codes={}, starters=frozenset())
    letters = set(draft.letters.values())
    return replace(
        draft,
        codes=keep_codes(draft.codes, letters),
        starters=draft.starters & letters,
    )


def resize(draft: CrosswordDraft, size: GridSize) -> CrosswordDraft:
    if not all(MIN_GRID_SIDE <= side <= MAX_GRID_SIDE for side in size):
        msg = _(
            "The grid can be from {smallest} to {largest} cells on each side."
        ).format(smallest=MIN_GRID_SIDE, largest=MAX_GRID_SIDE)
        raise CrosswordEditError(msg)
    if not all(size.contains(cell) for cell in draft.letters):
        msg = _("Some letters would fall outside the smaller grid.")
        raise CrosswordEditError(msg)
    return replace(draft, size=size)


def _replace_letters(draft: CrosswordDraft, letters: Letters) -> CrosswordDraft:
    """Carries numbers and clues over to the words after an edit.

    A new word inherits from the old word in the same direction that it
    overlaps. If it overlaps several (two words joined), it takes the lowest
    number and their clues joined in number order, so no clue is lost and
    the teacher edits the result. Words that are new get the next numbers,
    in reading order.
    """
    old_words = find_words(draft.letters)
    inherited_clues: dict[WordKey, str] = {}
    rank = {key: index for index, key in enumerate(draft.order)}
    successors: dict[WordKey, WordKey] = {}
    newcomers: list[WordKey] = []
    for new in find_words(letters):
        predecessors = sorted(
            (
                old.key
                for old in old_words
                if old.direction == new.direction
                and old.key not in successors
                and set(old.cells).intersection(new.cells)
            ),
            key=rank.__getitem__,
        )
        if predecessors:
            heir = predecessors[0]
            successors[heir] = new.key
            inherited_clues[new.key] = _merge_clues(draft.clues, predecessors)
        else:
            newcomers.append(new.key)
    return _refresh_letter_key(
        replace(
            draft,
            letters=letters,
            order=tuple(
                successors[key] for key in draft.order if key in successors
            )
            + tuple(newcomers),
            clues=inherited_clues,
        )
    )


def _merge_clues(clues: Mapping[WordKey, str], keys: Iterable[WordKey]) -> str:
    return " / ".join(
        clue for key in keys if (clue := clues.get(key, "")).strip()
    )


def collect_warnings(draft: CrosswordDraft) -> tuple[str, ...]:
    """Things worth telling the teacher that do not stop a save.

    A codeword with `MAX_GIVEN_SHARE` or more of its letters given at the
    start nearly solves itself.
    """
    warnings: list[str] = []
    if uses_grid_numbering(draft) and not _has_symmetric_blocks(draft):
        warnings.append(
            _(
                "The black blocks are not symmetric;"
                " printed crosswords usually are."
            )
        )
    if (
        uses_codes(draft)
        and (share := _compute_given_share(draft)) >= MAX_GIVEN_SHARE
    ):
        warnings.append(
            _(
                "{share:.0%} of the letters are given at the start,"
                " which makes the codeword easy to solve."
            ).format(share=share)
        )
    return tuple(warnings)


def _has_symmetric_blocks(draft: CrosswordDraft) -> bool:
    """A half turn maps every letter cell onto a letter cell, so the
    blocks (all other cells) map onto blocks too."""
    rows, columns = draft.size
    return all(
        (rows - 1 - row, columns - 1 - column) in draft.letters
        for row, column in draft.letters
    )


def _compute_given_share(draft: CrosswordDraft) -> float:
    """Given letters among the distinct letters of the key, from 0 to 1.

    Counted per letter, not per cell: giving T reveals every T at once.
    """
    if not draft.codes:
        return 0.0
    return len(draft.starters) / len(draft.codes)


def build_crossword(draft: CrosswordDraft) -> Crossword:
    ensure_can_stop_writing(draft)
    numbered = number_words(draft)
    if not numbered:
        msg = _("Write at least one word before saving.")
        raise CrosswordEditError(msg)
    if uses_codes(draft):
        _raise_if_no_starters(draft)
    else:
        _raise_if_clues_missing(draft, numbered)
    return Crossword(
        layout=draft.layout,
        rows=draft.size.rows,
        columns=draft.size.columns,
        entries=[_build_entry(item) for item in numbered],
        codes=dict(draft.codes),
        starters=sorted(draft.starters),
    )


def reopen_crossword(crossword: Crossword) -> CrosswordDraft:
    """The draft `build_crossword` made the crossword from."""
    entries = sorted(
        crossword.entries, key=lambda entry: (entry.number, entry.direction)
    )
    keys = [((entry.row, entry.column), entry.direction) for entry in entries]
    return CrosswordDraft(
        size=GridSize(crossword.rows, crossword.columns),
        layout=crossword.layout,
        letters={
            cell: letter
            for entry in entries
            for cell, letter in entry.iter_cells()
        },
        order=tuple(keys),
        clues={
            key: entry.clue for key, entry in zip(keys, entries, strict=True)
        },
        codes=dict(crossword.codes),
        starters=frozenset(crossword.starters),
    )


def _raise_if_clues_missing(
    draft: CrosswordDraft, numbered: Iterable[DraftEntry]
) -> None:
    if missing := [
        describe_entry(draft, item)
        for item in numbered
        if not item.clue.strip()
    ]:
        msg = _("Add a clue for {words}.").format(words=", ".join(missing))
        raise CrosswordEditError(msg)


def _raise_if_no_starters(draft: CrosswordDraft) -> None:
    if not draft.starters:
        msg = _(
            "Give the student at least one letter:"
            " mark it as given in the letter key."
        )
        raise CrosswordEditError(msg)


def _build_entry(item: DraftEntry) -> CrosswordEntry:
    (row, column), direction = item.word.key
    return CrosswordEntry(
        item_id=f"{item.word.direction}-{item.number}",
        number=item.number,
        clue=item.clue.strip(),
        answer=item.word.text,
        row=row,
        column=column,
        direction=direction,
    )
