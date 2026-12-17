from unittest.mock import Mock

import pytest
from pytest_mock import MockerFixture

from word_games.game.matching import CheckMode, MatchingLayout
from word_games.ui import saving as _saving
from word_games.ui.matching import editor as _editor


pytestmark = pytest.mark.atomic


@pytest.fixture
def run_in_background(mocker: MockerFixture) -> Mock:
    return mocker.patch.object(_saving, "run_in_background")


@pytest.fixture
def pairs(run_in_background) -> _editor.MatchingEditor:
    return _editor.MatchingEditor(layout=MatchingLayout.pile)


@pytest.fixture
def categories(run_in_background) -> _editor.MatchingEditor:
    return _editor.MatchingEditor(layout=MatchingLayout.categories)


def test_typing_fills_the_draft(pairs):
    # given
    row = pairs._rows[0]

    # when
    row.ids.target.text = "dog"
    row.ids.card.text = "pies"

    # then
    group = pairs.draft.groups[0]
    assert (group.target, group.cards[0].text) == ("dog", "pies")


@pytest.mark.parametrize(
    ("layout", "expected"),
    [
        pytest.param(MatchingLayout.side_by_side, False, id="columns"),
        pytest.param(MatchingLayout.pile, True, id="pile"),
        pytest.param(MatchingLayout.categories, True, id="categories"),
    ],
)
def test_checking_is_chosen_only_with_a_pile(
    run_in_background, layout, expected
):
    # when
    editor = _editor.MatchingEditor(layout=layout)

    # then
    assert editor.has_pile is expected


@pytest.mark.parametrize(
    ("layout", "card", "expected"),
    [
        pytest.param(MatchingLayout.pile, 0, (5, 1), id="pairs-add-a-pair"),
        pytest.param(
            MatchingLayout.categories, 2, (2, 4), id="category-adds-a-card"
        ),
    ],
)
def test_enter_in_the_last_card_adds_room(
    run_in_background, layout, card, expected
):
    # given
    editor = _editor.MatchingEditor(layout=layout)
    last = editor.draft.groups[-1].key

    # when
    editor._rows[last].dispatch("on_next", card)

    # then
    assert (
        len(editor.draft.groups),
        len(_editor.find_group(editor.draft, last).cards),
    ) == expected


def test_removed_card_leaves_the_others_in_their_fields(categories):
    # given
    row = categories._rows[0]
    kept = row._cards[1]
    kept.ids.field.text = "fig"

    # when
    row._cards[0].dispatch("on_remove")

    # then
    assert (row._cards[1] is kept, kept.ids.field.text, len(row._cards)) == (
        True,
        "fig",
        2,
    )


@pytest.mark.parametrize(
    ("finished", "expected"),
    [
        pytest.param(True, ("", True), id="finished"),
        pytest.param(
            False, ("Pair 2 needs both its sides.", False), id="half-a-pair"
        ),
    ],
)
def test_only_a_finished_game_is_saved(
    pairs, run_in_background, finished, expected
):
    # given
    pairs.assignment_title = "Animals"
    for row, (target, card) in zip(
        pairs._rows.values(), [("dog", "pies"), ("cat", "kot")], strict=False
    ):
        row.ids.target.text = target
        row.ids.card.text = card
    if not finished:
        pairs._rows[1].ids.card.text = ""

    # when
    pairs.save()

    # then
    assert (pairs.hint, run_in_background.called) == expected


def test_chosen_checking_is_unsaved_work(pairs):
    # when
    pairs.choose_checking(CheckMode.at_once)

    # then
    assert (pairs.checking, pairs.has_unsaved_changes()) == (
        CheckMode.at_once,
        True,
    )
