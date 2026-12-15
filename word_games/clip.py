"""Sound clips in quiz questions, shared by both clients.

A clip is a WAV file in one fixed form: one channel, 16-bit samples, 22 050
per second, at most `MAX_SECONDS` long. That is small, and every computer
plays it. The teacher client converts the WAV file a teacher picks into it
(see `word_games.clip_import`).

A student's clip comes from an imported file. Its header and samples are
read with the standard library and written into a new file, so the sound
player only ever opens a plain WAV made here.
"""

import hashlib
import wave
from base64 import b64decode, b64encode
from io import BytesIO
from pathlib import Path
from typing import Annotated, Final, NamedTuple

from pydantic import Field

from word_games.error import InvalidClipError
from word_games.i18n import gettext as _
from word_games.io_ import write_bytes_atomically


MAX_SECONDS: Final = 60
SAMPLE_RATE: Final = 22_050
_CHANNELS: Final = 1
_SAMPLE_WIDTH: Final = 2
_MAX_FRAMES: Final = MAX_SECONDS * SAMPLE_RATE
_HEADER_ROOM: Final = 1024
_MAX_ENCODED_LENGTH: Final = (
    4 * (_MAX_FRAMES * _SAMPLE_WIDTH + _HEADER_ROOM) // 3 + 4
)
_CLIP_NAME_PATTERN: Final = r"^[0-9a-f]{64}\.wav$"

type ClipName = Annotated[str, Field(pattern=_CLIP_NAME_PATTERN)]
type EncodedClip = Annotated[str, Field(max_length=_MAX_ENCODED_LENGTH)]


class Clip(NamedTuple):
    """Named after its content, so the same clip has the same name."""

    name: ClipName
    data: bytes


def make_clip(samples: bytes) -> Clip:
    """From 16-bit mono samples at `SAMPLE_RATE`."""
    frames = len(samples) // _SAMPLE_WIDTH
    if frames == 0:
        raise InvalidClipError(_("The sound is silent: it has no samples."))
    if frames > _MAX_FRAMES:
        msg = _("The sound is too long: {seconds} seconds at most.").format(
            seconds=MAX_SECONDS
        )
        raise InvalidClipError(msg)
    buffer = BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setnchannels(_CHANNELS)
        output.setsampwidth(_SAMPLE_WIDTH)
        output.setframerate(SAMPLE_RATE)
        output.writeframes(samples[: frames * _SAMPLE_WIDTH])
    data = buffer.getvalue()
    return Clip(f"{hashlib.sha256(data).hexdigest()}.wav", data)


def measure_clip(clip: Clip) -> float:
    """Its length in seconds."""
    with wave.open(BytesIO(clip.data)) as source:
        return source.getnframes() / source.getframerate()


def encode_clip(clip: Clip) -> EncodedClip:
    return b64encode(clip.data).decode()


def restore_clip(name: ClipName, encoded: EncodedClip) -> Clip:
    """Checked and written anew; refused unless it is a clip of the one
    form this program makes."""
    try:
        with wave.open(BytesIO(b64decode(encoded, validate=True))) as source:
            if (
                source.getparams()[:4]
                != (
                    _CHANNELS,
                    _SAMPLE_WIDTH,
                    SAMPLE_RATE,
                    min(source.getnframes(), _MAX_FRAMES + 1),
                )
                or source.getcomptype() != "NONE"
            ):
                raise InvalidClipError(_describe_unreadable())
            samples = source.readframes(_MAX_FRAMES)
    except (ValueError, EOFError, wave.Error) as error:
        raise InvalidClipError(_describe_unreadable()) from error
    clip = make_clip(samples)
    return Clip(name, clip.data)


def store_clip(clip: Clip, folder: Path) -> Path:
    """For the sound player, which reads files only."""
    path = folder / clip.name
    if not path.is_file():
        write_bytes_atomically(clip.data, path)
    return path


def _describe_unreadable() -> str:
    return _("A sound in this game cannot be read.")
