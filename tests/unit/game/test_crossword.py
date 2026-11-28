import pytest
from pydantic import ValidationError

from word_games.game import crossword as _crossword


pytestmark = pytest.mark.atomic


def entry(**overrides: object) -> dict[str, object]:
    return {
        "item_id": "w1",
        "number": 1,
        "clue": "Pet",
        "answer": "CAT",
        "row": 0,
        "column": 0,
        "direction": "horizontal",
    } | overrides


def cow_down(**overrides: object) -> dict[str, object]:
    return entry(
        item_id="w2",
        answer="COW",
        direction=_crossword.Direction.vertical,
        **overrides,
    )


def test_public_content_keeps_positions_but_not_answers():
    # given
    crossword = _crossword.Crossword(rows=5, columns=5, entries=[entry()])

    # when
    public, answer_key = crossword.split_answers()

    # then
    assert (public["entries"], answer_key) == (
        [
            {
                "item_id": "w1",
                "number": 1,
                "clue": "Pet",
                "row": 0,
                "column": 0,
                "direction": "horizontal",
                "length": 3,
            }
        ],
        {"w1": "CAT"},
    )


@pytest.mark.parametrize(
    ("content", "message"),
    [
        pytest.param(
            {"rows": 3, "columns": 2, "entries": [entry()]},
            "does not fit",
            id="outside-grid",
        ),
        pytest.param(
            {
                "entries": [
                    entry(),
                    entry(
                        item_id="w2",
                        number=2,
                        answer="BOX",
                        column=1,
                        direction=_crossword.Direction.vertical,
                        row=0,
                    ),
                ]
            },
            "disagrees",
            id="crossing-letters-differ",
        ),
        pytest.param({"rows": 65, "entries": [entry()]}, "64", id="too-big"),
        pytest.param(
            {"entries": [entry(), entry(item_id="w2")]},
            "duplicated",
            id="same-number-twice",
        ),
        pytest.param(
            {"entries": [entry(), cow_down()]},
            "duplicated",
            id="freeform-number-across-and-down",
        ),
        pytest.param(
            {
                "layout": "blocked_grid",
                "entries": [entry(), entry(item_id="w2", row=2)],
            },
            "duplicated",
            id="blocked-number-twice-across",
        ),
        pytest.param(
            {"layout": "blocked_grid", "entries": [entry(number=7)]},
            "should be numbered 1",
            id="blocked-not-in-reading-order",
        ),
    ],
)
def test_invalid_crosswords_are_rejected(content, message):
    # when
    with pytest.raises(ValidationError) as error:
        _crossword.Crossword.model_validate(content)

    # then
    assert error.match(message)


@pytest.mark.parametrize(
    ("layout", "second", "expected"),
    [
        pytest.param(
            _crossword.CrosswordLayout.blocked_grid,
            cow_down(),
            [1, 1],
            id="blocked-shares-a-start-cell",
        ),
        pytest.param(
            _crossword.CrosswordLayout.freeform,
            cow_down(number=2),
            [1, 2],
            id="freeform-own-numbers",
        ),
    ],
)
def test_valid_numbering_is_accepted(layout, second, expected):
    # when
    crossword = _crossword.Crossword(
        layout=layout, rows=5, columns=5, entries=[entry(), second]
    )

    # then
    assert [e.number for e in crossword.entries] == expected
