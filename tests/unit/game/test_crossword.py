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


CAT_KEY = {"C": 3, "A": 1, "T": 2}


def codeword(**overrides: object) -> dict[str, object]:
    return {
        "layout": "codeword",
        "entries": [entry(clue="")],
        "codes": CAT_KEY,
        "starters": ["T"],
    } | overrides


def test_public_content_keeps_positions_but_not_answers():
    # given
    crossword = _crossword.Crossword(rows=5, columns=5, entries=[entry()])

    # when
    public, answer_key, *_options = crossword.split_answers()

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
        pytest.param(
            {"entries": [entry(clue=" ")]},
            "needs a clue",
            id="freeform-without-clue",
        ),
        pytest.param(
            {"entries": [entry()], "codes": CAT_KEY, "starters": ["T"]},
            "Only a codeword",
            id="freeform-with-letter-key",
        ),
        pytest.param(
            codeword(codes={"C": 1, "A": 2}),
            "every letter",
            id="codeword-key-misses-a-letter",
        ),
        pytest.param(
            codeword(codes={"C": 1, "A": 2, "T": 4}),
            "1 to 3",
            id="codeword-key-skips-a-number",
        ),
        pytest.param(
            codeword(starters=[]),
            "at least one letter",
            id="codeword-nothing-given",
        ),
        pytest.param(
            codeword(starters=["Z"]),
            "at least one letter",
            id="codeword-given-letter-not-in-grid",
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


def test_codeword_public_content_shows_codes_not_letters():
    # given
    crossword = _crossword.Crossword.model_validate(codeword())

    # when
    public, answer_key, *_options = crossword.split_answers()

    # then
    assert (public["entries"], public["starters"], answer_key) == (
        [
            {
                "item_id": "w1",
                "row": 0,
                "column": 0,
                "direction": "horizontal",
                "codes": [3, 1, 2],
            }
        ],
        {"2": "T"},
        {"w1": "CAT"},
    )
