"""Sounds. The fanfare is synthesized by `design/make_fanfare.py`.

The sound device must be opened before the window is created. On Linux
with PulseAudio or PipeWire, SDL opening it once the window exists can
wait forever for the audio server, holding Python's lock, which freezes
the whole application. So each client calls `prepare_sound` before
`App.run` creates the window, and `play_fanfare` only plays what was
prepared: it never opens the device itself.

A computer without a working audio device plays nothing; the game goes on
silently rather than failing.
"""

from pathlib import Path
from typing import Final

from kivy.core.audio import Sound, SoundLoader


FANFARE: Final = Path(__file__).parent / "assets" / "sounds" / "fanfare.wav"

_prepared: Final[dict[Path, Sound | None]] = {}


def prepare_sound() -> None:
    _prepared[FANFARE] = SoundLoader.load(str(FANFARE))


def play_fanfare() -> None:
    sound = _prepared.get(FANFARE)
    if sound is None:
        return
    sound.stop()
    sound.play()
