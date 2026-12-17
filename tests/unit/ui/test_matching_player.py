from collections.abc import Iterator
from unittest.mock import Mock

import pytest
from kivy.animation import Animation
from kivy.clock import Clock
from pytest_mock import MockerFixture

from word_games.assignment.model import Assignment, Grading, Score
from word_games.game.matching import CheckMode, MatchingLayout
from word_games.game.matching_play import load_matching
from word_games.ui.matching_play import player as _player


pytestmark = pytest.mark.atomic


@pytest.fixture
def celebrate(mocker: MockerFixture) -> Mock:
    return mocker.patch.object(_player, "celebrate")


def build(
    layout: MatchingLayout, checking: CheckMode = CheckMode.at_end
) -> _player.MatchingPlayer:
    sheet = load_matching(
        {
            "layout": layout,
            "checking": checking,
            "targets": [
                {"item_id": f"t{n}", "text": f"T{n}"} for n in range(3)
            ],
            "cards": [{"item_id": f"c{n}", "text": f"C{n}"} for n in range(3)],
        }
    )
    player = _player.MatchingPlayer(sheet=sheet, size=(1000, 600))
    player.board.width = 1000
    player.board._lay_out(0)
    return player


@pytest.fixture
def columns(celebrate) -> Iterator[_player.MatchingPlayer]:
    """It lets go of the keyboard, which every test shares."""
    player = build(MatchingLayout.side_by_side)
    yield player
    player.board.focus = False


@pytest.fixture
def pile(celebrate) -> Iterator[_player.MatchingPlayer]:
    player = build(MatchingLayout.pile)
    yield player
    player.board.focus = False


@pytest.fixture
def checked(celebrate) -> Iterator[_player.MatchingPlayer]:
    player = build(MatchingLayout.pile, CheckMode.at_once)
    yield player
    player.board.focus = False


def drag(
    player: _player.MatchingPlayer, item: str, point: tuple[float, float]
) -> None:
    board = player.board
    start = board._pieces[item].center
    touch = Mock(pos=start, x=start[0], y=start[1], button=None, ud={})
    touch.profile = ["pos"]
    board.on_touch_down(touch)
    touch.grab_current = board
    touch.pos = (point[0], point[1])
    board.on_touch_move(touch)
    board.on_touch_up(touch)


def press(player: _player.MatchingPlayer, *keys: str) -> None:
    for key in keys:
        player.board.keyboard_on_key_down(None, (0, key), "", [])


@pytest.mark.parametrize(
    ("dragged", "onto"),
    [
        pytest.param("c2", "t0", id="right-onto-left"),
        pytest.param("t0", "c2", id="left-onto-right"),
    ],
)
def test_either_piece_can_be_dragged_onto_the_other(columns, dragged, onto):
    # when
    drag(columns, dragged, columns.board._pieces[onto].center)

    # then
    assert columns.attempt.placed == {"c2": "t0"}


def test_joined_piece_dropped_beside_comes_apart(columns):
    # given
    columns.match("c2", "t0")
    columns.board._lay_out(0)

    # when
    drag(columns, "t0", (500, 5))

    # then
    assert columns.attempt.placed == {}


def test_only_the_top_card_of_the_pile_can_be_taken(pile):
    # given
    board = pile.board

    # when
    item = board.find_item(board._pieces["c2"].center)

    # then
    assert item == "c0"


def test_pieces_slide_at_an_even_speed(pile, mocker):
    # given
    start = mocker.patch.object(Animation, "start", autospec=True)

    # when
    pile.match("c0", "t1")

    # then
    moves = [
        (call.args[0].transition(0.25), call.args[0].duration)
        for call in start.call_args_list
        if call.args[1] is pile.board._pieces["c0"]
    ]
    assert moves == [(0.25, 0.3)]


def test_tapping_a_card_and_then_its_place_puts_it_there(pile):
    # when
    pile.board._tap("c0")
    pile.board._tap("t2")

    # then
    assert (pile.attempt.placed, pile.board.picked) == ({"c0": "t2"}, None)


def test_keys_place_a_card_and_take_it_back(pile):
    # given
    pile.take_keyboard()

    # when
    press(pile, "spacebar", "right", "spacebar")
    placed = dict(pile.attempt.placed)
    press(pile, "right", "backspace")

    # then
    assert (placed, pile.attempt.placed) == ({"c0": "t1"}, {})


def test_up_and_down_turn_the_pile(pile):
    # given
    pile.take_keyboard()

    # when
    press(pile, "down")

    # then
    assert (pile.attempt.pile, pile.board.active) == (("c1", "c2", "c0"), "c1")


def test_card_checked_at_once_waits_for_its_mark(checked):
    # given
    heard = Mock()
    checked.bind(on_check=heard)

    # when
    checked.match("c0", "t0")
    checked.match("c1", "t1")

    # then
    assert (heard.call_args.args[1:], checked.attempt.placed) == (
        ("c0", "t0"),
        {"c0": "t0"},
    )


def test_wrong_card_is_shown_and_then_returned(checked, mocker):
    # given
    later = mocker.patch.object(Clock, "schedule_once")
    checked.match("c0", "t1")

    # when
    checked.show_check("c0", right=False)
    shown = (checked.board._pieces["c0"].mark, checked.verdict)
    later.call_args.args[0](0)

    # then
    assert (shown, checked.attempt.pile, dict(checked.marks)) == (
        ("wrong", "“C0” does not belong there."),
        ("c1", "c2", "c0"),
        {},
    )


def test_game_checked_at_once_grades_itself_by_the_first_tries(
    checked, mocker, prompts
):
    # given
    mocker.patch.object(
        Clock, "schedule_once", side_effect=lambda call, _delay=0: call(0)
    )
    graded = Mock()
    checked.bind(on_submit=graded)
    checked.match("c0", "t1")
    checked.show_check("c0", right=False)

    # when
    for card, target in (("c0", "t0"), ("c1", "t1"), ("c2", "t2")):
        checked.match(card, target)
        checked.show_check(card, right=True)

    # then
    assert (graded.call_args.args[1], prompts) == (
        {"c0": "t1", "c1": "t1", "c2": "t2"},
        [],
    )


@pytest.mark.parametrize(
    ("checking", "expected"),
    [
        pytest.param(
            CheckMode.at_end,
            ({"c0": True, "c1": False}, "1 of 3 cards right"),
            id="at-end",
        ),
        pytest.param(
            CheckMode.at_once,
            ({"c0": True}, "1 of 3 cards right at the first try"),
            id="at-once-no-cross-on-a-right-place",
        ),
    ],
)
def test_result_marks_the_cards(celebrate, checking, expected):
    # given
    player = build(MatchingLayout.pile, checking)
    player.attempt = _player.place_card(
        player.sheet,
        _player.place_card(player.sheet, player.attempt, "c0", "t0"),
        "c1",
        "t1",
    )

    # when
    player.show_result(
        Grading(
            correct=frozenset({"c0"}),
            score=Score(1, 3),
            assignment=Mock(spec=Assignment),
        )
    )
    player.board.focus = False

    # then
    assert (dict(player.marks), player.verdict) == expected


def test_cards_left_in_the_pile_are_mentioned_before_grading(pile, prompts):
    # given
    pile.match("c0", "t0")

    # when
    pile.submit()

    # then
    assert [prompt.message for prompt in prompts] == [
        "2 cards are not placed. Grade anyway? Answers cannot be changed"
        " once they are checked."
    ]


def test_retake_returns_every_card_to_the_pile(pile):
    # given
    pile.match("c0", "t0")

    # when
    pile.retake()

    # then
    assert (pile.attempt.pile, pile.is_in_progress()) == (
        ("c0", "c1", "c2"),
        False,
    )


@pytest.mark.parametrize(
    ("height", "expected"),
    [
        pytest.param(590, 1.0, id="upper-edge-already-at-the-top"),
        pytest.param(300, 1.0, id="middle"),
        pytest.param(10, 0.5, id="lower-edge"),
    ],
)
def test_piece_held_at_an_edge_scrolls_the_board(pile, height, expected):
    # given
    board = pile.board
    view = Mock(y=0, top=600, height=600, scroll_y=1.0)
    view.parent.to_widget = lambda *point: point
    board.viewport = view
    board.height = 1440
    board._pointer = (500, height)

    # when
    board._scroll_at_edge(1.0)

    # then
    assert view.scroll_y == pytest.approx(expected)
