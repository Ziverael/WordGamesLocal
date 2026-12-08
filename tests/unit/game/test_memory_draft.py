from dataclasses import replace

import pytest

from word_games.error import MemoryEditError
from word_games.game import memory_draft as _memory_draft
from word_games.game.memory import MAX_PAIRS, CardOrder, MemoryVariant
from word_games.game.memory_draft import CardKey, DraftPair, MemoryDraft


pytestmark = pytest.mark.atomic

PICTURE = "a" * 64 + ".jpg"
OTHER_PICTURE = "b" * 64 + ".png"


def write(
    variant: MemoryVariant, *pairs: tuple[str, str, str | None]
) -> MemoryDraft:
    return MemoryDraft(
        variant=variant,
        pairs=tuple(
            DraftPair(key, word, match, picture)
            for key, (word, match, picture) in enumerate(pairs)
        ),
    )


@pytest.fixture
def verbs() -> MemoryDraft:
    return write(
        MemoryVariant.two_words, ("go", "went", None), ("be", "was", None)
    )


def list_texts(draft: MemoryDraft) -> list[str | None]:
    faces = [
        _memory_draft.read_face(draft, card)
        for card in _memory_draft.arrange_cards(draft)
    ]
    return [face.text if face else None for face in faces]


@pytest.mark.parametrize(
    ("variant", "expected"),
    [
        pytest.param(
            MemoryVariant.same_word,
            [("cat", "cat"), ("dog", "dog")],
            id="same-word",
        ),
        pytest.param(
            MemoryVariant.two_words,
            [("cat", "kitty"), ("dog", "hound")],
            id="two-words",
        ),
        pytest.param(
            MemoryVariant.word_and_picture,
            [("cat", PICTURE), ("dog", OTHER_PICTURE)],
            id="word-and-picture",
        ),
    ],
)
def test_a_variant_builds_only_what_it_uses(variant, expected):
    # given
    draft = write(
        variant, ("cat", "kitty", PICTURE), (" dog ", "hound", OTHER_PICTURE)
    )

    # when
    game = _memory_draft.build_memory(draft)

    # then
    assert [
        (pair.first.text, pair.second.text or pair.second.picture)
        for pair in game.pairs
    ] == expected


def test_empty_pairs_are_ignored(verbs):
    # given
    draft = _memory_draft.add_pair(verbs)

    # when
    game = _memory_draft.build_memory(draft)

    # then
    assert len(game.pairs) == 2


@pytest.mark.parametrize(
    ("draft", "expected"),
    [
        pytest.param(MemoryDraft(), "at least 2 pairs", id="nothing-written"),
        pytest.param(
            write(
                MemoryVariant.two_words, ("go", "went", None), ("be", "", None)
            ),
            "Pair 2 needs a matching word",
            id="no-match",
        ),
        pytest.param(
            write(
                MemoryVariant.two_words, ("", "went", None), ("be", "was", None)
            ),
            "Pair 1 needs a word",
            id="no-word",
        ),
        pytest.param(
            write(
                MemoryVariant.word_and_picture,
                ("cat", "", PICTURE),
                ("dog", "", None),
            ),
            "Pair 2 needs a picture",
            id="no-picture",
        ),
        pytest.param(
            write(
                MemoryVariant.two_words,
                ("go", "went", None),
                ("went", "gone", None),
            ),
            "“went” is used twice",
            id="word-in-two-pairs",
        ),
        pytest.param(
            write(
                MemoryVariant.word_and_picture,
                ("cat", "", PICTURE),
                ("dog", "", PICTURE),
            ),
            "same picture is used twice",
            id="picture-in-two-pairs",
        ),
        pytest.param(
            write(
                MemoryVariant.same_word, ("a" * 61, "", None), ("be", "", None)
            ),
            "Pair 1 is too long",
            id="too-long",
        ),
    ],
)
def test_unfinished_game_says_what_is_missing(draft, expected):
    # when
    with pytest.raises(MemoryEditError) as error:
        _memory_draft.build_memory(draft)

    # then
    assert error.match(expected)


def test_manual_layout_is_built_as_arranged(verbs):
    # given
    draft = replace(
        verbs,
        order=CardOrder.manual,
        layout=(
            CardKey(1, is_second=True),
            CardKey(0, is_second=False),
            CardKey(1, is_second=False),
            CardKey(0, is_second=True),
        ),
    )

    # when
    game = _memory_draft.build_memory(draft)

    # then
    assert game.positions == [3, 0, 2, 1]


def test_swapping_changes_only_two_cards(verbs):
    # when
    draft = _memory_draft.swap_cards(verbs, 0, 3)

    # then
    assert list_texts(draft) == ["was", "went", "be", "go"]


def test_new_pair_joins_at_the_end_of_the_layout(verbs):
    # given
    draft = _memory_draft.add_pair(_memory_draft.swap_cards(verbs, 0, 3))
    key = draft.pairs[-1].key

    # when
    draft = _memory_draft.set_word(draft, key, "see")

    # then
    assert list_texts(draft) == ["was", "went", "be", "go", "see", None]


def test_removed_pair_leaves_the_others_in_place(verbs):
    # given
    draft = _memory_draft.swap_cards(verbs, 0, 3)

    # when
    draft = _memory_draft.remove_pair(draft, 0)

    # then
    assert list_texts(draft) == ["was", "be"]


def test_first_manual_layout_places_every_card(verbs):
    # when
    draft = _memory_draft.set_order(verbs, CardOrder.manual)

    # then
    assert sorted(draft.layout) == sorted(_memory_draft.arrange_cards(verbs))


def test_returning_to_manual_keeps_the_layout(verbs):
    # given
    draft = _memory_draft.set_order(verbs, CardOrder.manual)
    layout = draft.layout

    # when
    for order in (CardOrder.random, CardOrder.manual):
        draft = _memory_draft.set_order(draft, order)

    # then
    assert draft.layout == layout


def test_number_of_pairs_is_limited():
    # given
    draft = MemoryDraft(pairs=tuple(DraftPair(key) for key in range(MAX_PAIRS)))

    # when
    with pytest.raises(MemoryEditError) as error:
        _memory_draft.add_pair(draft)

    # then
    assert error.match("at most 50")


@pytest.mark.parametrize(
    ("variant", "expected"),
    [
        pytest.param(MemoryVariant.word_and_picture, {PICTURE}, id="used"),
        pytest.param(MemoryVariant.two_words, frozenset(), id="not-used"),
    ],
)
def test_only_pictures_in_use_are_saved(variant, expected):
    # given
    draft = write(variant, ("cat", "kitty", PICTURE), ("dog", "hound", None))

    # when
    pictures = _memory_draft.list_pictures(draft)

    # then
    assert pictures == expected


@pytest.mark.parametrize("order", list(CardOrder))
@pytest.mark.parametrize("variant", list(MemoryVariant))
def test_reopened_game_builds_the_same_game(variant, order):
    # given
    draft = write(
        variant, ("cat", "kitty", PICTURE), ("dog", "hound", OTHER_PICTURE)
    )
    game = _memory_draft.build_memory(_memory_draft.set_order(draft, order))

    # when
    reopened = _memory_draft.reopen_memory(game)

    # then
    assert _memory_draft.build_memory(reopened) == game
