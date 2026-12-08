from collections.abc import Iterator
from unittest.mock import Mock

import pytest
from pytest_mock import MockerFixture

from word_games.assignment.model import Assignment, Effort, Grading, Score
from word_games.ui.memory_play import player as _player


pytestmark = pytest.mark.atomic

GO, WAS, WENT, BE = range(4)


@pytest.fixture
def clock(mocker: MockerFixture) -> Mock:
    return mocker.patch.object(_player, "monotonic", return_value=100.0)


@pytest.fixture
def celebrate(mocker: MockerFixture) -> Mock:
    return mocker.patch.object(_player, "celebrate")


@pytest.fixture
def player(memory_board, clock, celebrate) -> Iterator[_player.MemoryPlayer]:
    """Its cards let go of the keyboard, which every test shares."""
    player = _player.MemoryPlayer(board=memory_board)
    yield player
    player.retake()
    player.ids.cards.focus = False


def play_try(player: _player.MemoryPlayer, *places: int, matches: bool) -> None:
    for place in places:
        player.press_card(place)
    player.show_comparison(matches)


def grade(correct: int) -> Grading:
    return Grading(
        correct=frozenset(),
        score=Score(correct=correct, total=2),
        assignment=Mock(spec=Assignment),
    )


def test_two_cards_are_sent_to_be_compared(player):
    # given
    compared = Mock()
    player.bind(on_compare=compared)

    # when
    player.press_card(GO)
    player.press_card(WENT)

    # then
    assert [call.args[1:] for call in compared.call_args_list] == [
        ("go", "went")
    ]


def test_cards_show_only_what_is_turned_or_found(player):
    # given
    play_try(player, GO, WENT, matches=True)

    # when
    player.press_card(BE)

    # then
    assert [(card.face_up, card.found) for card in player.ids.cards.cards] == [
        (True, True),
        (False, False),
        (True, True),
        (True, False),
    ]


def test_status_shows_time_tries_and_pairs(player, clock):
    # given
    play_try(player, GO, BE, matches=False)
    play_try(player, GO, WENT, matches=True)
    clock.return_value = 183.5

    # when
    player._tick(0)

    # then
    assert player.ids.result.status.split("     ") == [
        "Time: 1:23",
        "Tries: 2",
        "Pairs: 1 of 2",
    ]


def test_clock_waits_for_the_first_card(player, clock):
    # given
    clock.return_value = 500.0

    # when
    player.press_card(GO)
    player._tick(0)

    # then
    assert player.seconds == 0


def test_last_pair_submits_without_asking(player, clock, prompts):
    # given
    submitted = Mock()
    player.bind(on_submit=submitted)
    play_try(player, GO, WENT, matches=True)
    clock.return_value = 142.9

    # when
    play_try(player, BE, WAS, matches=True)

    # then
    assert (submitted.call_args.args[1:], prompts, player.checking) == (
        (
            {"go": "went", "went": "go", "be": "was", "was": "be"},
            Effort(tries=2, seconds=42),
        ),
        [],
        True,
    )


def test_submitting_early_asks_first(player, prompts):
    # given
    play_try(player, GO, WENT, matches=True)

    # when
    player.submit()

    # then
    assert [prompt.message for prompt in prompts] == [
        "1 pair is not found yet. Submit anyway?"
    ]


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        pytest.param(
            None, ("--:--", "New record: 1 try, 1:00", 60, 1), id="first-time"
        ),
        pytest.param(
            72,
            ("\N{MINUS SIGN}0:12", "New record: 1 try, 1:00", 60, 1),
            id="faster",
        ),
        pytest.param(
            60,
            (
                "±0:00",
                "All pairs found: 1 try, 1:00. Your record: 1:00",
                60,
                0,
            ),
            id="equal-is-not-new",
        ),
        pytest.param(
            45,
            (
                "+0:15",
                "All pairs found: 1 try, 1:00. Your record: 0:45",
                45,
                0,
            ),
            id="slower",
        ),
    ],
)
def test_only_a_new_record_is_celebrated(
    player, clock, celebrate, record, expected
):
    # given
    player.record = record
    play_try(player, GO, WENT, matches=True)
    clock.return_value = 160.0
    player._tick(0)

    # when
    player.show_result(grade(2))

    # then
    assert (
        player.ids.result.ids.gauge.detail,
        player.verdict,
        player.record,
        celebrate.call_count,
    ) == expected


def test_gauge_shows_the_time_above_the_difference(player, clock):
    # given
    player.record = 72
    play_try(player, GO, WENT, matches=True)
    clock.return_value = 160.0
    player._tick(0)

    # when
    player.show_result(grade(2))

    # then
    gauge = player.ids.result.ids.gauge
    assert (gauge.text, gauge.detail) == ("1:00", "\N{MINUS SIGN}0:12")


def test_giving_up_early_sets_no_record(player, celebrate):
    # given
    play_try(player, GO, WENT, matches=True)

    # when
    player.show_result(grade(1))

    # then
    assert (
        player.ids.result.ids.gauge.text,
        player.verdict,
        player.record,
        celebrate.call_count,
    ) == ("1/2", "1 of 2 pairs found: 1 try, 0:00", None, 0)


def test_cards_are_locked_once_submitted(player, confirm_prompts):
    # given
    player.submit()

    # when
    player.press_card(GO)

    # then
    assert (player.attempt.turned, player.is_in_progress()) == ((), False)


def test_retake_deals_again(player, confirm_prompts):
    # given
    play_try(player, GO, WENT, matches=True)
    player.submit()
    player.show_result(grade(1))

    # when
    player.retake()

    # then
    assert (
        player.tries,
        player.found,
        player.verdict,
        [card.face_up for card in player.ids.cards.cards],
    ) == (0, 0, "", [False] * 4)


def test_failed_comparison_gives_the_try_back(player):
    # given
    player.press_card(GO)
    player.press_card(WENT)

    # when
    player.show_comparison_failure(OSError("disk"))

    # then
    assert (player.tries, player.attempt.turned, player.verdict) == (
        0,
        (),
        "Your answers could not be checked: disk",
    )


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        pytest.param("right", "on_move", id="arrow"),
        pytest.param("spacebar", "on_turn", id="space"),
        pytest.param("enter", "on_finish", id="enter"),
    ],
)
def test_keys_play_the_game(player, key, expected):
    # given
    heard = Mock()
    player.ids.cards.bind(**{expected: heard})

    # when
    player.ids.cards.keyboard_on_key_down(None, (0, key), "", [])

    # then
    assert heard.call_count == 1


def test_game_is_played_from_the_keyboard(player):
    # when
    player.move((0, 1))
    player.move((0, 1))
    player.turn_active()

    # then
    assert player.attempt.turned == ("was",)


@pytest.mark.parametrize(
    ("active", "expected"),
    [
        pytest.param(None, GO, id="first-card"),
        pytest.param(WENT, WENT, id="marked-card-stays"),
    ],
)
def test_tab_marks_a_card_and_takes_the_keyboard(player, active, expected):
    # given
    player.active = active

    # when
    player.take_keyboard()

    # then
    assert (
        player.active,
        player.ids.cards.cards[expected].highlighted,
        player.ids.cards.focus,
    ) == (expected, True, True)


def test_tab_stays_on_the_cards(player):
    # when
    handled = player.ids.cards.keyboard_on_key_down(None, (9, "tab"), "", [])

    # then
    assert (handled, player.active) == (True, GO)
