import io
import math
import struct
import wave

import pytest

from word_games import clip_import as _clip_import
from word_games.clip import SAMPLE_RATE, encode_clip, restore_clip
from word_games.error import InvalidClipError


pytestmark = pytest.mark.atomic


def write_wav(path, seconds: float, channels: int = 2, rate: int = 44100):
    frames = int(rate * seconds)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(channels)
        output.setsampwidth(2)
        output.setframerate(rate)
        output.writeframes(
            b"".join(
                struct.pack("<h", int(8000 * math.sin(n / 10))) * channels
                for n in range(frames)
            )
        )
    return path


def test_any_wav_becomes_a_clip_of_the_one_form(tmp_path):
    # given
    path = write_wav(tmp_path / "bell.wav", seconds=1)

    # when
    clip = _clip_import.import_clip(path)

    # then
    restored = restore_clip(clip.name, encode_clip(clip))
    assert (restored, len(clip.data) // 2 // SAMPLE_RATE) == (clip, 1)


def write_text(path):
    path.write_bytes(b"not a sound")
    return path


def write_long_wav(path):
    return write_wav(path, seconds=61, channels=1, rate=8000)


@pytest.mark.parametrize(
    ("make", "name", "expected"),
    [
        pytest.param(
            write_text,
            "song.ogg",
            "Use a WAV file",
            id="not-a-sound",
        ),
        pytest.param(write_long_wav, "talk.wav", "too long", id="too-long"),
    ],
)
def test_unusable_file_is_explained(tmp_path, make, name, expected):
    # given
    path = make(tmp_path / name)

    # when
    with pytest.raises(InvalidClipError) as error:
        _clip_import.import_clip(path)

    # then
    assert error.match(expected)


def write_pcm(
    path, samples: list[int], width: int, channels: int = 1, rate: int = 8000
):
    """Raw PCM as `wave` writes it: little-endian; 8-bit unsigned."""
    if width == 1:
        data = bytes(sample + 128 for sample in samples)
    else:
        data = b"".join(
            sample.to_bytes(width, "little", signed=True) for sample in samples
        )
    with wave.open(str(path), "wb") as output:
        output.setnchannels(channels)
        output.setsampwidth(width)
        output.setframerate(rate)
        output.writeframes(data)
    return path


def read_clip_samples(clip) -> list[int]:
    with wave.open(io.BytesIO(clip.data)) as source:
        data = source.readframes(source.getnframes())
    return list(struct.unpack(f"<{len(data) // 2}h", data))


@pytest.mark.parametrize(
    ("width", "loudest"),
    [
        pytest.param(1, 127, id="8-bit"),
        pytest.param(2, 2**15 - 1, id="16-bit"),
        pytest.param(3, 2**23 - 1, id="24-bit"),
        pytest.param(4, 2**31 - 1, id="32-bit"),
    ],
)
def test_every_sample_size_reaches_the_same_loudness(tmp_path, width, loudest):
    # given
    path = write_pcm(
        tmp_path / "a.wav", [loudest, -loudest] * 50, width, rate=SAMPLE_RATE
    )

    # when
    samples = read_clip_samples(_clip_import.import_clip(path))

    # then
    assert (max(samples) > 32_000, min(samples) < -32_000) == (True, True)


def test_channels_are_mixed_into_one(tmp_path):
    # given
    left_right = [20_000, -20_000] * 100
    path = write_pcm(
        tmp_path / "a.wav", left_right, 2, channels=2, rate=SAMPLE_RATE
    )

    # when
    samples = read_clip_samples(_clip_import.import_clip(path))

    # then
    assert set(samples) == {0}


@pytest.mark.parametrize(
    ("rate", "seconds"),
    [
        pytest.param(8_000, 1, id="up"),
        pytest.param(48_000, 1, id="down"),
        pytest.param(SAMPLE_RATE, 1, id="as-it-is"),
    ],
)
def test_any_rate_becomes_the_clip_rate(tmp_path, rate, seconds):
    # given
    path = write_pcm(tmp_path / "a.wav", [1000] * rate * seconds, 2, rate=rate)

    # when
    samples = read_clip_samples(_clip_import.import_clip(path))

    # then
    assert (abs(len(samples) - SAMPLE_RATE * seconds) <= 1, set(samples)) == (
        True,
        {1000},
    )


def test_only_wav_files_are_offered():
    # then
    assert _clip_import.SOUND_SUFFIXES == (".wav",)


def test_compressed_wav_is_refused(tmp_path):
    # given
    path = write_pcm(tmp_path / "a.wav", [0] * 10, 2)
    data = bytearray(path.read_bytes())
    data[20:22] = (85).to_bytes(2, "little")
    path.write_bytes(bytes(data))

    # when
    with pytest.raises(InvalidClipError) as error:
        _clip_import.import_clip(path)

    # then
    assert error.match("Use a WAV file")
