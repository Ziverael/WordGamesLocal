"""Memory: cards lie face down and the player finds the pairs.

A pair is the same word twice, two words that belong together (a synonym,
another form of a verb) or a word and a picture.

The exported cards must not tell which two make a pair. Each card gets a
random id when the game is exported, and the sealed answer of a pair's
first card is the id of its second. The cards are exported shuffled, or in
the order the teacher laid them out, never pair by pair.

Pictures are named after their content (see `word_games.picture`) and
are kept once in the game file, not on every card.
"""

import secrets
from collections import Counter
from enum import StrEnum, auto
from math import ceil, isqrt, sqrt
from typing import Annotated, Final, NamedTuple, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    NonNegativeInt,
    PositiveInt,
    StringConstraints,
    model_validator,
)

from word_games.game.model import ItemId, SplitContent
from word_games.picture import PictureName


MIN_PAIRS: Final = 2
MAX_PAIRS: Final = 50
MAX_CARD_TEXT_LENGTH: Final = 60
_ID_BYTES: Final = 8
# A full rectangle longer than this looks worse than a square with gaps.
_MAX_GRID_RATIO: Final = 2

type CardText = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=MAX_CARD_TEXT_LENGTH
    ),
]


class MemoryVariant(StrEnum):
    same_word = auto()
    two_words = auto()
    word_and_picture = auto()


class CardOrder(StrEnum):
    random = auto()
    random_always = auto()
    manual = auto()


class GridShape(NamedTuple):
    rows: PositiveInt
    columns: PositiveInt


def choose_grid(cards: PositiveInt) -> GridShape:
    """A square when the number of cards allows it, else the full rectangle
    closest to one, else a near square with gaps in its last row."""
    side = isqrt(cards)
    rows = next(rows for rows in range(side, 0, -1) if cards % rows == 0)
    columns = cards // rows
    if columns <= rows * _MAX_GRID_RATIO:
        return GridShape(rows, columns)
    columns = ceil(sqrt(cards))
    return GridShape(ceil(cards / columns), columns)


class CardFace(BaseModel):
    """What a card shows: a text or a picture."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    text: CardText | None = None
    picture: PictureName | None = None

    @model_validator(mode="after")
    def _shows_one_thing(self) -> Self:
        if (self.text is None) == (self.picture is None):
            msg = "A card shows either a text or a picture."
            raise ValueError(msg)
        return self


class MemoryPair(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    first: CardFace
    second: CardFace


class Memory(BaseModel):
    """`positions` is a manual layout: the cards in reading order, numbered
    pair by pair, so cards 0 and 1 are the first pair."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    variant: MemoryVariant
    order: CardOrder = CardOrder.random
    pairs: list[MemoryPair] = Field(min_length=MIN_PAIRS, max_length=MAX_PAIRS)
    positions: list[NonNegativeInt] = Field(default_factory=list)

    @model_validator(mode="after")
    def _pairs_match_variant(self) -> Self:
        for pair in self.pairs:
            if not _matches_variant(pair, self.variant):
                msg = f"A pair does not match the variant {self.variant}."
                raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _pairs_cannot_be_confused(self) -> Self:
        """A face in two pairs would have two right partners."""
        faces = Counter(
            face for pair in self.pairs for face in {pair.first, pair.second}
        )
        if any(count > 1 for count in faces.values()):
            msg = "The same card is in more than one pair."
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _manual_layout_places_every_card_once(self) -> Self:
        expected = (
            list(range(2 * len(self.pairs)))
            if self.order is CardOrder.manual
            else []
        )
        if sorted(self.positions) != expected:
            msg = "A manual layout, and only that, places every card once."
            raise ValueError(msg)
        return self

    def split_answers(self) -> SplitContent:
        faces = [face for pair in self.pairs for face in _list_faces(pair)]
        ids = _draw_ids(len(faces))
        positions = self.positions or secrets.SystemRandom().sample(
            range(len(faces)), k=len(faces)
        )
        cards: list[JsonValue] = [
            {
                "item_id": ids[position],
                **faces[position].model_dump(mode="json", exclude_none=True),
            }
            for position in positions
        ]
        return SplitContent(
            public={
                "variant": self.variant.value,
                "shuffled": self.order is CardOrder.random_always,
                "cards": cards,
            },
            answer_key=dict(zip(ids[::2], ids[1::2], strict=True)),
        )


def _matches_variant(pair: MemoryPair, variant: MemoryVariant) -> bool:
    match variant:
        case MemoryVariant.same_word:
            return pair.first.text is not None and pair.first == pair.second
        case MemoryVariant.two_words:
            return (
                None not in (pair.first.text, pair.second.text)
                and pair.first != pair.second
            )
        case MemoryVariant.word_and_picture:
            return None not in (pair.first.text, pair.second.picture)


def _list_faces(pair: MemoryPair) -> tuple[CardFace, CardFace]:
    return pair.first, pair.second


def _draw_ids(count: int) -> list[ItemId]:
    ids: dict[ItemId, None] = {}
    while len(ids) < count:
        ids[secrets.token_hex(_ID_BYTES)] = None
    return list(ids)
