import pytest

from word_games.game.matching import MatchingLayout
from word_games.game.matching_play import (
    MatchingAttempt,
    MatchingSheet,
    load_matching,
    place_card,
    start_attempt,
)
from word_games.ui.matching_play import arrangement as _arrangement
from word_games.ui.matching_play.arrangement import Arrangement, Frame
from word_games.ui.matching_play.outline import PieceEdge, trace_outline


pytestmark = pytest.mark.atomic

FRAME = Frame(1000, 50)


def sheet_of(layout: MatchingLayout, count: int = 4) -> MatchingSheet:
    return load_matching(
        {
            "layout": layout,
            "targets": [
                {"item_id": f"t{n}", "text": f"T{n}"} for n in range(count)
            ],
            "cards": [
                {"item_id": f"c{n}", "text": f"C{n}"} for n in range(count)
            ],
        }
    )


def arrange(
    sheet: MatchingSheet,
    *moves: tuple[str, str],
    frame: Frame = FRAME,
) -> Arrangement:
    attempt: MatchingAttempt = start_attempt(sheet)
    for card, target in moves:
        attempt = place_card(sheet, attempt, card, target)
    return _arrangement.arrange(sheet, attempt, frame)


def test_joined_pair_meets_in_the_middle_of_the_targets_row():
    # given
    sheet = sheet_of(MatchingLayout.side_by_side)

    # when
    pieces = arrange(sheet, ("c3", "t1")).pieces

    # then
    assert (
        pieces["t1"].x + pieces["t1"].width,
        pieces["c3"].x,
        pieces["c3"].y,
    ) == (500, 500, pieces["t1"].y)


def test_middle_is_free_for_joined_pairs_in_a_narrow_window():
    # given
    sheet = sheet_of(MatchingLayout.side_by_side)

    # when
    pieces = arrange(sheet, ("c0", "t0"), frame=Frame(500, 50)).pieces

    # then
    assert (
        pieces["t1"].x + pieces["t1"].width < pieces["t0"].x,
        pieces["c0"].x + pieces["c0"].width < pieces["c1"].x,
    ) == (True, True)


@pytest.mark.parametrize(
    ("layout", "expected"),
    [
        pytest.param(MatchingLayout.pile, 3, id="pile-one-place-each"),
        pytest.param(
            MatchingLayout.categories, 4, id="category-has-room-for-more"
        ),
    ],
)
def test_empty_places_under_the_targets(layout, expected):
    # when
    arranged = arrange(sheet_of(layout), ("c0", "t0"))

    # then
    assert len(arranged.slots) == expected


def test_placed_cards_lie_under_their_target():
    # given
    sheet = sheet_of(MatchingLayout.categories)

    # when
    arranged = arrange(sheet, ("c0", "t2"), ("c1", "t2"))

    # then
    pieces = arranged.pieces
    assert (
        {pieces[item].x for item in ("t2", "c0", "c1")} == {pieces["t2"].x},
        pieces["t2"].y < pieces["c0"].y < pieces["c1"].y,
        arranged.zones["t2"].holds((pieces["c1"].x + 1, pieces["c1"].y + 1)),
    ) == (True, True, True)


def test_pile_stays_in_sight_when_the_board_is_scrolled():
    # given
    sheet = sheet_of(MatchingLayout.pile)

    # when
    top = arrange(sheet)
    scrolled = arrange(sheet, frame=Frame(1000, 50, scrolled=300))

    # then
    assert (
        scrolled.pieces["c0"].y - top.pieces["c0"].y,
        scrolled.pieces["t0"] == top.pieces["t0"],
    ) == (300, True)


def test_targets_wrap_to_fit_the_width():
    # when
    pieces = arrange(
        sheet_of(MatchingLayout.pile, 5), frame=Frame(640, 50)
    ).pieces

    # then
    assert len({pieces[f"t{n}"].y for n in range(5)}) == 2


def test_knob_fills_the_socket_of_the_piece_beside_it():
    # given
    size = (200, 50)

    # when
    knob = {
        (round(x - 200, 6), round(y, 6))
        for x, y in trace_outline(size, 8, PieceEdge.knob, 10)
        if x > 200.001
    }
    socket = {
        (round(x, 6), round(y, 6))
        for x, y in trace_outline(size, 8, PieceEdge.socket, 10)
        if x > 0.001 and 10 < y < 40 and x < 100
    }

    # then
    assert knob == socket
