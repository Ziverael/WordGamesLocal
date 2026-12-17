import pytest
from pydantic import ValidationError

from word_games.game import matching as _matching
from word_games.game.matching import MatchingLayout


pytestmark = pytest.mark.atomic


def build(layout: MatchingLayout, *groups: tuple[str, list[str]]):
    return _matching.Matching.model_validate(
        {
            "layout": layout,
            "groups": [
                {"target": target, "cards": cards} for target, cards in groups
            ],
        }
    )


def test_answer_of_a_card_is_the_number_of_its_target():
    # given
    matching = build(
        MatchingLayout.categories, ("Fruit", ["fig", "plum"]), ("Pets", ["cat"])
    )

    # when
    split = matching.split_answers()

    # then
    texts = {
        item["item_id"]: item["text"]
        for item in (*split.public["cards"], *split.public["targets"])
    }
    assert {
        texts[card]: texts[target] for card, target in split.answer_key.items()
    } == {"fig": "Fruit", "plum": "Fruit", "cat": "Pets"}


def test_cards_are_numbered_only_after_they_are_mixed():
    # given
    pairs = [(f"left {n}", [f"right {n}"]) for n in range(20)]

    # when
    split = build(MatchingLayout.pile, *pairs).split_answers()

    # then
    cards = split.public["cards"]
    assert (
        [card["item_id"] for card in cards],
        [card["text"] for card in cards] != [right for _, [right] in pairs],
    ) == ([f"c{number}" for number in range(1, 21)], True)


def test_public_content_names_only_texts_and_settings():
    # given
    matching = build(MatchingLayout.pile, ("dog", ["pies"]), ("cat", ["kot"]))

    # when
    public = matching.split_answers().public

    # then
    assert (
        sorted(public),
        {tuple(item) for item in (*public["cards"], *public["targets"])},
    ) == (["cards", "checking", "layout", "targets"], {("item_id", "text")})


@pytest.mark.parametrize(
    ("layout", "groups", "expected"),
    [
        pytest.param(
            MatchingLayout.pile,
            [("a", ["1", "2"]), ("b", ["3"])],
            "more than one card",
            id="pair-with-two-cards",
        ),
        pytest.param(
            MatchingLayout.categories,
            [(f"c{n}", [str(n)]) for n in range(11)],
            "too many targets",
            id="eleven-categories",
        ),
        pytest.param(
            MatchingLayout.categories,
            [
                ("a", [f"a{n}" for n in range(40)]),
                ("b", [str(n) for n in range(40)]),
            ],
            "at most 60 cards",
            id="too-many-cards",
        ),
        pytest.param(
            MatchingLayout.categories,
            [("a", ["x"]), ("b", ["x"])],
            "look the same",
            id="card-in-two-categories",
        ),
        pytest.param(
            MatchingLayout.pile,
            [("a  b", ["1"]), ("a b", ["2"])],
            "look the same",
            id="targets-differ-by-a-space",
        ),
        pytest.param(
            MatchingLayout.pile, [("a", ["1"])], "at least 2", id="one-pair"
        ),
    ],
)
def test_unplayable_content_is_refused(layout, groups, expected):
    # when
    with pytest.raises(ValidationError) as error:
        build(layout, *groups)

    # then
    assert error.match(expected)
