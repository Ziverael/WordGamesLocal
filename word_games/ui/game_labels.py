"""Names and icons of games and subtypes, shared by both clients.

The teacher's game catalog builds its tiles from these, and both clients
label saved games with them, so a game is called and drawn the same way
everywhere.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final, NamedTuple

from word_games.game.crossword import CrosswordLayout
from word_games.game.model import GameType
from word_games.ui import icons


class GameLabel(NamedTuple):
    title: str
    icon: icons.IconName


GAME_LABELS: Final[Mapping[GameType, GameLabel]] = MappingProxyType(
    {
        GameType.crossword: GameLabel("Crossword", icons.CROSSWORD),
        GameType.matching: GameLabel("Matching", icons.MATCHING),
        GameType.quiz: GameLabel("Quiz", icons.QUIZ),
        GameType.fill_gaps: GameLabel("Fill the Gaps", icons.FILL_GAPS),
        GameType.memory: GameLabel("Memory", icons.MEMORY),
    }
)

SUBTYPE_LABELS: Final[Mapping[str, GameLabel]] = MappingProxyType(
    {
        CrosswordLayout.freeform: GameLabel(
            "Freeform", icons.CROSSWORD_FREEFORM
        ),
        CrosswordLayout.codeword: GameLabel(
            "Codeword", icons.CROSSWORD_CODEWORD
        ),
        CrosswordLayout.blocked_grid: GameLabel(
            "Blocked Grid", icons.CROSSWORD_BLOCKED_GRID
        ),
    }
)


def find_game_icon(game_type: GameType, subtype: str | None) -> icons.IconName:
    """The subtype's own icon when it has one, as in the editor's menus."""
    if subtype is not None and subtype in SUBTYPE_LABELS:
        return SUBTYPE_LABELS[subtype].icon
    return GAME_LABELS[game_type].icon
