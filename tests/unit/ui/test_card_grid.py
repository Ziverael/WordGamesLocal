import pytest

from word_games.assignment.model import Effort
from word_games.ui import card_grid as _card_grid
from word_games.ui import effort as _effort


pytestmark = pytest.mark.atomic


@pytest.mark.parametrize("cards", [4, 10, 12, 14, 36, 100])
@pytest.mark.parametrize("size", [(900, 500), (300, 600)])
def test_cards_stay_inside_without_overlapping(cards, size):
    # when
    side, origins = _card_grid.place_cards((20, 30), size, cards)

    # then
    inside = all(
        x >= 20
        and x + side <= 20 + size[0]
        and y >= 30
        and y + side <= 30 + size[1]
        for x, y in origins
    )
    apart = all(
        abs(x - other_x) >= side or abs(y - other_y) >= side
        for place, (x, y) in enumerate(origins)
        for other_x, other_y in origins[:place]
    )
    assert (len(origins), inside, apart) == (cards, True, True)


def test_long_words_get_a_smaller_font():
    # when
    sizes = [
        _card_grid.fit_font_size(text, 100)
        for text in ("go", "unbelievable", "a longer phrase " * 3)
    ]

    # then
    assert sizes == sorted(sizes, reverse=True)


def test_cards_are_reused_when_their_faces_change():
    # given
    grid = _card_grid.CardGrid()
    grid.show_cards([_card_grid.CardLook("a"), _card_grid.CardLook("b")])
    cards = list(grid.cards)

    # when
    grid.show_cards([_card_grid.CardLook("c"), _card_grid.CardLook("d")])

    # then
    assert (grid.cards, [card.text for card in cards]) == (cards, ["c", "d"])


@pytest.mark.parametrize(
    ("effort", "expected"),
    [
        pytest.param((1, 5), "1 try, 0:05", id="one-try"),
        pytest.param((9, 83), "9 tries, 1:23", id="minutes"),
        pytest.param((40, 3725), "40 tries, 1:02:05", id="hours"),
    ],
)
def test_effort_is_described(effort, expected):
    # given
    tries, seconds = effort

    # when
    text = _effort.describe_effort(Effort(tries=tries, seconds=seconds))

    # then
    assert text == expected
