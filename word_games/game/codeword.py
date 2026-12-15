"""Letter key of a codeword crossword.

A codeword has no clues: every distinct letter in the grid has a number
from 1 to N (N distinct letters), the same letter always has the same
number, and the student works out the letters from a few given ones.

The key is built one letter at a time as the teacher types, with the
"inside-out" Fisher-Yates shuffle: a new letter takes a random number from
1 to N and the letter that held it moves to N. Built this way, every key is
equally likely, so the numbers say nothing about the order the words were
written in, and each new letter changes at most one other letter's number.
When letters disappear, only letters whose numbers no longer fit in 1..N
move, so the key stays compact without reshuffling what the teacher saw.
"""

import random
from collections.abc import Iterable, Mapping
from typing import Final

from word_games.game.crossword import Code


type Letter = str
type CodeKey = Mapping[Letter, Code]

_dealer: Final = random.SystemRandom()


def deal_codes(letters: Iterable[Letter]) -> dict[Letter, Code]:
    return keep_codes(codes={}, letters=letters)


def keep_codes(codes: CodeKey, letters: Iterable[Letter]) -> dict[Letter, Code]:
    in_use = set(letters)
    key = _compact(
        {letter: code for letter, code in codes.items() if letter in in_use}
    )
    for letter in sorted(in_use - key.keys()):
        key = _insert_at_random(key, letter)
    return key


def _compact(key: CodeKey) -> dict[Letter, Code]:
    size = len(key)
    free = sorted(set(range(1, size + 1)) - set(key.values()))
    _dealer.shuffle(free)
    outside = sorted(
        (letter for letter, code in key.items() if code > size),
        key=key.__getitem__,
    )
    inside = {letter: code for letter, code in key.items() if code <= size}
    return inside | dict(zip(outside, free, strict=True))


def _insert_at_random(key: CodeKey, letter: Letter) -> dict[Letter, Code]:
    last = len(key) + 1
    code = _dealer.randint(1, last)
    moved = {other: last for other, taken in key.items() if taken == code}
    return {**key, **moved, letter: code}
