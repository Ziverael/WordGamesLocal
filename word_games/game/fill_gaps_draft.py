"""Editing rules for the sentences a teacher writes and the gaps in them.

A gap is a part of the sentence's text. When the text around it changes the
gap moves along, and when the text in it changes it grows or shrinks. A gap
never starts or ends with a space; one left with nothing but spaces is
gone.

Every sentence needs words of its own around its gaps: an empty one, or one
that is nothing but gaps, gives the student nothing to go by.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from itertools import takewhile
from typing import Final, NamedTuple

from word_games.error import FillGapsEditError
from word_games.game.fill_gaps import (
    MAX_GAPS,
    MAX_SENTENCE_LENGTH,
    MAX_SENTENCES,
    FillGaps,
    GappedSentence,
)
from word_games.i18n import gettext as _


# More are added with Enter; an empty one cannot be saved.
_STARTING_SENTENCES: Final = 1
_LINE_BREAKS: Final = re.compile(r"[\r\n\t]")

type SentenceKey = int


class Gap(NamedTuple):
    """From the character at `start` up to, not including, `end`."""

    start: int
    end: int


class Marking(NamedTuple):
    draft: "FillGapsDraft"
    was_trimmed: bool


@dataclass(frozen=True)
class DraftSentence:
    key: SentenceKey
    text: str = ""
    gaps: tuple[Gap, ...] = ()


@dataclass(frozen=True)
class FillGapsDraft:
    sentences: tuple[DraftSentence, ...] = tuple(
        DraftSentence(key) for key in range(_STARTING_SENTENCES)
    )
    case_sensitive: bool = False
    reveals_answers: bool = False


def add_sentence(draft: FillGapsDraft) -> FillGapsDraft:
    if len(draft.sentences) >= MAX_SENTENCES:
        msg = _("There can be at most {count} sentences.").format(
            count=MAX_SENTENCES
        )
        raise FillGapsEditError(msg)
    key = max((item.key for item in draft.sentences), default=-1) + 1
    return replace(draft, sentences=(*draft.sentences, DraftSentence(key)))


def remove_sentence(draft: FillGapsDraft, key: SentenceKey) -> FillGapsDraft:
    return replace(
        draft,
        sentences=tuple(item for item in draft.sentences if item.key != key),
    )


def toggle_case_sensitive(draft: FillGapsDraft) -> FillGapsDraft:
    return replace(draft, case_sensitive=not draft.case_sensitive)


def toggle_reveals_answers(draft: FillGapsDraft) -> FillGapsDraft:
    return replace(draft, reveals_answers=not draft.reveals_answers)


def set_text(
    draft: FillGapsDraft, key: SentenceKey, text: str
) -> FillGapsDraft:
    """A pasted line break becomes a space."""
    sentence = _find_sentence(draft, key)
    text = _LINE_BREAKS.sub(" ", text)
    return _replace_sentence(
        draft,
        replace(
            sentence,
            text=text,
            gaps=_carry_gaps(sentence.gaps, sentence.text, text),
        ),
    )


def mark_gap(
    draft: FillGapsDraft, key: SentenceKey, start: int, end: int
) -> Marking:
    """Spaces at the ends of the selection are left out of the gap."""
    sentence = _find_sentence(draft, key)
    selected = Gap(min(start, end), max(start, end))
    gap = _trim(selected, sentence.text)
    if gap is None:
        msg = _("First select the part of the sentence to turn into a gap.")
        raise FillGapsEditError(msg)
    if any(
        gap.start < old.end and old.start < gap.end for old in sentence.gaps
    ):
        msg = _("That part is already in a gap. Remove that gap first.")
        raise FillGapsEditError(msg)
    marked = replace(sentence, gaps=tuple(sorted((*sentence.gaps, gap))))
    return Marking(
        _replace_sentence(draft, marked), was_trimmed=gap != selected
    )


def remove_gap(
    draft: FillGapsDraft, key: SentenceKey, index: int
) -> FillGapsDraft:
    sentence = _find_sentence(draft, key)
    gaps = (*sentence.gaps[:index], *sentence.gaps[index + 1 :])
    return _replace_sentence(draft, replace(sentence, gaps=gaps))


def split_sentence(sentence: DraftSentence) -> tuple[list[str], list[str]]:
    """The texts around the gaps and the texts in them."""
    starts = [0, *(gap.end for gap in sentence.gaps)]
    ends = [*(gap.start for gap in sentence.gaps), len(sentence.text)]
    segments = [
        sentence.text[start:end]
        for start, end in zip(starts, ends, strict=True)
    ]
    return segments, [sentence.text[start:end] for start, end in sentence.gaps]


def build_fill_gaps(draft: FillGapsDraft) -> FillGaps:
    written = list(enumerate(draft.sentences, start=1))
    if not written:
        msg = _("Write at least one sentence before saving.")
        raise FillGapsEditError(msg)
    for number, sentence in written:
        _raise_if_unfinished(number, sentence)
    _raise_if_too_many_gaps(sentence for _number, sentence in written)
    return FillGaps(
        sentences=[
            _build_sentence(number, sentence) for number, sentence in written
        ],
        case_sensitive=draft.case_sensitive,
        reveals_answers=draft.reveals_answers,
    )


def reopen_fill_gaps(game: FillGaps) -> FillGapsDraft:
    """The draft `build_fill_gaps` made the game from."""
    return FillGapsDraft(
        sentences=tuple(
            _reopen_sentence(key, sentence)
            for key, sentence in enumerate(game.sentences)
        ),
        case_sensitive=game.case_sensitive,
        reveals_answers=game.reveals_answers,
    )


def _find_sentence(draft: FillGapsDraft, key: SentenceKey) -> DraftSentence:
    return next(item for item in draft.sentences if item.key == key)


def _replace_sentence(
    draft: FillGapsDraft, sentence: DraftSentence
) -> FillGapsDraft:
    return replace(
        draft,
        sentences=tuple(
            sentence if item.key == sentence.key else item
            for item in draft.sentences
        ),
    )


def _trim(gap: Gap, text: str) -> Gap | None:
    content = text[gap.start : gap.end]
    if not content.strip():
        return None
    start = gap.start + len(content) - len(content.lstrip())
    return Gap(start, start + len(content.strip()))


def _carry_gaps(gaps: tuple[Gap, ...], old: str, new: str) -> tuple[Gap, ...]:
    """What lies between the beginning and the end both texts share is what
    was changed."""
    if old == new:
        return gaps
    first = _count_shared(old, new)
    rest = min(len(old), len(new)) - first
    shared_end = min(rest, _count_shared(old[::-1], new[::-1]))
    old_end, new_end = len(old) - shared_end, len(new) - shared_end
    moved = (_move_gap(gap, first, old_end, new_end) for gap in gaps)
    trimmed = (_trim(gap, new) for gap in moved)
    return tuple(gap for gap in trimmed if gap is not None)


def _count_shared(one: str, other: str) -> int:
    pairs = zip(one, other, strict=False)
    return sum(1 for _pair in takewhile(lambda pair: pair[0] == pair[1], pairs))


def _move_gap(gap: Gap, first: int, old_end: int, new_end: int) -> Gap:
    """The text from `first` to `old_end` now ends at `new_end`."""
    if gap.end <= first:
        return gap
    shift = new_end - old_end
    if gap.start >= old_end:
        return Gap(gap.start + shift, gap.end + shift)
    if gap.start <= first and old_end <= gap.end:
        return Gap(gap.start, gap.end + shift)
    if gap.start < first:
        return Gap(gap.start, first)
    return Gap(new_end, max(new_end, gap.end + shift))


def _raise_if_unfinished(number: int, sentence: DraftSentence) -> None:
    if not sentence.text.strip():
        msg = _(
            "Sentence {number} is empty: write it, or remove it with"
            " \N{MULTIPLICATION SIGN}."
        ).format(number=number)
        raise FillGapsEditError(msg)
    if not _has_words_around_gaps(sentence):
        msg = _(
            "Sentence {number} has no words outside its gaps: the student"
            " needs some to know what to write."
        ).format(number=number)
        raise FillGapsEditError(msg)
    if not sentence.gaps:
        msg = _("Sentence {number} has no gap.").format(number=number)
        raise FillGapsEditError(msg)
    if len(sentence.text) > MAX_SENTENCE_LENGTH:
        msg = _(
            "Sentence {number} is too long: {count} characters at most."
        ).format(number=number, count=MAX_SENTENCE_LENGTH)
        raise FillGapsEditError(msg)


def _has_words_around_gaps(sentence: DraftSentence) -> bool:
    """Punctuation alone, such as a full stop, does not count."""
    segments, _answers = split_sentence(sentence)
    return any(character.isalnum() for character in "".join(segments))


def _raise_if_too_many_gaps(sentences: Iterable[DraftSentence]) -> None:
    if sum(len(sentence.gaps) for sentence in sentences) > MAX_GAPS:
        msg = _("There can be at most {count} gaps.").format(count=MAX_GAPS)
        raise FillGapsEditError(msg)


def _build_sentence(number: int, sentence: DraftSentence) -> GappedSentence:
    segments, answers = split_sentence(sentence)
    return GappedSentence(
        item_id=f"s{number}", segments=segments, answers=answers
    )


def _reopen_sentence(
    key: SentenceKey, sentence: GappedSentence
) -> DraftSentence:
    text = sentence.segments[0]
    gaps = []
    for answer, segment in zip(
        sentence.answers, sentence.segments[1:], strict=True
    ):
        gaps.append(Gap(len(text), len(text) + len(answer)))
        text += answer + segment
    return DraftSentence(key, text, tuple(gaps))
