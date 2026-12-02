"""How each game is played, told to the player, shared by both clients.

Shown under the game's title. A subtype that is played differently has its
own rules, which take the place of its game's. The teacher's descriptions
in the game catalog say how to build a game; these say how to play one.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from word_games.game.crossword import CrosswordLayout
from word_games.game.model import GameType


_CHECKED_WORDS: Final = (
    " Submit when you are done: every word is checked, and a word left"
    " unfinished counts as wrong."
)
_CHECKED_ANSWERS: Final = (
    " Submit when you are done: every answer is checked, and one left out"
    " counts as wrong."
)

GAME_RULES: Final[Mapping[GameType, str]] = MappingProxyType(
    {
        GameType.crossword: (
            "Write the words into the grid. A number marks the cell where"
            " a word starts." + _CHECKED_WORDS
        ),
        GameType.matching: (
            "Match every item on the left with the one on the right that"
            " belongs to it. Each item has exactly one partner."
            + _CHECKED_ANSWERS
        ),
        GameType.quiz: (
            "Answer every question by choosing one of its options; only one"
            " is right." + _CHECKED_ANSWERS
        ),
        GameType.fill_gaps: (
            "Write the missing word into every gap of the sentences. Each"
            " gap is checked on its own." + _CHECKED_ANSWERS
        ),
        GameType.memory: (
            "All cards lie face down. Turn over two at a time to find the"
            " pairs that belong together: a pair found stays face up, and"
            " two cards that do not match turn back."
        ),
    }
)

SUBTYPE_RULES: Final[Mapping[str, str]] = MappingProxyType(
    {
        CrosswordLayout.freeform: (
            "Write the word each clue describes. A number marks the cell"
            " where its word starts, and the clue says how many letters it"
            " has. Words cross where they share a letter." + _CHECKED_WORDS
        ),
        CrosswordLayout.codeword: (
            "There are no clues: every letter is replaced by a number, and"
            " the same number is always the same letter. A few letters are"
            " given to start with. A letter written in one cell fills every"
            " cell with its number, and the letter key shows what you have"
            " worked out." + _CHECKED_WORDS
        ),
        CrosswordLayout.blocked_grid: (
            "A classic crossword: fill in every white cell. A number marks"
            " the cell where a word starts, and a word across and a word"
            " down starting in the same cell share it. The clues are"
            " listed under Across and Down." + _CHECKED_WORDS
        ),
    }
)


def find_game_rules(game_type: GameType, subtype: str | None) -> str:
    """The subtype's own rules when it has them, as `find_game_icon`
    does for icons."""
    if subtype is not None and subtype in SUBTYPE_RULES:
        return SUBTYPE_RULES[subtype]
    return GAME_RULES[game_type]
