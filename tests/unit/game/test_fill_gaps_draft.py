import pytest

from word_games.error import FillGapsEditError
from word_games.game import fill_gaps_draft as _fill_gaps_draft
from word_games.game.fill_gaps_draft import (
    DraftSentence,
    FillGapsDraft,
    Gap,
)


pytestmark = pytest.mark.atomic

TEXT = "I go to school"


def write(text: str, *gaps: str) -> FillGapsDraft:
    marked = tuple(
        Gap(text.index(gap), text.index(gap) + len(gap)) for gap in gaps
    )
    return FillGapsDraft(sentences=(DraftSentence(0, text, marked),))


def read_gaps(draft: FillGapsDraft) -> list[str]:
    return _fill_gaps_draft.split_sentence(draft.sentences[0])[1]


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        pytest.param(2, 4, (["go"], False), id="exact"),
        pytest.param(1, 5, (["go"], True), id="spaces-on-both-sides"),
        pytest.param(2, 5, (["go"], True), id="space-after"),
        pytest.param(4, 2, (["go"], False), id="selected-backwards"),
        pytest.param(2, 7, (["go to"], False), id="space-inside-stays"),
    ],
)
def test_gap_leaves_out_spaces_around_it(start, end, expected):
    # when
    draft, was_trimmed = _fill_gaps_draft.mark_gap(write(TEXT), 0, start, end)

    # then
    assert (read_gaps(draft), was_trimmed) == expected


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        pytest.param(0, 0, "First select", id="nothing"),
        pytest.param(1, 2, "First select", id="only-a-space"),
        pytest.param(0, 4, "already in a gap", id="overlaps"),
        pytest.param(2, 4, "already in a gap", id="same-gap"),
    ],
)
def test_impossible_gap_is_explained(start, end, expected):
    # when
    with pytest.raises(FillGapsEditError) as error:
        _fill_gaps_draft.mark_gap(write(TEXT, "go"), 0, start, end)

    # then
    assert error.match(expected)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("Today I go to school", ["go", "school"], id="before"),
        pytest.param("I go to my school", ["go", "school"], id="between"),
        pytest.param("I go to school.", ["go", "school"], id="after"),
        pytest.param("I gpo to school", ["gpo", "school"], id="inside"),
        pytest.param("I g to school", ["g", "school"], id="shortened"),
        pytest.param("I  to school", ["school"], id="gap-deleted"),
        pytest.param("I gschool", ["g", "school"], id="over-the-end"),
        pytest.param("Io to school", ["o", "school"], id="over-the-start"),
        pytest.param("I ool", ["ool"], id="over-two-gaps"),
        pytest.param("", [], id="all-deleted"),
        pytest.param("I go\nto school", ["go", "school"], id="line-break"),
    ],
)
def test_gaps_follow_the_text(text, expected):
    # given
    draft = write(TEXT, "go", "school")

    # when
    draft = _fill_gaps_draft.set_text(draft, 0, text)

    # then
    assert read_gaps(draft) == expected


def test_removed_gap_becomes_text():
    # when
    draft = _fill_gaps_draft.remove_gap(write(TEXT, "go", "school"), 0, 0)

    # then
    assert (read_gaps(draft), draft.sentences[0].text) == (["school"], TEXT)


@pytest.mark.parametrize(
    ("draft", "expected"),
    [
        pytest.param(
            FillGapsDraft(sentences=()), "at least one sentence", id="nothing"
        ),
        pytest.param(FillGapsDraft(), "Sentence 1 is empty", id="new-game"),
        pytest.param(
            FillGapsDraft(
                sentences=(
                    *write(TEXT, "go").sentences,
                    DraftSentence(1, "   "),
                )
            ),
            "Sentence 2 is empty",
            id="empty-row-after-a-sentence",
        ),
        pytest.param(
            write("go", "go"), "Sentence 1 has no words", id="only-a-gap"
        ),
        pytest.param(
            write(" go . ", "go"),
            "Sentence 1 has no words",
            id="gap-and-a-full-stop",
        ),
        pytest.param(write(TEXT), "Sentence 1 has no gap", id="no-gap"),
        pytest.param(
            write("go " + "a" * 500, "go"), "Sentence 1 is too long", id="long"
        ),
        pytest.param(
            FillGapsDraft(
                sentences=tuple(
                    DraftSentence(
                        key,
                        "a b " * 51,
                        tuple(Gap(4 * n, 4 * n + 1) for n in range(51)),
                    )
                    for key in range(2)
                )
            ),
            "at most 100 gaps",
            id="too-many-gaps",
        ),
    ],
)
def test_unfinished_game_says_what_is_missing(draft, expected):
    # when
    with pytest.raises(FillGapsEditError) as error:
        _fill_gaps_draft.build_fill_gaps(draft)

    # then
    assert error.match(expected)


@pytest.mark.parametrize("chosen", [True, False])
def test_reopened_game_builds_the_same_game(chosen):
    # given
    sentences = write(TEXT, "I", "go", "school").sentences
    game = _fill_gaps_draft.build_fill_gaps(
        FillGapsDraft(sentences, case_sensitive=chosen, reveals_answers=chosen)
    )

    # when
    reopened = _fill_gaps_draft.reopen_fill_gaps(game)

    # then
    assert (
        reopened.sentences,
        _fill_gaps_draft.build_fill_gaps(reopened),
    ) == (sentences, game)
