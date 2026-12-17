import pytest

from word_games.error import MatchingEditError
from word_games.game import matching_draft as _matching_draft
from word_games.game.matching import CheckMode, MatchingLayout
from word_games.game.matching_draft import (
    DraftCard,
    DraftGroup,
    MatchingDraft,
)


pytestmark = pytest.mark.atomic


def group(key: int, target: str, *cards: str) -> DraftGroup:
    return DraftGroup(
        key,
        target,
        tuple(DraftCard(number, text) for number, text in enumerate(cards)),
    )


def draft_of(
    *groups: DraftGroup,
    layout: MatchingLayout = MatchingLayout.pile,
    checking: CheckMode = CheckMode.at_end,
) -> MatchingDraft:
    return MatchingDraft(layout, checking, groups)


@pytest.mark.parametrize(
    ("layout", "expected"),
    [
        pytest.param(MatchingLayout.side_by_side, [1, 1, 1, 1], id="pairs"),
        pytest.param(MatchingLayout.categories, [3, 3], id="categories"),
    ],
)
def test_new_draft_has_empty_rows_to_fill(layout, expected):
    # when
    draft = _matching_draft.start_draft(layout)

    # then
    assert [len(group.cards) for group in draft.groups] == expected


def test_empty_rows_and_cards_are_left_out():
    # given
    draft = draft_of(
        group(0, " Fruit ", "fig", " "),
        group(1, "", ""),
        group(2, "Pets", "", "cat"),
        layout=MatchingLayout.categories,
    )

    # when
    game = _matching_draft.build_matching(draft)

    # then
    assert [(item.target, item.cards) for item in game.groups] == [
        ("Fruit", ["fig"]),
        ("Pets", ["cat"]),
    ]


@pytest.mark.parametrize(
    ("layout", "groups", "expected"),
    [
        pytest.param(
            MatchingLayout.pile,
            [group(0, "a", "1"), group(1, "b", "")],
            "Pair 2 needs both",
            id="half-a-pair",
        ),
        pytest.param(
            MatchingLayout.categories,
            [group(0, "", "1"), group(1, "b", "2")],
            "Category 1 needs a name",
            id="nameless-category",
        ),
        pytest.param(
            MatchingLayout.categories,
            [group(0, "a", "1"), group(1, "b", " ")],
            "Category 2 has no cards",
            id="empty-category",
        ),
        pytest.param(
            MatchingLayout.pile,
            [group(0, "a", "1"), group(1, "", "")],
            "at least 2 pairs",
            id="one-pair",
        ),
        pytest.param(
            MatchingLayout.pile,
            [group(0, "a", "1"), group(1, "b", "1 ")],
            "“1” is written twice",
            id="same-card-twice",
        ),
        pytest.param(
            MatchingLayout.pile,
            [group(0, "a", "1"), group(1, "b" * 101, "2")],
            "Pair 2: a text can have at most 100",
            id="long-text",
        ),
    ],
)
def test_unfinished_game_says_what_is_missing(layout, groups, expected):
    # when
    with pytest.raises(MatchingEditError) as error:
        _matching_draft.build_matching(draft_of(*groups, layout=layout))

    # then
    assert error.match(expected)


@pytest.mark.parametrize(
    ("layout", "expected"),
    [
        pytest.param(MatchingLayout.pile, CheckMode.at_once, id="pile"),
        pytest.param(
            MatchingLayout.side_by_side, CheckMode.at_end, id="no-pile"
        ),
    ],
)
def test_only_a_game_with_a_pile_is_checked_at_once(layout, expected):
    # given
    draft = draft_of(
        group(0, "a", "1"),
        group(1, "b", "2"),
        layout=layout,
        checking=CheckMode.at_once,
    )

    # when
    game = _matching_draft.build_matching(draft)

    # then
    assert game.checking == expected


def test_reopened_game_is_the_draft_it_was_made_from():
    # given
    draft = draft_of(
        group(0, "Fruit", "fig", "plum"),
        group(1, "Pets", "cat"),
        layout=MatchingLayout.categories,
        checking=CheckMode.at_once,
    )

    # when
    reopened = _matching_draft.reopen_matching(
        _matching_draft.build_matching(draft)
    )

    # then
    assert reopened == draft


def test_cards_are_edited_by_their_own_key():
    # given
    draft = draft_of(
        group(0, "Fruit", "fig", "plum"), layout=MatchingLayout.categories
    )

    # when
    draft = _matching_draft.remove_card(draft, 0, 0)
    draft = _matching_draft.add_card(draft, 0)
    draft = _matching_draft.set_card(draft, 0, 2, "pear")

    # then
    assert draft.groups[0].cards == (DraftCard(1, "plum"), DraftCard(2, "pear"))


@pytest.mark.parametrize(
    ("layout", "expected"),
    [
        pytest.param(
            MatchingLayout.categories, (10, "10 categories"), id="categories"
        ),
        pytest.param(MatchingLayout.pile, (30, "30 pairs"), id="pairs"),
    ],
)
def test_number_of_groups_is_limited(layout, expected):
    # given
    draft = draft_of(layout=layout)
    for _ in range(expected[0]):
        draft = _matching_draft.add_group(draft)

    # when
    with pytest.raises(MatchingEditError) as error:
        _matching_draft.add_group(draft)

    # then
    assert (len(draft.groups), expected[1] in str(error.value)) == (
        expected[0],
        True,
    )
