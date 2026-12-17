"""Game Factory.

Adding a game: implement the `Game` protocol in a Pydantic model and register
its `model_validate` below. A test guards that every `GameType` is registered.
"""

from collections.abc import Callable, Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from pydantic import ValidationError

from word_games.error import InvalidGameContentError
from word_games.game.crossword import Crossword, CrosswordLayout
from word_games.game.fill_gaps import FillGaps
from word_games.game.matching import Matching, MatchingLayout
from word_games.game.memory import Memory
from word_games.game.model import GameType, PublicContent
from word_games.game.protocol import Game
from word_games.game.quiz import Quiz
from word_games.i18n import gettext as _


type GameBuilder = Callable[[object], Game]

# The games that name their layout in their public content.
_LAYOUTS: Final[Mapping[GameType, type[StrEnum]]] = MappingProxyType(
    {
        GameType.crossword: CrosswordLayout,
        GameType.matching: MatchingLayout,
    }
)

GAME_BUILDERS: Final[Mapping[GameType, GameBuilder]] = MappingProxyType(
    {
        GameType.crossword: Crossword.model_validate,
        GameType.matching: Matching.model_validate,
        GameType.quiz: Quiz.model_validate,
        GameType.fill_gaps: FillGaps.model_validate,
        GameType.memory: Memory.model_validate,
    }
)


def create_game(game_type: GameType, authored_content: object) -> Game:
    build = GAME_BUILDERS[game_type]
    try:
        return build(authored_content)
    except ValidationError as error:
        msg = _("Invalid content for game {game_type}.").format(
            game_type=game_type
        )
        raise InvalidGameContentError(msg) from error


def find_subtype(game_type: GameType, content: PublicContent) -> str | None:
    """The content of an imported file is untrusted, so an unknown layout
    counts as none."""
    layouts = _LAYOUTS.get(game_type)
    layout = content.get("layout")
    if layouts and isinstance(layout, str) and layout in set(layouts):
        return layout
    return None
