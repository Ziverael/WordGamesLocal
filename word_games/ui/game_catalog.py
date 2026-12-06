"""What a teacher can create: one tile per game, with subtypes if any.

A subtype's description is shown twice: as the tooltip of its tile in the
subtype menu, and under the editor's "I" button, so the teacher can check
what they picked without going back.
"""

from typing import Final, NamedTuple

from word_games.game.crossword import CrosswordLayout
from word_games.game.model import GameType
from word_games.i18n import gettext as _
from word_games.i18n import gettext_noop as N_
from word_games.ui import icons
from word_games.ui.game_labels import GAME_LABELS, SUBTYPE_LABELS


type GameSubtype = CrosswordLayout


class GameSelection(NamedTuple):
    game_type: GameType
    subtype: GameSubtype | None = None


class GameTile(NamedTuple):
    """`title` and `description` are untranslated; translated where shown."""

    title: str
    icon: icons.IconName
    selection: GameSelection
    subtypes: tuple["GameTile", ...] = ()
    description: str = ""


def _build_game_tile(
    game_type: GameType, subtypes: tuple[GameTile, ...] = ()
) -> GameTile:
    return GameTile(
        *GAME_LABELS[game_type], GameSelection(game_type), subtypes=subtypes
    )


def _build_crossword_tile(
    layout: CrosswordLayout, description: str
) -> GameTile:
    return GameTile(
        *SUBTYPE_LABELS[layout],
        GameSelection(GameType.crossword, layout),
        description=description,
    )


GAME_TILES: Final[tuple[GameTile, ...]] = (
    _build_game_tile(
        GameType.crossword,
        subtypes=(
            _build_crossword_tile(
                CrosswordLayout.freeform,
                N_(
                    "Words cross wherever they share a letter, and unused cells"
                    " stay hidden. Every word has its own clue, and you choose"
                    " the order of the numbers."
                ),
            ),
            _build_crossword_tile(
                CrosswordLayout.codeword,
                N_(
                    "No clues: every letter is replaced by a number, and the same"
                    " letter always gets the same number. You give away a few"
                    " letters to start with; the student works out the rest."
                ),
            ),
            _build_crossword_tile(
                CrosswordLayout.blocked_grid,
                N_(
                    "A classic printed crossword: every empty cell is a black"
                    " block. Numbers follow the grid in reading order, and a word"
                    " across and a word down that start in the same cell share"
                    " a number. Every word needs a clue."
                ),
            ),
        ),
    ),
    _build_game_tile(GameType.matching),
    _build_game_tile(GameType.quiz),
    _build_game_tile(GameType.fill_gaps),
    _build_game_tile(GameType.memory),
)


def describe_selection(selection: GameSelection) -> str:
    """Translated: "Crossword: Codeword"."""
    game = next(
        tile
        for tile in GAME_TILES
        if tile.selection.game_type == selection.game_type
    )
    subtype_titles = [
        _(tile.title) for tile in game.subtypes if tile.selection == selection
    ]
    return ": ".join([_(game.title), *subtype_titles])


def find_description(selection: GameSelection) -> str:
    return next(
        (
            tile.description
            for game in GAME_TILES
            for tile in (game, *game.subtypes)
            if tile.selection == selection
        ),
        "",
    )
