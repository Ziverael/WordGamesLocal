import pytest
from pydantic import ValidationError

from word_games.game import memory as _memory
from word_games.game.memory import CardOrder, MemoryVariant


pytestmark = pytest.mark.atomic

PICTURE = "a" * 64 + ".jpg"


def two_words(*pairs: tuple[str, str], **options: object) -> dict[str, object]:
    return {
        "variant": MemoryVariant.two_words,
        "pairs": [
            {"first": {"text": first}, "second": {"text": second}}
            for first, second in pairs
        ],
        **options,
    }


@pytest.mark.parametrize(
    ("cards", "expected"),
    [
        pytest.param(4, (2, 2), id="square"),
        pytest.param(16, (4, 4), id="bigger-square"),
        pytest.param(12, (3, 4), id="full-rectangle"),
        pytest.param(8, (2, 4), id="twice-as-wide"),
        pytest.param(10, (3, 4), id="gaps-rather-than-a-strip"),
        pytest.param(14, (4, 4), id="near-square-with-gaps"),
        pytest.param(100, (10, 10), id="largest"),
    ],
)
def test_choose_grid_is_as_square_as_the_cards_allow(cards, expected):
    # when
    shape = _memory.choose_grid(cards)

    # then
    assert shape == expected


@pytest.mark.parametrize("pairs", range(_memory.MIN_PAIRS, 51))
def test_every_number_of_cards_fits_its_grid(pairs):
    # when
    rows, columns = _memory.choose_grid(2 * pairs)

    # then
    assert (rows - 1) * columns < 2 * pairs <= rows * columns


@pytest.mark.parametrize("order", list(CardOrder))
def test_exported_cards_are_sealed_by_partner(order):
    # given
    positions = [2, 0, 3, 1] if order is CardOrder.manual else []
    game = _memory.Memory.model_validate(
        two_words(
            ("go", "went"), ("big", "large"), order=order, positions=positions
        )
    )

    # when
    public, answer_key, *_options = game.split_answers()

    # then
    texts = {card["item_id"]: card["text"] for card in public["cards"]}
    assert {
        texts[first]: texts[second] for first, second in answer_key.items()
    } == {"go": "went", "big": "large"}


def test_manual_order_is_exported_as_laid_out():
    # given
    game = _memory.Memory.model_validate(
        two_words(
            ("go", "went"),
            ("big", "large"),
            order=CardOrder.manual,
            positions=[2, 0, 3, 1],
        )
    )

    # when
    cards = game.split_answers().public["cards"]

    # then
    assert [card["text"] for card in cards] == ["big", "go", "large", "went"]


def test_random_order_does_not_export_pair_beside_pair():
    # given
    pairs = [(f"a{number}", f"b{number}") for number in range(20)]
    game = _memory.Memory.model_validate(two_words(*pairs))

    # when
    cards = game.split_answers().public["cards"]

    # then
    texts = [card["text"] for card in cards]
    assert texts != [text for pair in pairs for text in pair]


@pytest.mark.parametrize(
    ("order", "expected"),
    [
        pytest.param(CardOrder.random, False, id="fixed-when-saved"),
        pytest.param(CardOrder.random_always, True, id="every-play"),
    ],
)
def test_only_random_always_is_shuffled_by_the_player(order, expected):
    # given
    game = _memory.Memory.model_validate(
        two_words(("go", "went"), ("big", "large"), order=order)
    )

    # when
    public = game.split_answers().public

    # then
    assert public["shuffled"] == expected


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(two_words(("go", "went")), id="one-pair"),
        pytest.param(two_words(("go", "went"), ("be", "went")), id="shared"),
        pytest.param(two_words(("go", "go"), ("be", "was")), id="same-word"),
        pytest.param(two_words(("go", " "), ("be", "was")), id="blank"),
        pytest.param(
            two_words(("go", "went"), ("be", "was"), positions=[0, 1, 2, 3]),
            id="layout-without-manual-order",
        ),
        pytest.param(
            two_words(
                ("go", "went"),
                ("be", "was"),
                order=CardOrder.manual,
                positions=[0, 0, 2, 3],
            ),
            id="card-placed-twice",
        ),
        pytest.param(
            {
                "variant": MemoryVariant.word_and_picture,
                "pairs": [
                    {"first": {"text": "cat"}, "second": {"text": "dog"}},
                    {"first": {"text": "cow"}, "second": {"picture": PICTURE}},
                ],
            },
            id="word-in-place-of-a-picture",
        ),
        pytest.param(
            {
                "variant": MemoryVariant.word_and_picture,
                "pairs": [
                    {
                        "first": {"text": "cat"},
                        "second": {"picture": "../../etc/passwd"},
                    },
                    {"first": {"text": "cow"}, "second": {"picture": PICTURE}},
                ],
            },
            id="picture-name-is-a-path",
        ),
    ],
)
def test_invalid_game_is_refused(content):
    # when / then
    with pytest.raises(ValidationError):
        _memory.Memory.model_validate(content)
