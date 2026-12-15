import pytest

from word_games.game import crossword_draft as _crossword_draft
from word_games.game.crossword import CrosswordLayout, Direction
from word_games.game.crossword_draft import CrosswordDraft
from word_games.game.grid import GridSize


pytestmark = pytest.mark.atomic

ACROSS = ((1, 1), Direction.horizontal)
DOWN = ((1, 1), Direction.vertical)


def write_draft(layout: CrosswordLayout) -> CrosswordDraft:
    """CAT across and COW down from one cell, in a 7 x 9 grid."""
    draft = _crossword_draft.set_layout(
        CrosswordDraft(size=GridSize(7, 9)), layout
    )
    for cell, letter in (
        ((1, 1), "C"),
        ((1, 2), "A"),
        ((1, 3), "T"),
        ((2, 1), "O"),
        ((3, 1), "W"),
    ):
        draft = _crossword_draft.place_letter(draft, cell, letter)
    draft = _crossword_draft.set_clue(draft, ACROSS, "Purrs")
    draft = _crossword_draft.set_clue(draft, DOWN, "Moos")
    if layout is CrosswordLayout.codeword:
        draft = _crossword_draft.shuffle_codes(draft)
        draft = _crossword_draft.toggle_starter(draft, "A")
    if layout is CrosswordLayout.freeform:
        draft = _crossword_draft.renumber(draft, DOWN, 1)
    return draft


@pytest.mark.parametrize("layout", list(CrosswordLayout))
def test_reopened_crossword_builds_the_same_crossword(layout):
    # given
    crossword = _crossword_draft.build_crossword(write_draft(layout))

    # when
    reopened = _crossword_draft.reopen_crossword(crossword)

    # then
    assert _crossword_draft.build_crossword(reopened) == crossword


@pytest.mark.parametrize("layout", list(CrosswordLayout))
def test_reopened_crossword_can_be_changed(layout):
    # given
    reopened = _crossword_draft.reopen_crossword(
        _crossword_draft.build_crossword(write_draft(layout))
    )

    # when
    changed = _crossword_draft.place_letter(reopened, (1, 4), "S")

    # then
    assert sorted(
        (entry.word.text, entry.clue)
        for entry in _crossword_draft.number_words(changed)
    ) == [("CATS", "Purrs"), ("COW", "Moos")]
