"""The assignment file exchanged between teacher and student.

Students import files they did not create, so every field is validated,
including the scrypt cost: unbounded parameters would let a crafted file
exhaust the student's memory.

Schema version 2 adds `progress`: the player's best score so far, written
into the file itself when a game is played to the end. Version 1 files have
none and load as not played yet. A game is completed once it has progress,
and perfect when the best score is every point the game gives.

Schema version 3 adds `effort` to the progress: how many tries and seconds
the best attempt took, for a game that measures them. It also adds
`pictures`, written into the file as Base64 text. One plain text file holds
the whole game: nothing to unpack, no path to follow and nothing a student
could start by mistake.

The rules answers are compared by, such as telling capital letters apart, and
`scrambled_answers`, only in a game whose teacher chose to show the right
answer after a wrong one (see `word_games.assignment.protection`).

Schema version 5 adds `sounds`, kept like pictures (see `word_games.clip`).
"""

from collections.abc import Mapping
from datetime import datetime
from enum import StrEnum, auto
from pathlib import Path
from types import MappingProxyType
from typing import Annotated, Final, Literal, NamedTuple, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    model_validator,
)

from word_games.clip import ClipName, EncodedClip
from word_games.game.model import AnswerRules, GameType, ItemId, PublicContent
from word_games.picture import EncodedPicture, PictureName


_MIN_SCRYPT_COST: Final = 2**10
_MAX_SCRYPT_COST: Final = 2**15
_MAX_PICTURES: Final = 100
_MAX_SOUNDS: Final = 30
SCHEMA_VERSION: Final = 5

type HexBytes = Annotated[str, Field(pattern=r"^([0-9a-f]{2})+$")]
type ScryptCost = Annotated[
    int, Field(ge=_MIN_SCRYPT_COST, le=_MAX_SCRYPT_COST)
]
type StudentAnswers = dict[ItemId, str]
type ScrambledAnswer = Annotated[str, Field(max_length=4000)]


class ScryptParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    n: ScryptCost = 2**14
    r: Annotated[int, Field(ge=1, le=8)] = 8
    p: Annotated[int, Field(ge=1, le=2)] = 1

    @model_validator(mode="after")
    def _cost_is_power_of_two(self) -> Self:
        if self.n & (self.n - 1):
            msg = "Scrypt cost must be a power of two."
            raise ValueError(msg)
        return self


class SealedAnswerKey(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    salt: HexBytes
    params: ScryptParams
    digests: dict[ItemId, HexBytes] = Field(min_length=1)
    rules: AnswerRules = Field(default_factory=AnswerRules)


class Effort(BaseModel):
    """What an attempt took, in a game where less is better."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tries: NonNegativeInt
    seconds: NonNegativeInt


class Progress(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    best: NonNegativeInt
    effort: Effort | None = None


class Assignment(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1, 2, 3, 4, 5] = SCHEMA_VERSION
    title: str = Field(min_length=1, max_length=200)
    game_type: GameType
    content: PublicContent
    answer_key: SealedAnswerKey
    scrambled_answers: dict[ItemId, ScrambledAnswer] = Field(
        default_factory=dict
    )
    pictures: dict[PictureName, EncodedPicture] = Field(
        default_factory=dict, max_length=_MAX_PICTURES
    )
    sounds: dict[ClipName, EncodedClip] = Field(
        default_factory=dict, max_length=_MAX_SOUNDS
    )
    progress: Progress | None = None
    created_at: datetime | None = None

    @property
    def total(self) -> int:
        return len(self.answer_key.digests)

    @model_validator(mode="after")
    def _best_score_fits_the_game(self) -> Self:
        if self.progress is not None and self.progress.best > self.total:
            msg = f"The best score cannot be above {self.total}."
            raise ValueError(msg)
        return self


class Score(NamedTuple):
    correct: NonNegativeInt
    total: NonNegativeInt


class Grading(NamedTuple):
    """`revealed` holds the right answers the player may see now."""

    correct: frozenset[ItemId]
    score: Score
    assignment: Assignment
    revealed: Mapping[ItemId, str] = MappingProxyType({})


class PlayStatus(StrEnum):
    not_played = auto()
    completed = auto()
    perfect = auto()


class SavedGame(NamedTuple):
    path: Path
    title: str
    game_type: GameType
    subtype: str | None
    saved_at: datetime
    best: int | None
    total: int
    status: PlayStatus
    effort: Effort | None = None


class SavedGameWithChecksum(NamedTuple):
    game: SavedGame
    checksum: str


class SavedGames(NamedTuple):
    games: list[SavedGame]
    unreadable: list[Path]
