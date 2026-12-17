"""Playing a matching game from its public content.

The player never holds the answers. A card waits in the pile until it is
placed at a target, and can be moved, swapped or taken back until it is
settled. In a side-by-side game the pile is the right column.

Checked at once, a right card is settled and a wrong one goes under the
pile. Every card ends up right that way, so the score is what was right at
the first try: `read_answers` gives the first target of each card.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)

from word_games.error import InvalidGameContentError
from word_games.game.matching import (
    MAX_CARDS,
    MAX_PAIRS,
    MIN_TARGETS,
    CheckMode,
    MatchingLayout,
    MatchingText,
)
from word_games.game.model import (
    GameEntry,
    ItemId,
    PublicContent,
    raise_if_duplicated_item_ids,
)
from word_games.i18n import gettext as _


class MatchingItem(GameEntry):
    text: MatchingText


class MatchingSheet(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    layout: MatchingLayout
    checking: CheckMode = CheckMode.at_end
    targets: list[MatchingItem] = Field(
        min_length=MIN_TARGETS, max_length=MAX_PAIRS
    )
    cards: list[MatchingItem] = Field(
        min_length=MIN_TARGETS, max_length=MAX_CARDS
    )

    @model_validator(mode="after")
    def _item_ids_are_unique(self) -> Self:
        raise_if_duplicated_item_ids(
            item.item_id for item in (*self.targets, *self.cards)
        )
        return self

    @model_validator(mode="after")
    def _pairs_are_even(self) -> Self:
        if self.takes_one_card and len(self.cards) != len(self.targets):
            msg = "Every target of a pair needs its card."
            raise ValueError(msg)
        return self

    @property
    def takes_one_card(self) -> bool:
        return self.layout is not MatchingLayout.categories

    @property
    def checks_at_once(self) -> bool:
        return (
            self.checking is CheckMode.at_once
            and self.layout is not MatchingLayout.side_by_side
        )


@dataclass(frozen=True)
class MatchingAttempt:
    """`pile` starts with its top card. `placed` keeps the order in which
    cards came to their targets."""

    pile: tuple[ItemId, ...] = ()
    placed: Mapping[ItemId, ItemId] = field(default_factory=dict)
    settled: frozenset[ItemId] = frozenset()
    first_tries: Mapping[ItemId, ItemId] = field(default_factory=dict)


def load_matching(content: PublicContent) -> MatchingSheet:
    try:
        return MatchingSheet.model_validate(content)
    except ValidationError as error:
        msg = _("This game cannot be played: its cards are not valid.")
        raise InvalidGameContentError(msg) from error


def start_attempt(sheet: MatchingSheet) -> MatchingAttempt:
    return MatchingAttempt(pile=tuple(card.item_id for card in sheet.cards))


def list_placed(attempt: MatchingAttempt, target: ItemId) -> list[ItemId]:
    return [card for card, place in attempt.placed.items() if place == target]


def place_card(
    sheet: MatchingSheet, attempt: MatchingAttempt, card: ItemId, target: ItemId
) -> MatchingAttempt:
    """Where only one card fits, the one already there changes places with
    the new one, or goes on top of the pile."""
    former = attempt.placed.get(card)
    if card in attempt.settled or former == target:
        return attempt
    occupant = (
        next(iter(list_placed(attempt, target)), None)
        if sheet.takes_one_card
        else None
    )
    if occupant in attempt.settled:
        return attempt
    placed = {
        other: place
        for other, place in attempt.placed.items()
        if other not in {card, occupant}
    }
    pile = tuple(other for other in attempt.pile if other != card)
    if occupant is not None and former is not None:
        placed[occupant] = former
    elif occupant is not None:
        pile = (occupant, *pile)
    return replace(
        attempt,
        pile=pile,
        placed={**placed, card: target},
        first_tries={card: target, **attempt.first_tries},
    )


def take_back(attempt: MatchingAttempt, card: ItemId) -> MatchingAttempt:
    """On top of the pile, where it is at hand."""
    if card in attempt.settled or card not in attempt.placed:
        return attempt
    return replace(
        attempt,
        pile=(card, *attempt.pile),
        placed=_without(attempt.placed, card),
    )


def settle_card(
    attempt: MatchingAttempt,
    card: ItemId,
    *,
    right: bool,
) -> MatchingAttempt:
    """A wrong card goes under the pile, so another one comes first."""
    if card not in attempt.placed:
        return attempt
    if right:
        return replace(attempt, settled=attempt.settled | {card})
    return replace(
        attempt,
        pile=(*attempt.pile, card),
        placed=_without(attempt.placed, card),
    )


def turn_pile(attempt: MatchingAttempt, steps: int) -> MatchingAttempt:
    """Brings another card to the top: the next one, or with -1 the last."""
    if not attempt.pile:
        return attempt
    start = steps % len(attempt.pile)
    return replace(attempt, pile=(*attempt.pile[start:], *attempt.pile[:start]))


def read_answers(
    sheet: MatchingSheet, attempt: MatchingAttempt
) -> dict[ItemId, ItemId]:
    answers = attempt.first_tries if sheet.checks_at_once else attempt.placed
    return {card.item_id: answers.get(card.item_id, "") for card in sheet.cards}


def is_over(sheet: MatchingSheet, attempt: MatchingAttempt) -> bool:
    """Every card is settled. Otherwise the player may still change
    something, and ends the game."""
    return len(attempt.settled) == len(sheet.cards)


def has_progress(attempt: MatchingAttempt) -> bool:
    return bool(attempt.first_tries)


def _without(
    placed: Mapping[ItemId, ItemId], card: ItemId
) -> dict[ItemId, ItemId]:
    return {other: place for other, place in placed.items() if other != card}
