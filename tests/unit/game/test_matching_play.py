import pytest

from word_games.error import InvalidGameContentError
from word_games.game import matching_play as _matching_play
from word_games.game.matching import CheckMode, MatchingLayout
from word_games.game.matching_play import MatchingAttempt, MatchingSheet


pytestmark = pytest.mark.atomic


def sheet_of(
    layout: MatchingLayout = MatchingLayout.pile,
    checking: CheckMode = CheckMode.at_end,
) -> MatchingSheet:
    return _matching_play.load_matching(
        {
            "layout": layout,
            "checking": checking,
            "targets": [
                {"item_id": f"t{n}", "text": f"T{n}"} for n in range(3)
            ],
            "cards": [{"item_id": f"c{n}", "text": f"C{n}"} for n in range(3)],
        }
    )


def place(sheet: MatchingSheet, *moves: tuple[str, str]) -> MatchingAttempt:
    attempt = _matching_play.start_attempt(sheet)
    for card, target in moves:
        attempt = _matching_play.place_card(sheet, attempt, card, target)
    return attempt


@pytest.mark.parametrize(
    ("layout", "moves", "expected"),
    [
        pytest.param(
            MatchingLayout.pile,
            [("c0", "t0")],
            ({"c0": "t0"}, ("c1", "c2")),
            id="from-the-pile",
        ),
        pytest.param(
            MatchingLayout.pile,
            [("c0", "t0"), ("c0", "t1")],
            ({"c0": "t1"}, ("c1", "c2")),
            id="moved",
        ),
        pytest.param(
            MatchingLayout.pile,
            [("c0", "t0"), ("c1", "t1"), ("c1", "t0")],
            ({"c0": "t1", "c1": "t0"}, ("c2",)),
            id="swapped",
        ),
        pytest.param(
            MatchingLayout.pile,
            [("c0", "t0"), ("c1", "t0")],
            ({"c1": "t0"}, ("c0", "c2")),
            id="replaced-goes-on-the-pile",
        ),
        pytest.param(
            MatchingLayout.categories,
            [("c0", "t0"), ("c1", "t0")],
            ({"c0": "t0", "c1": "t0"}, ("c2",)),
            id="category-takes-many",
        ),
    ],
)
def test_placed_card(layout, moves, expected):
    # when
    attempt = place(sheet_of(layout), *moves)

    # then
    assert (attempt.placed, attempt.pile) == expected


def test_taken_back_card_is_on_top_of_the_pile():
    # given
    attempt = place(sheet_of(), ("c2", "t0"))

    # when
    attempt = _matching_play.take_back(attempt, "c2")

    # then
    assert (attempt.placed, attempt.pile) == ({}, ("c2", "c0", "c1"))


def test_wrong_card_goes_under_the_pile():
    # given
    attempt = place(sheet_of(checking=CheckMode.at_once), ("c0", "t1"))

    # when
    attempt = _matching_play.settle_card(attempt, "c0", right=False)

    # then
    assert (attempt.placed, attempt.pile) == ({}, ("c1", "c2", "c0"))


def test_settled_card_stays_where_it_is():
    # given
    sheet = sheet_of(checking=CheckMode.at_once)
    settled = _matching_play.settle_card(
        place(sheet, ("c0", "t0")), "c0", right=True
    )

    # when
    moved = _matching_play.place_card(sheet, settled, "c0", "t1")
    replaced = _matching_play.place_card(sheet, settled, "c1", "t0")
    taken = _matching_play.take_back(settled, "c0")

    # then
    assert [moved, replaced, taken] == [settled] * 3


@pytest.mark.parametrize(
    ("checking", "expected"),
    [
        pytest.param(CheckMode.at_end, "t0", id="at-end-the-last-place"),
        pytest.param(CheckMode.at_once, "t1", id="at-once-the-first-try"),
    ],
)
def test_answer_that_counts(checking, expected):
    # given
    sheet = sheet_of(checking=checking)
    attempt = place(sheet, ("c0", "t1"), ("c0", "t0"))

    # when
    answers = _matching_play.read_answers(sheet, attempt)

    # then
    assert answers == {"c0": expected, "c1": "", "c2": ""}


def test_columns_are_never_checked_at_once():
    # when
    sheet = sheet_of(MatchingLayout.side_by_side, CheckMode.at_once)

    # then
    assert sheet.checks_at_once is False


@pytest.mark.parametrize(
    ("steps", "expected"),
    [
        pytest.param(1, ("c1", "c2", "c0"), id="next"),
        pytest.param(-1, ("c2", "c0", "c1"), id="previous"),
    ],
)
def test_turned_pile_shows_another_card(steps, expected):
    # given
    attempt = _matching_play.start_attempt(sheet_of())

    # when
    attempt = _matching_play.turn_pile(attempt, steps)

    # then
    assert attempt.pile == expected


def test_game_is_over_once_every_card_is_settled():
    # given
    sheet = sheet_of(checking=CheckMode.at_once)
    attempt = place(sheet, ("c0", "t0"), ("c1", "t1"), ("c2", "t2"))
    before = _matching_play.is_over(sheet, attempt)

    # when
    for card in ("c0", "c1", "c2"):
        attempt = _matching_play.settle_card(attempt, card, right=True)

    # then
    assert (before, _matching_play.is_over(sheet, attempt)) == (False, True)


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"layout": "circle"}, id="unknown-layout"),
        pytest.param({"cards": []}, id="no-cards"),
        pytest.param(
            {"cards": [{"item_id": "t0", "text": "x"}] * 3}, id="repeated-ids"
        ),
        pytest.param(
            {"cards": [{"item_id": f"c{n}", "text": "x"} for n in range(2)]},
            id="uneven-pairs",
        ),
    ],
)
def test_broken_content_is_refused(changes):
    # given
    content = {**sheet_of().model_dump(mode="json"), **changes}

    # when
    with pytest.raises(InvalidGameContentError) as error:
        _matching_play.load_matching(content)

    # then
    assert error.match("cannot be played")
