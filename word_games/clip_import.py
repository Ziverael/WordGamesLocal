"""Turning a WAV file a teacher picks into a clip; teacher client only.

Only WAV is accepted, read with the standard library's `wave` module: no
decoder written in C ever reads a file picked by the teacher, which may
come from anywhere. `wave` reads uncompressed PCM with 8 to 32 bits per
sample, which is what nearly every WAV file holds. Other formats must be
converted to WAV first, in a program such as Audacity.

The sound is mixed down to one channel and resampled to the one form
`word_games.clip` keeps. Its length is read from the header before any
sample is, so a long file is refused at once.
"""

import sys
import wave
from array import array
from pathlib import Path
from typing import Final

from word_games.clip import MAX_SECONDS, SAMPLE_RATE, Clip, make_clip
from word_games.constants import MEGABYTE
from word_games.error import InvalidClipError
from word_games.i18n import gettext as _


SOUND_SUFFIXES: Final = (".wav",)
_MAX_SOURCE_BYTES: Final = 100 * MEGABYTE
# The array codes for samples of 2 and 4 bytes; 1 and 3 are read by hand.
_ARRAY_CODES: Final = {2: "h", 4: "i"}
_UNSIGNED_WIDTH: Final = 1
_PACKED_WIDTH: Final = 3
_SAMPLE_LIMIT: Final = 32_767


def import_clip(path: Path) -> Clip:
    if path.stat().st_size > _MAX_SOURCE_BYTES:
        raise InvalidClipError(_describe_too_long(path.name))
    try:
        with wave.open(str(path)) as source:
            channels, width, rate, frames = source.getparams()[:4]
            if rate <= 0 or frames / rate > MAX_SECONDS:
                raise InvalidClipError(_describe_too_long(path.name))
            data = source.readframes(frames)
    except (wave.Error, EOFError, ValueError) as error:
        msg = _("{file} cannot be used as a sound. Use a WAV file.").format(
            file=path.name
        )
        raise InvalidClipError(msg) from error
    samples = _read_samples(data, width)
    mono = _mix_down(samples, channels)
    return make_clip(_to_bytes(_resample(mono, rate, SAMPLE_RATE)))


def _read_samples(data: bytes, width: int) -> list[float]:
    """As shares of the loudest sample, from -1 to 1."""
    if width == _UNSIGNED_WIDTH:
        # 8-bit WAV is unsigned, with silence at 128.
        return [(byte - 128) / 128 for byte in data]
    if width == _PACKED_WIDTH:
        return [
            int.from_bytes(data[i : i + 3], "little", signed=True) / 2**23
            for i in range(0, len(data) - 2, 3)
        ]
    values = array(_ARRAY_CODES[width])
    values.frombytes(data[: len(data) - len(data) % width])
    if sys.byteorder == "big":
        values.byteswap()
    scale = 2 ** (8 * width - 1)
    return [value / scale for value in values]


def _mix_down(samples: list[float], channels: int) -> list[float]:
    if channels == 1:
        return samples
    tracks = [samples[channel::channels] for channel in range(channels)]
    return [sum(frame) / channels for frame in zip(*tracks, strict=False)]


def _resample(samples: list[float], rate: int, target: int) -> list[float]:
    """Linear interpolation between neighbouring samples: plain, and good
    enough for speech and short sounds."""
    if rate == target or len(samples) < 2:  # noqa: PLR2004  two to interpolate
        return samples
    count = max(1, round(len(samples) * target / rate))
    step = (len(samples) - 1) / max(1, count - 1)
    resampled = []
    for index in range(count):
        position = index * step
        left = int(position)
        right = min(left + 1, len(samples) - 1)
        share = position - left
        resampled.append(
            samples[left] + (samples[right] - samples[left]) * share
        )
    return resampled


def _to_bytes(samples: list[float]) -> bytes:
    values = array(
        "h",
        (
            max(
                -_SAMPLE_LIMIT,
                min(_SAMPLE_LIMIT, round(sample * _SAMPLE_LIMIT)),
            )
            for sample in samples
        ),
    )
    if sys.byteorder == "big":
        values.byteswap()
    return values.tobytes()


def _describe_too_long(file_name: str) -> str:
    return _("{file} is too long: a sound can last {seconds} seconds.").format(
        file=file_name, seconds=MAX_SECONDS
    )
