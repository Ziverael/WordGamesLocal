"""Vocabulary shared by every game.

A game's authored content (written by a teacher) contains the answers.
Before export it is split into public content, which the student sees,
and an answer key, which is sealed (see `word_games.assignment.protection`).
"""

from collections import Counter
from collections.abc import Iterable
from enum import StrEnum, auto
from typing import Annotated, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, JsonValue


class GameType(StrEnum):
    crossword = auto()
    matching = auto()
    quiz = auto()
    fill_gaps = auto()
    memory = auto()


type ItemId = Annotated[
    str, Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
]
type Answer = str
type AnswerKey = dict[ItemId, Answer]
type PublicContent = dict[str, JsonValue]


class GameEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    item_id: ItemId


class AnswerRules(BaseModel):
    """How a player's answer is compared with the right one. A game sets
    the rules it needs; checking follows them without knowing the game.
    Kept with the sealed answers, so a new rule is a new field here."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    case_sensitive: bool = False


class SplitContent(NamedTuple):
    """`reveals_answers` lets the player see the right answer after a wrong
    one, which weakens their protection (see
    `word_games.assignment.protection`)."""

    public: PublicContent
    answer_key: AnswerKey
    rules: AnswerRules = AnswerRules()
    reveals_answers: bool = False


def raise_if_duplicated_item_ids(item_ids: Iterable[ItemId]) -> None:
    duplicates = [
        item_id for item_id, count in Counter(item_ids).items() if count > 1
    ]
    if duplicates:
        msg = f"Item ids must be unique, duplicated: {duplicates}."
        raise ValueError(msg)
