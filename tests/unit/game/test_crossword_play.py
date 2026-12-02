from typing import Any

import pytest

from word_games.error import InvalidGameContentError
from word_games.game import crossword_play as _crossword_play
from word_games.game.crossword import Direction


pytestmark = pytest.mark.atomic


def test_freeform_puzzle_has_only_the_cells_of_its_words(freeform_puzzle):
    # when
    cells = _crossword_play.list_cells(freeform_puzzle)

    # then
    assert cells == {(0, 0), (0, 1), (0, 2), (1, 0), (2, 0)}


def move_word_out_of_grid(content: dict[str, Any]) -> None:
    content["entries"][0]["column"] = 2


def call_it_a_codeword(content: dict[str, Any]) -> None:
    content["layout"] = "codeword"


def give_a_letter_away(content: dict[str, Any]) -> None:
    content["starters"] = {"1": "C"}


def add_unknown_field(content: dict[str, Any]) -> None:
    content["answer"] = "CAT"


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(move_word_out_of_grid, id="word-out-of-grid"),
        pytest.param(call_it_a_codeword, id="codeword-without-codes"),
        pytest.param(give_a_letter_away, id="given-letter-in-freeform"),
        pytest.param(add_unknown_field, id="unknown-field"),
    ],
)
def test_invalid_public_content_is_refused(freeform_puzzle, change):
    # given
    content = freeform_puzzle.model_dump(mode="json", exclude_none=True)
    change(content)

    # when / then
    with pytest.raises(InvalidGameContentError):
        _crossword_play.load_puzzle(content)


def break_crossing_code(content: dict[str, Any]) -> None:
    content["entries"][1]["codes"][0] = 4


def give_unused_code(content: dict[str, Any]) -> None:
    content["starters"] = {"9": "Z"}


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(break_crossing_code, id="crossing-codes-disagree"),
        pytest.param(give_unused_code, id="given-code-not-in-grid"),
    ],
)
def test_invalid_codeword_is_refused(codeword_puzzle, change):
    # given
    content = codeword_puzzle.model_dump(mode="json", exclude_none=True)
    change(content)

    # when / then
    with pytest.raises(InvalidGameContentError):
        _crossword_play.load_puzzle(content)


def test_codeword_starts_with_given_letters(codeword_puzzle):
    # when
    attempt = _crossword_play.start_attempt(codeword_puzzle)

    # then
    assert (attempt.letters, attempt.given) == ({(0, 1): "A"}, {(0, 1)})


@pytest.mark.parametrize(
    ("cell", "text", "expected"),
    [
        pytest.param((0, 1), "a", {(0, 1): "A"}, id="lower-case-raised"),
        pytest.param((0, 1), "1", {}, id="digit-ignored"),
        pytest.param((0, 1), "ab", {}, id="two-letters-ignored"),
        pytest.param((3, 3), "a", {}, id="outside-the-words"),
    ],
)
def test_enter_letter_writes_single_letters_in_word_cells(
    freeform_puzzle, cell, text, expected
):
    # given
    attempt = _crossword_play.start_attempt(freeform_puzzle)

    # when
    attempt = _crossword_play.enter_letter(freeform_puzzle, attempt, cell, text)

    # then
    assert attempt.letters == expected


def test_codeword_letter_fills_every_cell_with_its_code(codeword_puzzle):
    # given
    attempt = _crossword_play.start_attempt(codeword_puzzle)

    # when
    attempt = _crossword_play.enter_letter(
        codeword_puzzle, attempt, (0, 0), "t"
    )

    # then
    assert attempt.letters == {(0, 0): "T", (0, 1): "A", (0, 2): "T"}


def test_codeword_erase_clears_every_cell_with_its_code(codeword_puzzle):
    # given
    attempt = _crossword_play.enter_letter(
        codeword_puzzle,
        _crossword_play.start_attempt(codeword_puzzle),
        (0, 2),
        "T",
    )

    # when
    attempt = _crossword_play.erase_letter(codeword_puzzle, attempt, (0, 0))

    # then
    assert attempt.letters == {(0, 1): "A"}


def test_given_letter_cannot_be_changed(codeword_puzzle):
    # given
    attempt = _crossword_play.start_attempt(codeword_puzzle)

    # when
    changed = _crossword_play.enter_letter(
        codeword_puzzle, attempt, (0, 1), "E"
    )
    erased = _crossword_play.erase_letter(codeword_puzzle, attempt, (0, 1))

    # then
    assert (changed, erased) == (attempt, attempt)


def test_read_words_sends_unfinished_words_empty(freeform_puzzle):
    # given
    attempt = _crossword_play.start_attempt(freeform_puzzle)
    for cell, letter in (((0, 0), "C"), ((0, 1), "A"), ((0, 2), "T")):
        attempt = _crossword_play.enter_letter(
            freeform_puzzle, attempt, cell, letter
        )

    # when
    words = _crossword_play.read_words(freeform_puzzle, attempt)

    # then
    assert words == {"cat": "CAT", "cow": ""}


@pytest.mark.parametrize(
    ("correct", "expected"),
    [
        pytest.param(
            frozenset({"cat"}),
            {
                (0, 0): True,
                (0, 1): True,
                (0, 2): True,
                (1, 0): False,
                (2, 0): False,
            },
            id="shared-cell-right-when-one-word-is",
        ),
        pytest.param(
            frozenset(),
            dict.fromkeys([(0, 0), (0, 1), (0, 2), (1, 0), (2, 0)], False),
            id="all-wrong",
        ),
        pytest.param(
            frozenset({"cat", "cow"}),
            dict.fromkeys([(0, 0), (0, 1), (0, 2), (1, 0), (2, 0)], True),
            id="all-right",
        ),
    ],
)
def test_mark_cells_reveals_only_which_words_are_right(
    freeform_puzzle, correct, expected
):
    # when
    marks = _crossword_play.mark_cells(freeform_puzzle, correct)

    # then
    assert marks == expected


def test_letter_key_shows_solved_codes(codeword_puzzle):
    # given
    attempt = _crossword_play.enter_letter(
        codeword_puzzle,
        _crossword_play.start_attempt(codeword_puzzle),
        (2, 0),
        "W",
    )

    # when
    key = _crossword_play.read_letter_key(codeword_puzzle, attempt)

    # then
    assert key == {1: "", 2: "A", 3: "", 4: "W"}


@pytest.mark.parametrize(
    ("cell", "preferred", "expected"),
    [
        pytest.param((0, 0), Direction.vertical, Direction.vertical, id="keep"),
        pytest.param(
            (0, 1), Direction.vertical, Direction.horizontal, id="only-across"
        ),
        pytest.param(
            (2, 0), Direction.horizontal, Direction.vertical, id="only-down"
        ),
    ],
)
def test_choose_direction_follows_the_word_under_the_cursor(
    freeform_puzzle, cell, preferred, expected
):
    # when
    direction = _crossword_play.choose_direction(
        freeform_puzzle, cell, preferred
    )

    # then
    assert direction == expected


@pytest.mark.parametrize(
    ("cell", "distance", "expected"),
    [
        pytest.param((0, 1), 1, (0, 2), id="next"),
        pytest.param((0, 2), 1, (0, 2), id="stays-at-the-end"),
        pytest.param((0, 0), -1, (0, 0), id="stays-at-the-start"),
    ],
)
def test_step_in_word_stays_within_the_word(
    freeform_puzzle, cell, distance, expected
):
    # when
    following = _crossword_play.step_in_word(
        freeform_puzzle, cell, Direction.horizontal, distance
    )

    # then
    assert following == expected


@pytest.mark.parametrize(
    ("cell", "offset", "expected"),
    [
        pytest.param((0, 0), (1, 0), (1, 0), id="next-cell"),
        pytest.param((0, 2), (1, 0), (0, 2), id="no-cell-that-way"),
        pytest.param((2, 0), (-1, 0), (1, 0), id="back-up"),
    ],
)
def test_move_cursor_goes_only_to_word_cells(
    freeform_puzzle, cell, offset, expected
):
    # when
    moved = _crossword_play.move_cursor(freeform_puzzle, cell, offset)

    # then
    assert moved == expected


def test_clues_are_listed_by_number(freeform_puzzle):
    # when
    clues = _crossword_play.list_clues(freeform_puzzle, Direction.vertical)

    # then
    assert [entry.item_id for entry in clues] == ["cow"]


def test_cell_maps_are_computed_once_per_puzzle(codeword_puzzle):
    # when
    first = (
        _crossword_play.list_cells(codeword_puzzle),
        _crossword_play.map_codes(codeword_puzzle),
    )
    second = (
        _crossword_play.list_cells(codeword_puzzle),
        _crossword_play.map_codes(codeword_puzzle),
    )

    # then
    assert (first[0] is second[0], first[1] is second[1]) == (True, True)


@pytest.mark.parametrize(
    ("puzzle_name", "expected"),
    [
        pytest.param("freeform_puzzle", ["cat", "cow"], id="by-number"),
        pytest.param("codeword_puzzle", ["tat", "tow"], id="codeword-reading"),
    ],
)
def test_words_are_ordered_by_number_then_across_first(
    request, puzzle_name, expected
):
    # given
    puzzle = request.getfixturevalue(puzzle_name)

    # when
    words = _crossword_play.order_words(puzzle)

    # then
    assert [word.item_id for word in words] == expected


@pytest.mark.parametrize(
    ("current", "steps", "expected"),
    [
        pytest.param(None, 1, "cat", id="tab-starts-at-first"),
        pytest.param(None, -1, "cow", id="shift-tab-starts-at-last"),
        pytest.param("cat", 1, "cow", id="next"),
        pytest.param("cow", -1, "cat", id="previous"),
        pytest.param("cow", 1, "cat", id="wraps-past-the-last"),
        pytest.param("cat", -1, "cow", id="wraps-before-the-first"),
    ],
)
def test_step_word_walks_the_words_in_order(
    freeform_puzzle, current, steps, expected
):
    # given
    words = {word.item_id: word for word in freeform_puzzle.entries}

    # when
    word = _crossword_play.step_word(freeform_puzzle, words.get(current), steps)

    # then
    assert word.item_id == expected


@pytest.mark.parametrize(
    ("puzzle_name", "writes", "expected"),
    [
        pytest.param("codeword_puzzle", [], False, id="given-letters-only"),
        pytest.param("codeword_puzzle", [((2, 0), "W")], True, id="written"),
        pytest.param("freeform_puzzle", [], False, id="empty"),
    ],
)
def test_has_progress_counts_only_written_letters(
    request, puzzle_name, writes, expected
):
    # given
    puzzle = request.getfixturevalue(puzzle_name)
    attempt = _crossword_play.start_attempt(puzzle)
    for cell, letter in writes:
        attempt = _crossword_play.enter_letter(puzzle, attempt, cell, letter)

    # when
    progress = _crossword_play.has_progress(attempt)

    # then
    assert progress == expected


@pytest.mark.parametrize(
    ("writes", "expected"),
    [
        pytest.param([], 2, id="nothing-written"),
        pytest.param(
            [((0, 0), "C"), ((0, 1), "A"), ((0, 2), "T")], 1, id="one-done"
        ),
    ],
)
def test_count_unfinished_words(freeform_puzzle, writes, expected):
    # given
    attempt = _crossword_play.start_attempt(freeform_puzzle)
    for cell, letter in writes:
        attempt = _crossword_play.enter_letter(
            freeform_puzzle, attempt, cell, letter
        )

    # when
    unfinished = _crossword_play.count_unfinished_words(
        freeform_puzzle, attempt
    )

    # then
    assert unfinished == expected
