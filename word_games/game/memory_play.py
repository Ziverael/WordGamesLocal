"""Playing a memory game from its public content.

The player never holds the pairs. Turning two cards makes a try, and
whether they match is asked of the sealed key, outside this module:
`settle_try` takes the answer. Until it comes no other card can be turned.
Cards that do not match stay up for a look, and turn back when the next
card is turned or the player has had time to see them.

The public content comes from an imported file, so it is validated again.
"""

import random
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Final, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)

from word_games.error import InvalidGameContentError
from word_games.game.grid import GridSize
from word_games.game.memory import (
    MAX_PAIRS,
    MIN_PAIRS,
    CardFace,
    MemoryVariant,
)
from word_games.game.model import (
    Answer,
    ItemId,
    PublicContent,
    raise_if_duplicated_item_ids,
)
from word_games.i18n import gettext as _
from word_games.picture import PictureName


_CARDS_IN_A_TRY: Final = 2


class MemoryCard(CardFace):
    item_id: ItemId


class MemoryBoard(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    variant: MemoryVariant
    shuffled: bool = False
    cards: list[MemoryCard] = Field(
        min_length=2 * MIN_PAIRS, max_length=2 * MAX_PAIRS
    )

    @model_validator(mode="after")
    def _cards_make_pairs(self) -> Self:
        raise_if_duplicated_item_ids(card.item_id for card in self.cards)
        if len(self.cards) % 2:
            msg = "A card has no partner."
            raise ValueError(msg)
        return self


@dataclass(frozen=True)
class MemoryAttempt:
    """`partners` holds the pairs found, under both of their cards."""

    cards: tuple[MemoryCard, ...] = ()
    turned: tuple[ItemId, ...] = ()
    missed: bool = False
    partners: Mapping[ItemId, ItemId] = field(default_factory=dict)
    tries: int = 0


def load_board(content: PublicContent) -> MemoryBoard:
    try:
        return MemoryBoard.model_validate(content)
    except ValidationError as error:
        msg = _("This memory game cannot be played: its cards are not valid.")
        raise InvalidGameContentError(msg) from error


def list_board_pictures(board: MemoryBoard) -> frozenset[PictureName]:
    return frozenset(
        card.picture for card in board.cards if card.picture is not None
    )


def start_attempt(board: MemoryBoard) -> MemoryAttempt:
    cards = (
        random.sample(board.cards, k=len(board.cards))
        if board.shuffled
        else board.cards
    )
    return MemoryAttempt(cards=tuple(cards))


def turn_card(attempt: MemoryAttempt, card: ItemId) -> MemoryAttempt:
    """Ignored for a card already up and while a try waits for its answer."""
    if is_try_complete(attempt) or card in attempt.partners:
        return attempt
    if attempt.missed:
        attempt = turn_back(attempt)
    if card in attempt.turned:
        return attempt
    turned = (*attempt.turned, card)
    return replace(
        attempt,
        turned=turned,
        tries=attempt.tries + (len(turned) == _CARDS_IN_A_TRY),
    )


def is_try_complete(attempt: MemoryAttempt) -> bool:
    """Two cards are up and not yet compared."""
    return len(attempt.turned) == _CARDS_IN_A_TRY and not attempt.missed


def settle_try(attempt: MemoryAttempt, *, matches: bool) -> MemoryAttempt:
    if not is_try_complete(attempt):
        return attempt
    if not matches:
        return replace(attempt, missed=True)
    first, second = attempt.turned
    return replace(
        attempt,
        turned=(),
        partners={**attempt.partners, first: second, second: first},
    )


def turn_back(attempt: MemoryAttempt) -> MemoryAttempt:
    return replace(attempt, turned=(), missed=False)


def cancel_try(attempt: MemoryAttempt) -> MemoryAttempt:
    """A try that could not be compared does not count."""
    if not is_try_complete(attempt):
        return attempt
    return replace(attempt, turned=(), tries=attempt.tries - 1)


def count_pairs(attempt: MemoryAttempt) -> int:
    return len(attempt.cards) // 2


def count_found_pairs(attempt: MemoryAttempt) -> int:
    return len(attempt.partners) // 2


def has_progress(attempt: MemoryAttempt) -> bool:
    return bool(attempt.tries or attempt.turned)


def beats_record(seconds: int, record: int | None) -> bool:
    """The first time every pair is found sets the record."""
    return record is None or seconds < record


def compare_with_record(seconds: int, record: int | None) -> float:
    """1 for the record or better, and less the slower the attempt was: a
    half when it took twice as long."""
    if record is None or seconds <= record:
        return 1
    return record / seconds


def read_pairs(attempt: MemoryAttempt) -> dict[ItemId, Answer]:
    """Under both cards, as the player cannot tell which of them the sealed
    key is written under; the other one is ignored when graded."""
    return dict(attempt.partners)


def move_cursor(
    place: int, offset: tuple[int, int], shape: GridSize, cards: int
) -> int:
    """Arrow keys stay on the grid and off the gaps of its last row."""
    row, column = divmod(place, shape.columns)
    row, column = row + offset[0], column + offset[1]
    target = row * shape.columns + column
    inside = 0 <= column < shape.columns and 0 <= target < cards
    return target if inside else place
