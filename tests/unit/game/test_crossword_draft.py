import pytest

from word_games.error import CrosswordEditError
from word_games.game import crossword_draft as _draft
from word_games.game.crossword import CrosswordLayout, step
from word_games.game.crossword_draft import (
    CrosswordDraft,
    Direction,
    Word,
)
from word_games.game.grid import Cell, GridSize


pytestmark = pytest.mark.atomic


def write(
    draft: CrosswordDraft, start: tuple[int, int], direction, text: str
) -> CrosswordDraft:
    for distance, letter in enumerate(text):
        draft = _draft.place_letter(
            draft, step(start, direction, distance), letter
        )
    return draft


def numbered(draft: CrosswordDraft) -> list[tuple[int, str, str]]:
    return [
        (item.number, item.word.text, item.clue)
        for item in _draft.number_words(draft)
    ]


@pytest.fixture
def cat() -> CrosswordDraft:
    return write(CrosswordDraft(), (0, 0), Direction.horizontal, "CAT")


@pytest.fixture
def crossing(cat) -> CrosswordDraft:
    """CAT across, AXE down from its A."""
    return write(cat, (1, 1), Direction.vertical, "XE")


def test_neighbouring_letters_form_words_across_and_down(crossing):
    # when
    words = _draft.find_words(crossing.letters)

    # then
    assert [(word.direction, word.text) for word in words] == [
        (Direction.horizontal, "CAT"),
        (Direction.vertical, "AXE"),
    ]


def test_a_single_letter_is_not_a_word():
    # given
    draft = write(CrosswordDraft(), (2, 2), Direction.horizontal, "Q")

    # when
    lone = _draft.find_lone_letters(draft.letters)

    # then
    assert (_draft.find_words(draft.letters), lone) == ((), {(2, 2)})


def test_letters_are_stored_in_upper_case():
    # when
    draft = write(CrosswordDraft(), (0, 0), Direction.horizontal, "żab")

    # then
    assert numbered(draft) == [(1, "ŻAB", "")]


@pytest.mark.parametrize(
    "letter",
    [
        pytest.param("1", id="digit"),
        pytest.param("-", id="punctuation"),
        pytest.param("ab", id="two-letters"),
    ],
)
def test_only_single_letters_can_be_written(letter):
    # when
    with pytest.raises(CrosswordEditError) as error:
        _draft.place_letter(CrosswordDraft(), (0, 0), letter)

    # then
    assert error.match("Only letters")


def test_extending_a_word_keeps_its_number_and_clue(cat):
    # given
    draft = _draft.set_clue(cat, ((0, 0), Direction.horizontal), "Pet")

    # when
    extended = write(draft, (0, 3), Direction.horizontal, "S")

    # then
    assert numbered(extended) == [(1, "CATS", "Pet")]


def test_extending_a_word_backwards_keeps_its_clue(cat):
    # given
    draft = _draft.set_clue(cat, ((0, 0), Direction.horizontal), "Pet")
    draft = write(draft, (0, 4), Direction.horizontal, "SH")

    # when
    joined = write(draft, (0, 3), Direction.horizontal, "X")

    # then
    assert numbered(joined) == [(1, "CATXSH", "Pet")]


def test_joining_two_words_keeps_the_lower_number_and_both_clues(cat):
    # given
    draft = write(cat, (0, 4), Direction.horizontal, "DOG")
    draft = _draft.set_clue(draft, ((0, 0), Direction.horizontal), "Pet")
    draft = _draft.set_clue(draft, ((0, 4), Direction.horizontal), "Barks")
    draft = _draft.renumber(draft, ((0, 4), Direction.horizontal), 1)

    # when
    joined = write(draft, (0, 3), Direction.horizontal, "S")

    # then
    assert numbered(joined) == [(1, "CATSDOG", "Barks / Pet")]


def test_new_words_get_the_next_number(cat):
    # when
    draft = write(cat, (2, 0), Direction.horizontal, "DOG")

    # then
    assert numbered(draft) == [(1, "CAT", ""), (2, "DOG", "")]


def test_last_letter_of_a_word_can_be_deleted(cat):
    # given
    draft = write(cat, (0, 3), Direction.horizontal, "S")

    # when
    shorter = _draft.delete_letters(draft, [(0, 3)])

    # then
    assert numbered(shorter) == [(1, "CAT", "")]


@pytest.mark.parametrize(
    "cell",
    [
        pytest.param((0, 1), id="middle"),
        pytest.param((0, 0), id="first"),
    ],
)
def test_letters_inside_a_word_cannot_be_deleted(cat, cell):
    # when
    with pytest.raises(CrosswordEditError) as error:
        _draft.delete_letters(cat, [cell])

    # then
    assert error.match("end of a word")


def test_deleting_down_to_a_single_letter_is_refused():
    # given
    draft = write(CrosswordDraft(), (0, 0), Direction.horizontal, "AT")

    # when
    with pytest.raises(CrosswordEditError) as error:
        _draft.delete_letters(draft, [(0, 1)])

    # then
    assert error.match("single letter")


def test_selecting_a_whole_word_deletes_it(cat):
    # when
    empty = _draft.delete_letters(cat, [(0, 0), (0, 1), (0, 2)])

    # then
    assert (dict(empty.letters), empty.order) == ({}, ())


def test_deleting_a_word_keeps_letters_shared_with_crossing_words(crossing):
    # when
    draft = _draft.delete_letters(crossing, [(0, 0), (0, 2)])

    # then
    assert numbered(draft) == [(1, "AXE", "")]


def test_a_crossing_letter_inside_another_word_cannot_be_deleted(crossing):
    # when
    with pytest.raises(CrosswordEditError) as error:
        _draft.delete_letters(crossing, [(0, 1), (0, 2)])

    # then
    assert error.match("AXE")


def test_writing_cannot_stop_on_a_single_letter():
    # given
    draft = write(CrosswordDraft(), (3, 3), Direction.vertical, "Q")

    # when
    with pytest.raises(CrosswordEditError) as error:
        _draft.ensure_can_stop_writing(draft)

    # then
    assert error.match("at least two letters")


@pytest.mark.parametrize(
    ("cursor", "expected_cursor", "expected_text"),
    [
        pytest.param((0, 2), (0, 2), "CA", id="on-a-letter"),
        pytest.param((0, 3), (0, 2), "CA", id="after-the-word"),
    ],
)
def test_backspace_deletes_under_or_before_the_cursor(
    cat, cursor, expected_cursor, expected_text
):
    # when
    draft, moved_to = _draft.delete_at_cursor(cat, cursor, Direction.horizontal)

    # then
    assert (moved_to, numbered(draft)[0][1]) == (expected_cursor, expected_text)


def test_renumbering_moves_a_word_in_the_order(cat):
    # given
    draft = write(cat, (2, 0), Direction.horizontal, "DOG")
    draft = write(draft, (4, 0), Direction.horizontal, "EMU")

    # when
    renumbered = _draft.renumber(draft, ((4, 0), Direction.horizontal), 1)

    # then
    assert [text for _, text, _ in numbered(renumbered)] == [
        "EMU",
        "CAT",
        "DOG",
    ]


@pytest.mark.parametrize("number", [0, 2])
def test_renumbering_outside_the_word_count_is_refused(cat, number):
    # when
    with pytest.raises(CrosswordEditError) as error:
        _draft.renumber(cat, ((0, 0), Direction.horizontal), number)

    # then
    assert error.match("from 1 to 1")


@pytest.mark.parametrize(
    ("size", "message"),
    [
        pytest.param(GridSize(2, 2), "outside", id="cuts-off-letters"),
        pytest.param(GridSize(65, 10), "from 2 to 64", id="too-big"),
        pytest.param(GridSize(1, 10), "from 2 to 64", id="too-small"),
    ],
)
def test_resizing_is_refused_when_invalid(cat, size, message):
    # when
    with pytest.raises(CrosswordEditError) as error:
        _draft.resize(cat, size)

    # then
    assert error.match(message)


def test_cursor_stays_at_the_edge_of_the_grid():
    # when
    cell = _draft.next_cell(GridSize(5, 5), (0, 4), Direction.horizontal)

    # then
    assert cell == (0, 4)


def test_writing_path_runs_to_the_edge():
    # when
    path = _draft.writing_path(GridSize(4, 4), (1, 1), Direction.vertical)

    # then
    assert path == ((1, 1), (2, 1), (3, 1))


def test_saving_needs_at_least_one_word():
    # when
    with pytest.raises(CrosswordEditError) as error:
        _draft.build_crossword(CrosswordDraft())

    # then
    assert error.match("at least one word")


def test_saving_needs_a_clue_for_every_word(cat):
    # given
    draft = write(cat, (2, 0), Direction.horizontal, "DOG")
    draft = _draft.set_clue(draft, ((0, 0), Direction.horizontal), "Pet")

    # when
    with pytest.raises(CrosswordEditError) as error:
        _draft.build_crossword(draft)

    # then
    assert error.match("clue for word 2")


def test_saved_crossword_has_one_entry_per_numbered_word(crossing):
    # given
    draft = _draft.set_clue(crossing, ((0, 0), Direction.horizontal), "Pet")
    draft = _draft.set_clue(draft, ((0, 1), Direction.vertical), " Chops wood ")

    # when
    crossword = _draft.build_crossword(draft)

    # then
    assert [
        (e.number, e.answer, e.clue, e.row, e.column, e.direction)
        for e in crossword.entries
    ] == [
        (1, "CAT", "Pet", 0, 0, Direction.horizontal),
        (2, "AXE", "Chops wood", 0, 1, Direction.vertical),
    ]


@pytest.mark.parametrize(
    ("cells", "word", "expected"),
    [
        pytest.param(
            {},
            Word(
                direction=Direction.horizontal,
                cells=((1, 1), (1, 2), (1, 3)),
                text="cat",
            ),
            False,
            id="empty-cells",
        ),
        pytest.param(
            {(1, 2), (1, 3)},
            Word(
                direction=Direction.horizontal,
                cells=((1, 1), (1, 2), (1, 3)),
                text="cat",
            ),
            True,
            id="suffix",
        ),
        pytest.param(
            {(1, 3)},
            Word(
                direction=Direction.horizontal,
                cells=((1, 1), (1, 2), (1, 3)),
                text="cat",
            ),
            True,
            id="suffix-single",
        ),
        pytest.param(
            {(1, 2)},
            Word(
                direction=Direction.horizontal,
                cells=((1, 1), (1, 2), (1, 3)),
                text="cat",
            ),
            False,
            id="midlle",
        ),
        pytest.param(
            {(1, 1)},
            Word(
                direction=Direction.horizontal,
                cells=((1, 1), (1, 2), (1, 3)),
                text="cat",
            ),
            False,
            id="start",
        ),
        pytest.param(
            {(0, 0)},
            Word(
                direction=Direction.horizontal,
                cells=((1, 1), (1, 2), (1, 3)),
                text="cat",
            ),
            False,
            id="out",
        ),
        pytest.param(
            {(2, 1), (3, 1)},
            Word(
                direction=Direction.vertical,
                cells=((1, 1), (2, 1), (3, 1)),
                text="cat",
            ),
            True,
            id="v-suffix",
        ),
        pytest.param(
            {(3, 1)},
            Word(
                direction=Direction.vertical,
                cells=((1, 1), (2, 1), (3, 1)),
                text="cat",
            ),
            True,
            id="v-suffix-single",
        ),
        pytest.param(
            {(2, 1)},
            Word(
                direction=Direction.vertical,
                cells=((1, 1), (2, 1), (3, 1)),
                text="cat",
            ),
            False,
            id="v-midlle",
        ),
        pytest.param(
            {(1, 1)},
            Word(
                direction=Direction.vertical,
                cells=((1, 1), (2, 1), (3, 1)),
                text="cat",
            ),
            False,
            id="v-start",
        ),
    ],
)
def test_is_word_suffix__valid(
    cells: frozenset[Cell], word: _draft.Word, expected: bool
):
    # when
    results = _draft._is_word_suffix(cells, word)

    # then
    assert results == expected


def test_resize_that_fits_keeps_words_numbers_and_clues(crossing):
    # given
    draft = _draft.set_clue(crossing, ((0, 1), Direction.vertical), "Chops")

    # when
    resized = _draft.resize(draft, GridSize(3, 3))

    # then
    assert (resized.size, numbered(resized)) == (
        GridSize(3, 3),
        [(1, "CAT", ""), (2, "AXE", "Chops")],
    )


def test_resize_that_does_not_fit_is_refused(crossing):
    # when
    with pytest.raises(CrosswordEditError) as error:
        _draft.resize(crossing, GridSize(2, 2))

    # then
    assert error.match("outside the smaller grid")


@pytest.fixture
def blocked_square() -> CrosswordDraft:
    """CAT and WET across, COW and TOT down; the centre cell is a block."""
    draft = _draft.set_layout(
        CrosswordDraft(size=GridSize(3, 3)), CrosswordLayout.blocked_grid
    )
    draft = write(draft, (0, 0), Direction.horizontal, "CAT")
    draft = write(draft, (1, 0), Direction.vertical, "OW")
    draft = write(draft, (1, 2), Direction.vertical, "OT")
    return write(draft, (2, 1), Direction.horizontal, "E")


def test_blocked_grid_numbers_start_cells_in_reading_order(blocked_square):
    # when
    entries = _draft.number_words(blocked_square)

    # then
    assert [(e.number, e.word.direction, e.word.text) for e in entries] == [
        (1, Direction.horizontal, "CAT"),
        (3, Direction.horizontal, "WET"),
        (1, Direction.vertical, "COW"),
        (2, Direction.vertical, "TOT"),
    ]


def test_blocked_grid_numbers_cannot_be_changed(blocked_square):
    # when
    with pytest.raises(CrosswordEditError) as error:
        _draft.renumber(blocked_square, ((0, 0), Direction.horizontal), 2)

    # then
    assert error.match("follow the grid")


def test_blocked_grid_asks_for_clues_by_number_and_direction(blocked_square):
    # given
    draft = blocked_square
    for key in [
        ((0, 0), Direction.horizontal),
        ((2, 0), Direction.horizontal),
        ((0, 2), Direction.vertical),
    ]:
        draft = _draft.set_clue(draft, key, "Clue")

    # when
    with pytest.raises(CrosswordEditError) as error:
        _draft.build_crossword(draft)

    # then
    assert str(error.value) == "Add a clue for 1 Down."


def test_blocked_grid_saves_shared_numbers(blocked_square):
    # given
    draft = blocked_square
    for entry in _draft.number_words(draft):
        draft = _draft.set_clue(draft, entry.word.key, "Clue")

    # when
    crossword = _draft.build_crossword(draft)

    # then
    assert (
        crossword.layout,
        [(e.item_id, e.number) for e in crossword.entries],
    ) == (
        CrosswordLayout.blocked_grid,
        [
            ("horizontal-1", 1),
            ("horizontal-3", 3),
            ("vertical-1", 1),
            ("vertical-2", 2),
        ],
    )


@pytest.mark.parametrize(
    ("draft_name", "layout", "expected"),
    [
        pytest.param(
            "cat",
            CrosswordLayout.blocked_grid,
            (
                "The black blocks are not symmetric;"
                " printed crosswords usually are.",
            ),
            id="blocked-asymmetric",
        ),
        pytest.param(
            "blocked_square",
            CrosswordLayout.blocked_grid,
            (),
            id="blocked-symmetric",
        ),
        pytest.param(
            "cat", CrosswordLayout.freeform, (), id="freeform-not-checked"
        ),
    ],
)
def test_warnings_point_out_asymmetric_blocks(
    request, draft_name, layout, expected
):
    # given
    draft = _draft.set_layout(request.getfixturevalue(draft_name), layout)

    # when
    warnings = _draft.collect_warnings(draft)

    # then
    assert warnings == expected


@pytest.fixture
def codeword(blocked_square) -> CrosswordDraft:
    """CAT, WET, COW and TOT: letters A, C, E, O, T, W."""
    return _draft.set_layout(blocked_square, CrosswordLayout.codeword)


def test_codeword_key_numbers_every_letter_in_the_grid(codeword):
    # when
    key = codeword.codes

    # then
    assert (sorted(key), sorted(key.values())) == (
        ["A", "C", "E", "O", "T", "W"],
        [1, 2, 3, 4, 5, 6],
    )


def test_removed_letters_leave_the_key_and_the_given_letters(codeword):
    # given
    draft = _draft.toggle_starter(codeword, "W")
    draft = _draft.toggle_starter(draft, "T")

    # when
    draft = _draft.delete_letters(draft, [(2, 0), (2, 1)])

    # then
    assert (
        sorted(draft.codes),
        sorted(draft.codes.values()),
        draft.starters,
    ) == (
        ["A", "C", "O", "T"],
        [1, 2, 3, 4],
        {"T"},
    )


def test_a_letter_not_in_the_grid_cannot_be_given(codeword):
    # when
    with pytest.raises(CrosswordEditError) as error:
        _draft.toggle_starter(codeword, "Z")

    # then
    assert error.match("not in the grid")


def test_shuffling_keeps_the_given_letters(codeword):
    # given
    draft = _draft.toggle_starter(codeword, "T")

    # when
    shuffled = _draft.shuffle_codes(draft)

    # then
    assert (sorted(shuffled.codes.values()), shuffled.starters) == (
        [1, 2, 3, 4, 5, 6],
        {"T"},
    )


def test_codeword_needs_a_given_letter_but_no_clues(codeword):
    # when
    with pytest.raises(CrosswordEditError) as error:
        _draft.build_crossword(codeword)

    # then
    assert error.match("at least one letter")


def test_saved_codeword_carries_its_key_and_given_letters(codeword):
    # given
    draft = _draft.toggle_starter(codeword, "T")

    # when
    crossword = _draft.build_crossword(draft)

    # then
    assert (crossword.codes, crossword.starters) == (dict(draft.codes), ["T"])


def test_leaving_codeword_drops_the_key(codeword):
    # given
    draft = _draft.toggle_starter(codeword, "T")

    # when
    freeform = _draft.set_layout(draft, CrosswordLayout.freeform)

    # then
    assert (freeform.codes, freeform.starters) == ({}, frozenset())


@pytest.mark.parametrize(
    ("draft_name", "starters", "expected"),
    [
        pytest.param("empty", [], 0.0, id="empty-grid"),
        pytest.param("codeword", [], 0.0, id="nothing-given"),
        pytest.param(
            "codeword", ["T"], 1 / 6, id="repeated-letter-counts-once"
        ),
        pytest.param("codeword", ["T", "W"], 2 / 6, id="two-of-six"),
        pytest.param(
            "codeword", ["A", "C", "E", "O", "T", "W"], 1.0, id="all-given"
        ),
        pytest.param("blocked_square", [], 0.0, id="not-a-codeword"),
    ],
)
def test_given_share_counts_distinct_letters(
    request, draft_name, starters, expected
):
    # given
    draft = (
        CrosswordDraft()
        if draft_name == "empty"
        else request.getfixturevalue(draft_name)
    )
    for letter in starters:
        draft = _draft.toggle_starter(draft, letter)

    # when
    share = _draft._compute_given_share(draft)

    # then
    assert share == pytest.approx(expected)


@pytest.mark.parametrize(
    ("starters", "expected"),
    [
        pytest.param(["T"], (), id="one-of-six"),
        pytest.param(
            ["T", "W"],
            (
                "33% of the letters are given at the start,"
                " which makes the codeword easy to solve.",
            ),
            id="two-of-six",
        ),
    ],
)
def test_codeword_warns_when_many_letters_are_given(
    codeword, starters, expected
):
    # given
    draft = codeword
    for letter in starters:
        draft = _draft.toggle_starter(draft, letter)

    # when
    warnings = _draft.collect_warnings(draft)

    # then
    assert warnings == expected


def test_empty_draft_has_no_warnings():
    # when
    warnings = _draft.collect_warnings(CrosswordDraft())

    # then
    assert warnings == ()
