from collections.abc import Iterator

import pytest

from word_games.assignment.model import _MIN_SCRYPT_COST, ScryptParams
from word_games.game import crossword_play, memory_play
from word_games.game.crossword import Crossword
from word_games.game.model import PublicContent
from word_games.i18n import SOURCE_LANGUAGE, activate


@pytest.fixture(autouse=True)
def english() -> Iterator[None]:
    """Tests read English text; one that switches language switches back."""
    yield
    activate(SOURCE_LANGUAGE)


@pytest.fixture
def fast_scrypt_params() -> ScryptParams:
    return ScryptParams(n=_MIN_SCRYPT_COST, r=1, p=1)


@pytest.fixture
def quiz_content() -> dict[str, object]:
    return {
        "questions": [
            {
                "item_id": "q1",
                "prompt": "Capital of France?",
                "options": ["Paris", "Rome"],
                "correct_option": 0,
            },
            {
                "item_id": "q2",
                "prompt": "2 + 2?",
                "options": ["3", "4", "5"],
                "correct_option": 1,
            },
        ]
    }


def publish(**crossword: object) -> PublicContent:
    return Crossword.model_validate(crossword).split_answers().public


@pytest.fixture
def freeform_puzzle() -> crossword_play.CrosswordPuzzle:
    """CAT across and COW down, sharing the C; the grid is 4 x 4."""
    return crossword_play.load_puzzle(
        publish(
            rows=4,
            columns=4,
            entries=[
                {
                    "item_id": "cat",
                    "number": 1,
                    "clue": "Purrs",
                    "answer": "CAT",
                    "row": 0,
                    "column": 0,
                    "direction": "horizontal",
                },
                {
                    "item_id": "cow",
                    "number": 2,
                    "clue": "Moos",
                    "answer": "COW",
                    "row": 0,
                    "column": 0,
                    "direction": "vertical",
                },
            ],
        )
    )


@pytest.fixture
def codeword_puzzle() -> crossword_play.CrosswordPuzzle:
    """TAT across and TOW down: T is in two cells and A is given."""
    return crossword_play.load_puzzle(
        publish(
            layout="codeword",
            rows=3,
            columns=3,
            entries=[
                {
                    "item_id": "tat",
                    "number": 1,
                    "answer": "TAT",
                    "row": 0,
                    "column": 0,
                    "direction": "horizontal",
                },
                {
                    "item_id": "tow",
                    "number": 1,
                    "answer": "TOW",
                    "row": 0,
                    "column": 0,
                    "direction": "vertical",
                },
            ],
            codes={"T": 1, "A": 2, "O": 3, "W": 4},
            starters=["A"],
        )
    )


@pytest.fixture
def memory_board() -> memory_play.MemoryBoard:
    """Cards named after their text; GO goes with WENT and BE with WAS."""
    return memory_play.load_board(
        {
            "variant": "two_words",
            "cards": [
                {"item_id": word, "text": word.upper()}
                for word in ("go", "was", "went", "be")
            ],
        }
    )
