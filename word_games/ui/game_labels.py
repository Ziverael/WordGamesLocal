"""Names and icons of games and subtypes, shared by both clients.

The teacher's game catalog builds its tiles from these, and both clients
label saved games with them, so a game is called and drawn the same way
everywhere.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final, NamedTuple

from word_games.game.crossword import CrosswordLayout
from word_games.game.matching import MatchingLayout
from word_games.game.model import GameType
from word_games.i18n import gettext_noop as N_
from word_games.ui import icons


class GameLabel(NamedTuple):
    title: str  # untranslated; translated where shown
    icon: icons.IconName


GAME_LABELS: Final[Mapping[GameType, GameLabel]] = MappingProxyType(
    {
        GameType.crossword: GameLabel(N_("Crossword"), icons.CROSSWORD),
        GameType.matching: GameLabel(N_("Matching"), icons.MATCHING),
        GameType.quiz: GameLabel(N_("Quiz"), icons.QUIZ),
        GameType.fill_gaps: GameLabel(N_("Fill the Gaps"), icons.FILL_GAPS),
        GameType.memory: GameLabel(N_("Memory"), icons.MEMORY),
    }
)

SUBTYPE_LABELS: Final[Mapping[str, GameLabel]] = MappingProxyType(
    {
        CrosswordLayout.freeform: GameLabel(
            N_("Freeform"), icons.CROSSWORD_FREEFORM
        ),
        CrosswordLayout.codeword: GameLabel(
            N_("Codeword"), icons.CROSSWORD_CODEWORD
        ),
        CrosswordLayout.blocked_grid: GameLabel(
            N_("Blocked Grid"), icons.CROSSWORD_BLOCKED_GRID
        ),
        MatchingLayout.side_by_side: GameLabel(
            N_("Side by Side"), icons.MATCHING_SIDE_BY_SIDE
        ),
        MatchingLayout.pile: GameLabel(N_("Pile"), icons.MATCHING_PILE),
        MatchingLayout.categories: GameLabel(
            N_("Categories"), icons.MATCHING_CATEGORIES
        ),
    }
)


def find_game_icon(game_type: GameType, subtype: str | None) -> icons.IconName:
    """The subtype's own icon when it has one, as in the editor's menus."""
    if subtype is not None and subtype in SUBTYPE_LABELS:
        return SUBTYPE_LABELS[subtype].icon
    return GAME_LABELS[game_type].icon
