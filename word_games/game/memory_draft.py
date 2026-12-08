"""Editing rules for a memory game a teacher is writing.

A pair holds a word and, depending on the variant, its matching word or
picture. The draft keeps all three, so trying another variant loses
nothing; only what the variant uses is exported. An empty pair is ignored.

The manual layout names cards, not places. Cards that appear later, as more
pairs are written, join at the end, and cards of removed pairs drop out,
without moving the others.
"""

import random
from collections import Counter
from dataclasses import dataclass, field, replace
from typing import Final, NamedTuple

from word_games.error import MemoryEditError
from word_games.game.memory import (
    MAX_CARD_TEXT_LENGTH,
    MAX_PAIRS,
    MIN_PAIRS,
    CardFace,
    CardOrder,
    Memory,
    MemoryPair,
    MemoryVariant,
)
from word_games.i18n import gettext as _
from word_games.i18n import ngettext
from word_games.picture import PictureName


_STARTING_PAIRS: Final = 4

type PairKey = int


class CardKey(NamedTuple):
    pair: PairKey
    is_second: bool


@dataclass(frozen=True)
class DraftPair:
    key: PairKey
    word: str = ""
    match: str = ""
    picture: PictureName | None = None


@dataclass(frozen=True)
class MemoryDraft:
    variant: MemoryVariant = MemoryVariant.same_word
    order: CardOrder = CardOrder.random
    pairs: tuple[DraftPair, ...] = field(
        default_factory=lambda: tuple(
            DraftPair(key) for key in range(_STARTING_PAIRS)
        )
    )
    layout: tuple[CardKey, ...] = ()


def set_variant(draft: MemoryDraft, variant: MemoryVariant) -> MemoryDraft:
    return replace(draft, variant=variant)


def set_order(draft: MemoryDraft, order: CardOrder) -> MemoryDraft:
    """The first manual layout starts shuffled: pair beside pair, a layout
    the teacher forgot to change would give the game away."""
    changed = replace(draft, order=order)
    if order is CardOrder.manual and not draft.layout:
        return shuffle_layout(changed)
    return changed


def add_pair(draft: MemoryDraft) -> MemoryDraft:
    if len(draft.pairs) >= MAX_PAIRS:
        msg = _("A memory game can have at most {count} pairs.").format(
            count=MAX_PAIRS
        )
        raise MemoryEditError(msg)
    key = max((pair.key for pair in draft.pairs), default=-1) + 1
    return replace(draft, pairs=(*draft.pairs, DraftPair(key)))


def remove_pair(draft: MemoryDraft, key: PairKey) -> MemoryDraft:
    return replace(
        draft,
        pairs=tuple(pair for pair in draft.pairs if pair.key != key),
        layout=tuple(card for card in draft.layout if card.pair != key),
    )


def set_word(draft: MemoryDraft, key: PairKey, word: str) -> MemoryDraft:
    return _change_pair(draft, key, word=word)


def set_match(draft: MemoryDraft, key: PairKey, match: str) -> MemoryDraft:
    return _change_pair(draft, key, match=match)


def set_picture(
    draft: MemoryDraft, key: PairKey, picture: PictureName
) -> MemoryDraft:
    return _change_pair(draft, key, picture=picture)


def _change_pair(
    draft: MemoryDraft, key: PairKey, **changes: str
) -> MemoryDraft:
    return replace(
        draft,
        pairs=tuple(
            replace(pair, **changes) if pair.key == key else pair  # type: ignore[arg-type]
            for pair in draft.pairs
        ),
    )


def list_written_pairs(draft: MemoryDraft) -> tuple[DraftPair, ...]:
    return tuple(
        pair for pair in draft.pairs if not _is_empty(pair, draft.variant)
    )


def list_pictures(draft: MemoryDraft) -> frozenset[PictureName]:
    """The pictures the game uses, which are saved with it."""
    if draft.variant is not MemoryVariant.word_and_picture:
        return frozenset()
    return frozenset(
        pair.picture for pair in draft.pairs if pair.picture is not None
    )


def read_face(draft: MemoryDraft, card: CardKey) -> CardFace | None:
    """What the card shows so far, or None while nothing is written."""
    pair = next(pair for pair in draft.pairs if pair.key == card.pair)
    if card.is_second and draft.variant is MemoryVariant.word_and_picture:
        return CardFace(picture=pair.picture) if pair.picture else None
    shows_match = card.is_second and draft.variant is MemoryVariant.two_words
    text = (pair.match if shows_match else pair.word).strip()
    return CardFace(text=text[:MAX_CARD_TEXT_LENGTH]) if text else None


def arrange_cards(draft: MemoryDraft) -> tuple[CardKey, ...]:
    """Every card of the written pairs, in the manual layout's order."""
    present = [
        CardKey(pair.key, is_second)
        for pair in list_written_pairs(draft)
        for is_second in (False, True)
    ]
    placed = [card for card in draft.layout if card in present]
    return (*placed, *(card for card in present if card not in placed))


def swap_cards(draft: MemoryDraft, one: int, other: int) -> MemoryDraft:
    """By their places in `arrange_cards`."""
    cards = list(arrange_cards(draft))
    cards[one], cards[other] = cards[other], cards[one]
    return replace(draft, layout=tuple(cards))


def shuffle_layout(draft: MemoryDraft) -> MemoryDraft:
    cards = arrange_cards(draft)
    return replace(draft, layout=tuple(random.sample(cards, k=len(cards))))


def build_memory(draft: MemoryDraft) -> Memory:
    pairs = list_written_pairs(draft)
    if len(pairs) < MIN_PAIRS:
        msg = ngettext(
            "Write at least {count} pair before saving.",
            "Write at least {count} pairs before saving.",
            MIN_PAIRS,
        ).format(count=MIN_PAIRS)
        raise MemoryEditError(msg)
    for number, pair in enumerate(draft.pairs, start=1):
        if pair in pairs:
            _raise_if_incomplete(pair, number, draft.variant)
    _raise_if_confusing(draft)
    places = {
        card: place
        for place, card in enumerate(
            CardKey(pair.key, is_second)
            for pair in pairs
            for is_second in (False, True)
        )
    }
    return Memory(
        variant=draft.variant,
        order=draft.order,
        pairs=[_build_pair(draft, pair) for pair in pairs],
        positions=[places[card] for card in arrange_cards(draft)]
        if draft.order is CardOrder.manual
        else [],
    )


def reopen_memory(game: Memory) -> MemoryDraft:
    """The draft `build_memory` made the game from, without what the
    variant did not use."""
    return MemoryDraft(
        variant=game.variant,
        order=game.order,
        pairs=tuple(
            DraftPair(
                key,
                word=pair.first.text or "",
                match=(pair.second.text or "")
                if game.variant is MemoryVariant.two_words
                else "",
                picture=pair.second.picture,
            )
            for key, pair in enumerate(game.pairs)
        ),
        layout=tuple(
            CardKey(position // 2, is_second=bool(position % 2))
            for position in game.positions
        ),
    )


def _is_empty(pair: DraftPair, variant: MemoryVariant) -> bool:
    match variant:
        case MemoryVariant.same_word:
            return not pair.word.strip()
        case MemoryVariant.two_words:
            return not (pair.word.strip() or pair.match.strip())
        case MemoryVariant.word_and_picture:
            return not (pair.word.strip() or pair.picture)


def _raise_if_incomplete(
    pair: DraftPair, number: int, variant: MemoryVariant
) -> None:
    if not pair.word.strip():
        msg = _("Pair {number} needs a word.").format(number=number)
        raise MemoryEditError(msg)
    if variant is MemoryVariant.two_words and not pair.match.strip():
        msg = _("Pair {number} needs a matching word.").format(number=number)
        raise MemoryEditError(msg)
    if variant is MemoryVariant.word_and_picture and pair.picture is None:
        msg = _("Pair {number} needs a picture.").format(number=number)
        raise MemoryEditError(msg)
    texts = (
        (pair.word, pair.match)
        if variant is MemoryVariant.two_words
        else (pair.word,)
    )
    if any(len(text.strip()) > MAX_CARD_TEXT_LENGTH for text in texts):
        msg = _(
            "Pair {number} is too long: a card holds {count} characters."
        ).format(number=number, count=MAX_CARD_TEXT_LENGTH)
        raise MemoryEditError(msg)


def _raise_if_confusing(draft: MemoryDraft) -> None:
    """Two equal cards of different pairs would both look right. The two
    cards of one pair are equal only in the same-word variant."""
    sides = (
        (False,) if draft.variant is MemoryVariant.same_word else (False, True)
    )
    faces = Counter(
        read_face(draft, CardKey(pair.key, is_second))
        for pair in list_written_pairs(draft)
        for is_second in sides
    )
    repeated = next((face for face, count in faces.items() if count > 1), None)
    if repeated is None:
        return
    if repeated.text is None:
        msg = _("The same picture is used twice. Every card must differ.")
    else:
        msg = _("“{word}” is used twice. Every card must differ.").format(
            word=repeated.text
        )
    raise MemoryEditError(msg)


def _build_pair(draft: MemoryDraft, pair: DraftPair) -> MemoryPair:
    first = read_face(draft, CardKey(pair.key, is_second=False))
    second = read_face(draft, CardKey(pair.key, is_second=True))
    return MemoryPair.model_validate({"first": first, "second": second})
