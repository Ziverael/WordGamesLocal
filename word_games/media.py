"""Pictures and sounds that travel inside a game file (see
`word_games.picture` and `word_games.clip`)."""

from collections.abc import Iterable
from math import ceil
from typing import Final, NamedTuple

from word_games.clip import Clip
from word_games.picture import Picture


_BASE64_GROUP_BYTES: Final = 3
_BASE64_GROUP_CHARACTERS: Final = 4


class Media(NamedTuple):
    pictures: tuple[Picture, ...] = ()
    sounds: tuple[Clip, ...] = ()


# A default argument, shared safely: a tuple cannot change.
NO_MEDIA: Final = Media()


def measure_media(media: Media) -> int:
    """The bytes they take in a game file, as Base64 text: nearly all of a
    large one."""
    return _measure([*media.pictures, *media.sounds])


def _measure(items: Iterable[Picture | Clip]) -> int:
    return sum(
        _BASE64_GROUP_CHARACTERS * ceil(len(item.data) / _BASE64_GROUP_BYTES)
        for item in items
    )
