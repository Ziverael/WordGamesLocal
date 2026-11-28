import pytest
from pytest_mock import MockerFixture

from word_games.game import codeword as _codeword


pytestmark = pytest.mark.atomic


@pytest.mark.parametrize(
    ("letters", "expected"),
    [
        pytest.param("CAT", [1, 2, 3], id="three"),
        pytest.param("CATCAT", [1, 2, 3], id="repeated-letters"),
        pytest.param("ŻABA", [1, 2, 3], id="non-ascii"),
        pytest.param("", [], id="empty"),
    ],
)
def test_each_letter_gets_one_number_from_one_to_n(letters, expected):
    # when
    key = _codeword.deal_codes(letters)

    # then
    assert (sorted(key), sorted(key.values())) == (
        sorted(set(letters)),
        expected,
    )


def test_new_letter_takes_a_random_number_and_moves_its_holder_to_the_end(
    mocker: MockerFixture,
):
    # given
    mocker.patch.object(_codeword._dealer, "randint", return_value=1)

    # when
    key = _codeword.keep_codes({"C": 1, "A": 2}, "CAT")

    # then
    assert key == {"T": 1, "A": 2, "C": 3}


@pytest.mark.parametrize(
    ("codes", "letters", "expected"),
    [
        pytest.param(
            {"A": 1, "C": 3, "T": 2},
            "AC",
            {"A": 1, "C": 2},
            id="out-of-range-letter-moves",
        ),
        pytest.param(
            {"A": 1, "C": 2, "T": 3},
            "AC",
            {"A": 1, "C": 2},
            id="in-range-letters-stay",
        ),
    ],
)
def test_removed_letter_moves_only_letters_outside_one_to_n(
    codes, letters, expected
):
    # when
    key = _codeword.keep_codes(codes, letters)

    # then
    assert key == expected
