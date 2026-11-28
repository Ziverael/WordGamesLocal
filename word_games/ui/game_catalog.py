"""What a teacher can create: one tile per game, with subtypes if any.

A subtype's description is shown twice: as the tooltip of its tile in the
subtype menu, and under the editor's "I" button, so the teacher can check
what they picked without going back.
"""

from typing import Final, NamedTuple

from word_games.game.crossword import CrosswordLayout
from word_games.game.model import GameType
from word_games.ui import icons


type GameSubtype = CrosswordLayout


class GameSelection(NamedTuple):
    game_type: GameType
    subtype: GameSubtype | None = None


class GameTile(NamedTuple):
    title: str
    icon: icons.IconName
    selection: GameSelection
    subtypes: tuple["GameTile", ...] = ()
    description: str = ""


def _build_crossword_tile(
    title: str, icon: icons.IconName, layout: CrosswordLayout, description: str
) -> GameTile:
    return GameTile(
        title,
        icon,
        GameSelection(GameType.crossword, layout),
        description=description,
    )


GAME_TILES: Final[tuple[GameTile, ...]] = (
    GameTile(
        "Crossword",
        icons.CROSSWORD,
        GameSelection(GameType.crossword),
        subtypes=(
            _build_crossword_tile(
                "Freeform",
                icons.CROSSWORD_FREEFORM,
                CrosswordLayout.freeform,
                "Words cross wherever they share a letter, and unused cells"
                " stay hidden. Every word has its own clue, and you choose"
                " the order of the numbers.",
            ),
            _build_crossword_tile(
                "Codeword",
                icons.CROSSWORD_CODEWORD,
                CrosswordLayout.codeword,
                "No clues: every letter is replaced by a number, and the same"
                " letter always gets the same number. You give away a few"
                " letters to start with; the student works out the rest.",
            ),
            _build_crossword_tile(
                "Blocked Grid",
                icons.CROSSWORD_BLOCKED_GRID,
                CrosswordLayout.blocked_grid,
                "A classic printed crossword: every empty cell is a black"
                " block. Numbers follow the grid in reading order, and a word"
                " across and a word down that start in the same cell share"
                " a number. Every word needs a clue.",
            ),
        ),
    ),
    GameTile("Matching", icons.MATCHING, GameSelection(GameType.matching)),
    GameTile("Quiz", icons.QUIZ, GameSelection(GameType.quiz)),
    GameTile(
        "Fill the Gaps", icons.FILL_GAPS, GameSelection(GameType.fill_gaps)
    ),
    GameTile("Memory", icons.MEMORY, GameSelection(GameType.memory)),
)


def describe_selection(selection: GameSelection) -> str:
    game = next(
        tile
        for tile in GAME_TILES
        if tile.selection.game_type == selection.game_type
    )
    subtype_titles = [
        tile.title for tile in game.subtypes if tile.selection == selection
    ]
    return ": ".join([game.title, *subtype_titles])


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
