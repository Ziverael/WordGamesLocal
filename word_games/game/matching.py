"""Matching: cards that each belong to exactly one target.

Every layout is the same game underneath. In `side_by_side` and `pile` a
target has one card, so they are pairs; in `categories` a target is
a category and may have many.

The student gets the targets and the cards, mixed and only then numbered:
neither the order nor the number of a card tells where it belongs. The
sealed answer of a card is the number of its target. Two cards that look the
same would be impossible to tell apart, so every text is there once.
"""

import secrets
import unicodedata
from collections import Counter
from collections.abc import Iterable
from enum import StrEnum, auto
from typing import Annotated, Final, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StringConstraints,
    model_validator,
)

from word_games.game.model import SplitContent


MIN_TARGETS: Final = 2
MAX_PAIRS: Final = 30
MAX_CATEGORIES: Final = 10
MAX_CARDS: Final = 60
MAX_MATCHING_TEXT_LENGTH: Final = 100

type MatchingText = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=MAX_MATCHING_TEXT_LENGTH,
    ),
]


class MatchingLayout(StrEnum):
    side_by_side = auto()
    pile = auto()
    categories = auto()


class CheckMode(StrEnum):
    """`at_once` sends a card placed wrong back to the pile. A layout
    without a pile is always checked at the end."""

    at_end = auto()
    at_once = auto()


def find_repeated_text(texts: Iterable[str]) -> str | None:
    """Compared as they look: spaces around and between do not count."""
    counts = Counter(
        unicodedata.normalize("NFKC", " ".join(text.split())) for text in texts
    )
    return next((text for text, count in counts.items() if count > 1), None)


def count_allowed_targets(layout: MatchingLayout) -> int:
    return MAX_CATEGORIES if layout is MatchingLayout.categories else MAX_PAIRS


class MatchingGroup(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    target: MatchingText
    cards: list[MatchingText] = Field(min_length=1, max_length=MAX_CARDS)


class Matching(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    layout: MatchingLayout
    checking: CheckMode = CheckMode.at_end
    groups: list[MatchingGroup] = Field(
        min_length=MIN_TARGETS, max_length=MAX_PAIRS
    )

    @model_validator(mode="after")
    def _groups_fit_the_layout(self) -> Self:
        if len(self.groups) > count_allowed_targets(self.layout):
            msg = "There are too many targets for this layout."
            raise ValueError(msg)
        if self.layout is not MatchingLayout.categories and any(
            len(group.cards) != 1 for group in self.groups
        ):
            msg = "Only a category has more than one card."
            raise ValueError(msg)
        if sum(len(group.cards) for group in self.groups) > MAX_CARDS:
            msg = f"There can be at most {MAX_CARDS} cards."
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _texts_differ(self) -> Self:
        targets = [group.target for group in self.groups]
        cards = [card for group in self.groups for card in group.cards]
        if find_repeated_text(targets) or find_repeated_text(cards):
            msg = "Two targets or two cards look the same."
            raise ValueError(msg)
        return self

    def split_answers(self) -> SplitContent:
        belongings = [
            (card, f"t{number}")
            for number, group in enumerate(self.groups, start=1)
            for card in group.cards
        ]
        mixed = secrets.SystemRandom().sample(belongings, k=len(belongings))
        targets: list[JsonValue] = [
            {"item_id": f"t{number}", "text": group.target}
            for number, group in enumerate(self.groups, start=1)
        ]
        cards: list[JsonValue] = [
            {"item_id": f"c{number}", "text": card}
            for number, (card, _target) in enumerate(mixed, start=1)
        ]
        return SplitContent(
            public={
                "layout": self.layout.value,
                "checking": self.checking.value,
                "targets": targets,
                "cards": cards,
            },
            answer_key={
                f"c{number}": target
                for number, (_card, target) in enumerate(mixed, start=1)
            },
        )
