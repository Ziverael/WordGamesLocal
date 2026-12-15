import math
import struct
import wave
from io import BytesIO

import pytest

from word_games import clip as _clip
from word_games.error import InvalidClipError


pytestmark = pytest.mark.atomic


def tone(seconds: float) -> bytes:
    frames = int(_clip.SAMPLE_RATE * seconds)
    return b"".join(
        struct.pack("<h", int(8000 * math.sin(n / 10))) for n in range(frames)
    )


def wav(
    samples: bytes, channels: int = 1, rate: int = _clip.SAMPLE_RATE
) -> bytes:
    buffer = BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setnchannels(channels)
        output.setsampwidth(2)
        output.setframerate(rate)
        output.writeframes(samples)
    return buffer.getvalue()


def test_clip_is_read_back_from_its_text():
    # given
    clip = _clip.make_clip(tone(0.5))

    # when
    restored = _clip.restore_clip(clip.name, _clip.encode_clip(clip))

    # then
    assert restored == clip


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(b"RIFF junk", id="junk"),
        pytest.param(wav(tone(0.1), channels=2), id="other-channels"),
        pytest.param(wav(tone(0.1), rate=44100), id="other-rate"),
        pytest.param(wav(tone(0.1))[:30], id="cut"),
        pytest.param(b"MZ\x90\x00 a program", id="program"),
    ],
)
def test_clip_not_made_by_the_program_is_refused(data):
    # given
    encoded = _clip.encode_clip(_clip.Clip("a" * 64 + ".wav", data))

    # when / then
    with pytest.raises(InvalidClipError):
        _clip.restore_clip("a" * 64 + ".wav", encoded)


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        pytest.param(0, "silent", id="empty"),
        pytest.param(_clip.MAX_SECONDS + 1, "too long", id="too-long"),
    ],
)
def test_clip_length_is_limited(seconds, expected):
    # when
    with pytest.raises(InvalidClipError) as error:
        _clip.make_clip(bytes(2 * _clip.SAMPLE_RATE * seconds))

    # then
    assert error.match(expected)


def test_stored_clip_is_written_once(tmp_path):
    # given
    clip = _clip.make_clip(tone(0.1))
    first = _clip.store_clip(clip, tmp_path)
    first.write_bytes(b"kept")

    # when
    second = _clip.store_clip(clip, tmp_path)

    # then
    assert (second, second.read_bytes()) == (first, b"kept")
