"""Filling gaps from the public content, which holds no answers.

It comes from an imported file, so it is validated again here.

A sentence is shown in chunks: pieces of text and gaps with no space
between them, such as a gap and the full stop after it. Lines break between
chunks, never inside one.
"""

import re
from collections.abc import Mapping
from enum import StrEnum, auto
from typing import Final, NamedTuple, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)

from word_games.error import InvalidGameContentError
from word_games.game.fill_gaps import (
    MAX_GAPS,
    MAX_SENTENCES,
    Segment,
    gap_id,
)
from word_games.game.model import (
    GameEntry,
    ItemId,
    PublicContent,
    raise_if_duplicated_item_ids,
)
from word_games.i18n import gettext as _


# A longer run of characters is broken, so that it cannot leave the screen.
_MAX_PIECE_LENGTH: Final = 30

type GapTexts = Mapping[ItemId, str]


class TextPiece(NamedTuple):
    text: str


class GapPiece(NamedTuple):
    gap: ItemId


type Chunk = tuple[TextPiece | GapPiece, ...]


class GapMark(StrEnum):
    correct = auto()
    wrong = auto()
    empty = auto()


class OpenSentence(GameEntry):
    segments: list[Segment] = Field(min_length=2, max_length=MAX_GAPS + 1)


class GapExercise(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    sentences: list[OpenSentence] = Field(
        min_length=1, max_length=MAX_SENTENCES
    )
    case_sensitive: bool = False

    @model_validator(mode="after")
    def _gaps_can_be_told_apart(self) -> Self:
        gaps = list_gaps(self)
        raise_if_duplicated_item_ids(gaps)
        if len(gaps) > MAX_GAPS:
            msg = f"There can be at most {MAX_GAPS} gaps."
            raise ValueError(msg)
        return self


def load_exercise(content: PublicContent) -> GapExercise:
    try:
        return GapExercise.model_validate(content)
    except ValidationError as error:
        msg = _("This game cannot be played: its sentences are not valid.")
        raise InvalidGameContentError(msg) from error


def list_gaps(exercise: GapExercise) -> list[ItemId]:
    return [
        gap_id(sentence.item_id, index)
        for sentence in exercise.sentences
        for index in range(len(sentence.segments) - 1)
    ]


def split_into_chunks(sentence: OpenSentence) -> list[Chunk]:
    chunks: list[list[TextPiece | GapPiece]] = [[]]
    for index, segment in enumerate(sentence.segments):
        if index:
            chunks[-1].append(GapPiece(gap_id(sentence.item_id, index - 1)))
        for part in re.findall(rf"\s+|\S{{1,{_MAX_PIECE_LENGTH}}}", segment):
            if part.isspace():
                chunks.append([])
                continue
            if chunks[-1] and _is_long(chunks[-1][-1]):
                chunks.append([])
            chunks[-1].append(TextPiece(part))
    return [tuple(chunk) for chunk in chunks if chunk]


def _is_long(piece: TextPiece | GapPiece) -> bool:
    return isinstance(piece, TextPiece) and len(piece.text) == _MAX_PIECE_LENGTH


def count_empty_gaps(exercise: GapExercise, texts: GapTexts) -> int:
    return sum(not texts.get(gap, "").strip() for gap in list_gaps(exercise))


def has_progress(texts: GapTexts) -> bool:
    return any(text.strip() for text in texts.values())


def mark_gap(gap: ItemId, text: str, correct: frozenset[ItemId]) -> GapMark:
    if gap in correct:
        return GapMark.correct
    return GapMark.wrong if text.strip() else GapMark.empty
