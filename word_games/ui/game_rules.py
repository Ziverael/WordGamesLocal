"""How each game is played, told to the player, shared by both clients.

Shown under the game's title. A subtype that is played differently has its
own rules, which take the place of its game's. The teacher's descriptions
in the game catalog say how to build a game; these say how to play one.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from word_games.game.crossword import CrosswordLayout
from word_games.game.matching import MatchingLayout
from word_games.game.model import GameType
from word_games.i18n import gettext_noop as N_


# Untranslated; translated where shown. Each is one whole message, as
# a translator needs the sentences together.
GAME_RULES: Final[Mapping[GameType, str]] = MappingProxyType(
    {
        GameType.crossword: N_(
            "Write the words into the grid. A number marks the cell where a "
            "word starts. Press Grade when you are done: every word is checked, "
            "and a word left unfinished counts as wrong."
        ),
        GameType.matching: N_(
            "Match every item on the left with the one on the right that "
            "belongs to it. Each item has exactly one partner. Press Grade when "
            "you are done: every answer is checked, and one left out counts "
            "as wrong."
        ),
        GameType.quiz: N_(
            "Answer every question by choosing one of its options; only one "
            "is right. Press Grade when you are done: every answer is checked, and"
            " one left out counts as wrong."
        ),
        GameType.fill_gaps: N_(
            "Write the missing word into every gap of the sentences. Each gap"
            " is checked on its own. Press Grade when you are done: every answer "
            "is checked, and one left out counts as wrong."
        ),
        GameType.memory: N_(
            "All cards lie face down. Turn over two at a time to find the "
            "pairs that belong together: a pair found stays face up, and two "
            "cards that do not match turn back. Find every pair as fast as "
            "you can: your best time is your record."
        ),
    }
)

SUBTYPE_RULES: Final[Mapping[str, str]] = MappingProxyType(
    {
        CrosswordLayout.freeform: N_(
            "Write the word each clue describes. A number marks the cell "
            "where its word starts, and the clue says how many letters it "
            "has. Words cross where they share a letter. Press Grade when you are "
            "done: every word is checked, and a word left unfinished counts "
            "as wrong."
        ),
        CrosswordLayout.codeword: N_(
            "There are no clues: every letter is replaced by a number, and "
            "the same number is always the same letter. A few letters are "
            "given to start with. A letter written in one cell fills every "
            "cell with its number, and the letter key shows what you have "
            "worked out. Press Grade when you are done: every word is checked, and"
            " a word left unfinished counts as wrong."
        ),
        CrosswordLayout.blocked_grid: N_(
            "A classic crossword: fill in every white cell. A number marks "
            "the cell where a word starts, and a word across and a word down "
            "starting in the same cell share it. The clues are listed under "
            "Across and Down. Press Grade when you are done: every word is "
            "checked, and a word left unfinished counts as wrong."
        ),
        MatchingLayout.side_by_side: N_(
            "Every piece on the left belongs with one on the right. Drag one "
            "onto the other to join them. To change your mind, drag a joined "
            "piece somewhere else. Press Grade when you are done: every pair is "
            "checked, and one left out counts as wrong."
        ),
        MatchingLayout.pile: N_(
            "Take cards from the pile and put each one under the item it "
            "belongs to. Every item has exactly one card. Use the arrows beside "
            "the pile to see another card. Press Grade when you are done."
        ),
        MatchingLayout.categories: N_(
            "Take cards from the pile and put each one in the category it "
            "belongs to. A category can have many cards. Use the arrows beside "
            "the pile to see another card. Press Grade when you are done."
        ),
    }
)


def find_game_rules(game_type: GameType, subtype: str | None) -> str:
    """The subtype's own rules when it has them, as `find_game_icon`
    does for icons. Untranslated, like the tables."""
    if subtype is not None and subtype in SUBTYPE_RULES:
        return SUBTYPE_RULES[subtype]
    return GAME_RULES[game_type]
