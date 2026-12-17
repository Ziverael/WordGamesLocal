"""Editing rules for a matching game a teacher is writing.

A group is a target with its cards: a pair has one card, a category any
number. Whatever is left wholly empty is ignored when the game is saved, so
a spare row does no harm; a group that is only partly written is refused.
Keys name groups and cards for as long as they are in the draft.
"""

from dataclasses import dataclass, replace
from typing import Final, NamedTuple

from word_games.error import MatchingEditError
from word_games.game.matching import (
    MAX_CARDS,
    MAX_MATCHING_TEXT_LENGTH,
    MIN_TARGETS,
    CheckMode,
    Matching,
    MatchingGroup,
    MatchingLayout,
    count_allowed_targets,
    find_repeated_text,
)
from word_games.i18n import gettext as _


_STARTING_PAIRS: Final = 4
_STARTING_CATEGORIES: Final = 2
_STARTING_CATEGORY_CARDS: Final = 3

type GroupKey = int
type CardKey = int


class DraftCard(NamedTuple):
    key: CardKey
    text: str = ""


@dataclass(frozen=True)
class DraftGroup:
    key: GroupKey
    target: str = ""
    cards: tuple[DraftCard, ...] = (DraftCard(0),)


@dataclass(frozen=True)
class MatchingDraft:
    layout: MatchingLayout
    checking: CheckMode = CheckMode.at_end
    groups: tuple[DraftGroup, ...] = ()


def start_draft(layout: MatchingLayout) -> MatchingDraft:
    count = (
        _STARTING_CATEGORIES
        if layout is MatchingLayout.categories
        else _STARTING_PAIRS
    )
    return MatchingDraft(
        layout, groups=tuple(_start_group(layout, key) for key in range(count))
    )


def has_pile(layout: MatchingLayout) -> bool:
    return layout is not MatchingLayout.side_by_side


def set_checking(draft: MatchingDraft, checking: CheckMode) -> MatchingDraft:
    return replace(draft, checking=checking)


def add_group(draft: MatchingDraft) -> MatchingDraft:
    limit = count_allowed_targets(draft.layout)
    if len(draft.groups) >= limit:
        msg = (
            _("There can be at most {count} categories.")
            if draft.layout is MatchingLayout.categories
            else _("There can be at most {count} pairs.")
        ).format(count=limit)
        raise MatchingEditError(msg)
    key = max((group.key for group in draft.groups), default=-1) + 1
    return replace(
        draft, groups=(*draft.groups, _start_group(draft.layout, key))
    )


def remove_group(draft: MatchingDraft, key: GroupKey) -> MatchingDraft:
    return replace(
        draft, groups=tuple(group for group in draft.groups if group.key != key)
    )


def set_target(draft: MatchingDraft, key: GroupKey, text: str) -> MatchingDraft:
    return _change_group(draft, replace(find_group(draft, key), target=text))


def add_card(draft: MatchingDraft, key: GroupKey) -> MatchingDraft:
    if sum(len(group.cards) for group in draft.groups) >= MAX_CARDS:
        msg = _("There can be at most {count} cards.").format(count=MAX_CARDS)
        raise MatchingEditError(msg)
    group = find_group(draft, key)
    card = DraftCard(max((card.key for card in group.cards), default=-1) + 1)
    return _change_group(draft, replace(group, cards=(*group.cards, card)))


def remove_card(
    draft: MatchingDraft, key: GroupKey, card_key: CardKey
) -> MatchingDraft:
    group = find_group(draft, key)
    left = tuple(card for card in group.cards if card.key != card_key)
    return _change_group(draft, replace(group, cards=left))


def set_card(
    draft: MatchingDraft, key: GroupKey, card_key: CardKey, text: str
) -> MatchingDraft:
    group = find_group(draft, key)
    cards = tuple(
        card._replace(text=text) if card.key == card_key else card
        for card in group.cards
    )
    return _change_group(draft, replace(group, cards=cards))


def find_group(draft: MatchingDraft, key: GroupKey) -> DraftGroup:
    return next(group for group in draft.groups if group.key == key)


def build_matching(draft: MatchingDraft) -> Matching:
    written = [
        (number, group)
        for number, group in enumerate(draft.groups, start=1)
        if _is_written(group)
    ]
    for number, group in written:
        _raise_if_incomplete(draft.layout, number, group)
    if len(written) < MIN_TARGETS:
        msg = (
            _("Write at least {count} categories.")
            if draft.layout is MatchingLayout.categories
            else _("Write at least {count} pairs.")
        ).format(count=MIN_TARGETS)
        raise MatchingEditError(msg)
    groups = [group for _number, group in written]
    _raise_if_repeated([group.target for group in groups])
    _raise_if_repeated(
        [card for group in groups for card in _list_texts(group)]
    )
    return Matching(
        layout=draft.layout,
        checking=draft.checking if has_pile(draft.layout) else CheckMode.at_end,
        groups=[
            MatchingGroup(target=group.target, cards=_list_texts(group))
            for group in groups
        ],
    )


def reopen_matching(game: Matching) -> MatchingDraft:
    return MatchingDraft(
        game.layout,
        game.checking,
        tuple(
            DraftGroup(
                key,
                group.target,
                tuple(
                    DraftCard(card_key, text)
                    for card_key, text in enumerate(group.cards)
                ),
            )
            for key, group in enumerate(game.groups)
        ),
    )


def _start_group(layout: MatchingLayout, key: GroupKey) -> DraftGroup:
    count = (
        _STARTING_CATEGORY_CARDS if layout is MatchingLayout.categories else 1
    )
    return DraftGroup(
        key, cards=tuple(DraftCard(card) for card in range(count))
    )


def _change_group(draft: MatchingDraft, changed: DraftGroup) -> MatchingDraft:
    return replace(
        draft,
        groups=tuple(
            changed if group.key == changed.key else group
            for group in draft.groups
        ),
    )


def _list_texts(group: DraftGroup) -> list[str]:
    return [card.text.strip() for card in group.cards if card.text.strip()]


def _is_written(group: DraftGroup) -> bool:
    return bool(group.target.strip() or _list_texts(group))


def _raise_if_incomplete(
    layout: MatchingLayout, number: int, group: DraftGroup
) -> None:
    texts = _list_texts(group)
    is_category = layout is MatchingLayout.categories
    if not (group.target.strip() and texts):
        if not is_category:
            msg = _("Pair {number} needs both its sides.")
        elif texts:
            msg = _("Category {number} needs a name.")
        else:
            msg = _("Category {number} has no cards.")
        raise MatchingEditError(msg.format(number=number))
    if any(
        len(text) > MAX_MATCHING_TEXT_LENGTH
        for text in (group.target.strip(), *texts)
    ):
        msg = (
            _("Category {number}: a text can have at most {count} characters.")
            if is_category
            else _("Pair {number}: a text can have at most {count} characters.")
        ).format(number=number, count=MAX_MATCHING_TEXT_LENGTH)
        raise MatchingEditError(msg)


def _raise_if_repeated(texts: list[str]) -> None:
    repeated = find_repeated_text(texts)
    if repeated is not None:
        msg = _(
            "“{text}” is written twice. The student could not tell which is"
            " which."
        ).format(text=repeated)
        raise MatchingEditError(msg)
