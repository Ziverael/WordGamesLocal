import pytest

from word_games.error import InvalidGameContentError
from word_games.game import memory_play as _memory_play
from word_games.game.memory import GridShape


pytestmark = pytest.mark.atomic


@pytest.fixture
def attempt(memory_board) -> _memory_play.MemoryAttempt:
    return _memory_play.start_attempt(memory_board)


def turn(
    attempt: _memory_play.MemoryAttempt, *cards: str
) -> _memory_play.MemoryAttempt:
    for card in cards:
        attempt = _memory_play.turn_card(attempt, card)
    return attempt


def test_second_card_makes_a_try(attempt):
    # when
    attempt = turn(attempt, "go", "went")

    # then
    assert (attempt.tries, _memory_play.is_try_complete(attempt)) == (1, True)


def test_matching_cards_stay_found(attempt):
    # when
    attempt = _memory_play.settle_try(turn(attempt, "go", "went"), matches=True)

    # then
    assert (attempt.turned, attempt.partners) == (
        (),
        {"go": "went", "went": "go"},
    )


@pytest.mark.parametrize(
    ("card", "expected"),
    [
        pytest.param("went", ("went",), id="another-card"),
        pytest.param("go", ("go",), id="one-of-the-missed"),
    ],
)
def test_next_card_turns_missed_cards_back(attempt, card, expected):
    # given
    attempt = _memory_play.settle_try(turn(attempt, "go", "was"), matches=False)

    # when
    attempt = turn(attempt, card)

    # then
    assert (attempt.turned, attempt.missed, attempt.tries) == (
        expected,
        False,
        1,
    )


@pytest.mark.parametrize(
    ("cards", "expected"),
    [
        pytest.param(("go", "go"), ("go",), id="same-card-twice"),
        pytest.param(
            ("go", "was", "be"), ("go", "was"), id="third-while-comparing"
        ),
    ],
)
def test_turns_that_do_not_count(attempt, cards, expected):
    # when
    attempt = turn(attempt, *cards)

    # then
    assert attempt.turned == expected


def test_found_card_cannot_be_turned_again(attempt):
    # given
    found = _memory_play.settle_try(turn(attempt, "go", "went"), matches=True)

    # when
    attempt = turn(found, "go")

    # then
    assert attempt == found


def test_try_that_could_not_be_compared_does_not_count(attempt):
    # when
    cancelled = _memory_play.cancel_try(turn(attempt, "go", "went"))

    # then
    assert cancelled == attempt


@pytest.mark.parametrize(
    ("shuffled", "expected"),
    [
        pytest.param(False, 1, id="as-saved"),
        pytest.param(True, 10, id="new-order-every-play"),
    ],
)
def test_only_a_shuffled_board_changes_between_plays(
    mocker, memory_board, shuffled, expected
):
    # given
    board = memory_board.model_copy(update={"shuffled": shuffled})
    shifts = iter(range(10))
    mocker.patch.object(
        _memory_play.random,
        "sample",
        side_effect=lambda cards, k: [*cards[:k], next(shifts)],
    )

    # when
    orders = {_memory_play.start_attempt(board).cards for _play in range(10)}

    # then
    assert len(orders) == expected


@pytest.mark.parametrize(
    "cards",
    [
        pytest.param([], id="none"),
        pytest.param(
            [{"item_id": f"c{n}", "text": "x"} for n in range(5)], id="odd"
        ),
        pytest.param([{"item_id": "same", "text": "x"}] * 4, id="same-id"),
        pytest.param(
            [{"item_id": f"c{n}"} for n in range(4)], id="blank-cards"
        ),
        pytest.param(
            [{"item_id": f"c{n}", "text": "x"} for n in range(102)],
            id="too-many",
        ),
        pytest.param(
            [{"item_id": f"c{n}", "picture": "../x.png"} for n in range(4)],
            id="picture-outside-the-file",
        ),
        pytest.param(["go", "went", "be", "was"], id="old-format"),
    ],
)
def test_invalid_public_content_is_refused(cards):
    # when / then
    with pytest.raises(InvalidGameContentError):
        _memory_play.load_board({"variant": "two_words", "cards": cards})


@pytest.mark.parametrize(
    ("place", "offset", "expected"),
    [
        pytest.param(0, (0, 1), 1, id="right"),
        pytest.param(0, (1, 0), 4, id="down"),
        pytest.param(3, (0, 1), 3, id="right-edge"),
        pytest.param(0, (-1, 0), 0, id="top-edge"),
        pytest.param(6, (1, 0), 6, id="gap-in-the-last-row"),
    ],
)
def test_cursor_stays_on_the_cards(place, offset, expected):
    # when
    moved = _memory_play.move_cursor(place, offset, GridShape(3, 4), cards=10)

    # then
    assert moved == expected


@pytest.mark.parametrize(
    ("seconds", "record", "expected"),
    [
        pytest.param(60, None, 1, id="first-time"),
        pytest.param(50, 60, 1, id="faster"),
        pytest.param(60, 60, 1, id="equal"),
        pytest.param(120, 60, 0.5, id="twice-as-long"),
        pytest.param(5, 0, 0, id="record-under-a-second"),
        pytest.param(0, 0, 1, id="both-under-a-second"),
    ],
)
def test_comparison_falls_the_slower_the_attempt(seconds, record, expected):
    # when
    level = _memory_play.compare_with_record(seconds, record)

    # then
    assert level == expected
