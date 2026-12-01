"""Synthesize the full-score fanfare into the clients' sound assets.

Run with `uv run python -m design.make_fanfare`. The sound is made here
rather than recorded, so it carries no licence and can be remade. Each note
is brass-like: many harmonics whose upper ones swell in during a short
attack, with a slight vibrato on held notes, and an octave below for body.
"""

import math
import wave
from array import array
from pathlib import Path
from typing import Final, NamedTuple

from design.export_icons import ASSETS_DIR


SAMPLE_RATE: Final = 22050
OUTPUT: Final = ASSETS_DIR / "sounds" / "fanfare.wav"
_HARMONICS: Final = 8
# The fundamental and the octave sound at once; the rest swell in.
_STEADY_HARMONICS: Final = 2
_ATTACK_SECONDS: Final = 0.035
_RELEASE_SECONDS: Final = 0.07
_PEAK: Final = 0.8 * 32767
_VIBRATO_HERTZ: Final = 5.5
_VIBRATO_DEPTH: Final = 0.004


class Note(NamedTuple):
    frequency: float
    seconds: float


# Ta-ta-ta-taa, ta-taaa: G4 C5 E5 G5, E5 G5.
FANFARE: Final = (
    Note(392.00, 0.13),
    Note(523.25, 0.13),
    Note(659.25, 0.13),
    Note(783.99, 0.32),
    Note(659.25, 0.13),
    Note(783.99, 0.85),
)


def shape_envelope(time: float, seconds: float) -> float:
    attack = min(1.0, time / _ATTACK_SECONDS)
    release = min(1.0, (seconds - time) / _RELEASE_SECONDS)
    return max(0.0, min(attack, release)) * (1 - 0.15 * time / seconds)


def sound_brass(frequency: float, time: float) -> float:
    """Upper harmonics swell in during the attack, as a trumpet brightens."""
    brightness = min(1.0, time / (_ATTACK_SECONDS * 2))
    phase = 2 * math.pi * frequency * (time + _sway(time))
    return sum(
        math.sin(harmonic * phase)
        / harmonic**0.9
        * (1.0 if harmonic <= _STEADY_HARMONICS else brightness)
        for harmonic in range(1, _HARMONICS + 1)
    )


def _sway(time: float) -> float:
    """Vibrato as a time offset: the integral of a pitch that swings by
    `_VIBRATO_DEPTH` around the note, so the swing stays the same however
    long the note is held."""
    rate = 2 * math.pi * _VIBRATO_HERTZ
    return _VIBRATO_DEPTH * (1 - math.cos(rate * time)) / rate


def synthesize(notes: tuple[Note, ...]) -> list[float]:
    samples: list[float] = []
    for note in notes:
        for index in range(int(note.seconds * SAMPLE_RATE)):
            time = index / SAMPLE_RATE
            voice = sound_brass(note.frequency, time) + 0.3 * sound_brass(
                note.frequency / 2, time
            )
            samples.append(voice * shape_envelope(time, note.seconds))
    return samples


def write_wave(samples: list[float], path: Path) -> None:
    loudest = max(abs(sample) for sample in samples)
    pcm = array("h", (round(sample / loudest * _PEAK) for sample in samples))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(SAMPLE_RATE)
        file.writeframes(pcm.tobytes())


if __name__ == "__main__":
    write_wave(synthesize(FANFARE), OUTPUT)
