"""Answer protection for offline assignments.

Answers are stored only as salted scrypt digests, the same technique used for
password storage: the client re-hashes a student's answer and compares.
The item id is part of the salt, so identical answers in two items produce
different digests and do not reveal that they are equal.

Limitation: items with few possible answers (quiz options, matching pairs)
can still be enumerated through the hash. The slow KDF raises the effort of
doing so, but no offline scheme can prevent it.

A teacher may choose to show the right answer after a wrong one. A digest
cannot be read back, so such a game also carries its answers scrambled.
That is not encryption: the program needs no secret to read them, so
neither does anyone who knows how it works. It only keeps them from being
read in a text editor, and games without that choice carry none.
"""

import hashlib
import hmac
import re
import secrets
import unicodedata
from base64 import b64decode, b64encode
from typing import Final

from word_games.assignment.model import (
    ScrambledAnswer,
    ScryptParams,
    SealedAnswerKey,
)
from word_games.constants import MEGABYTE
from word_games.game.model import Answer, AnswerKey, AnswerRules, ItemId


_SALT_BYTES: Final[int] = 16
_DIGEST_BYTES: Final[int] = 32
_SCRYPT_MAX_MEMORY: Final[int] = 64 * MEGABYTE


def normalize_answer(answer: Answer, rules: AnswerRules) -> str:
    whitespace_normed = re.sub(r"\s+", " ", answer.strip())
    normalized = unicodedata.normalize("NFKC", whitespace_normed)
    return normalized if rules.case_sensitive else normalized.casefold()


def digest_answer(
    answer: Answer,
    item_id: ItemId,
    salt: bytes,
    params: ScryptParams,
    rules: AnswerRules,
) -> bytes:
    return hashlib.scrypt(
        normalize_answer(answer, rules).encode(),
        salt=salt + item_id.encode(),
        n=params.n,
        r=params.r,
        p=params.p,
        maxmem=_SCRYPT_MAX_MEMORY,
        dklen=_DIGEST_BYTES,
    )


def seal_answer_key(
    answer_key: AnswerKey,
    params: ScryptParams | None = None,
    rules: AnswerRules | None = None,
) -> SealedAnswerKey:
    params = params or ScryptParams()
    rules = rules or AnswerRules()
    salt = secrets.token_bytes(_SALT_BYTES)
    digests = {
        item_id: digest_answer(answer, item_id, salt, params, rules).hex()
        for item_id, answer in answer_key.items()
    }
    return SealedAnswerKey(
        salt=salt.hex(),
        params=params,
        digests=digests,
        rules=rules,
    )


def is_answer_correct(
    sealed: SealedAnswerKey, item_id: ItemId, answer: Answer
) -> bool:
    expected = sealed.digests.get(item_id)
    if expected is None:
        return False
    actual = digest_answer(
        answer,
        item_id,
        bytes.fromhex(sealed.salt),
        sealed.params,
        sealed.rules,
    )
    return hmac.compare_digest(actual, bytes.fromhex(expected))


def scramble_answer(
    sealed: SealedAnswerKey, item_id: ItemId, answer: Answer
) -> ScrambledAnswer:
    """Not a protection, see above."""
    return b64encode(_mix(sealed, item_id, answer.encode())).decode()


def unscramble_answer(
    sealed: SealedAnswerKey, item_id: ItemId, scrambled: ScrambledAnswer
) -> Answer | None:
    """None for what is not a scrambled answer."""
    try:
        return _mix(
            sealed, item_id, b64decode(scrambled, validate=True)
        ).decode()
    except ValueError:
        return None


def _mix(sealed: SealedAnswerKey, item_id: ItemId, data: bytes) -> bytes:
    """Its own reverse: mixed twice, the data is as it was."""
    pattern = hashlib.shake_256(f"{sealed.salt}/{item_id}".encode())
    return bytes(
        one ^ other
        for one, other in zip(data, pattern.digest(len(data)), strict=True)
    )
