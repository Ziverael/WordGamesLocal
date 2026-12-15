"""Playing a quiz question's sound, from a file `word_games.clip` wrote.

One sound plays at a time. Kivy opens the sound device when the program
starts (see `word_games.ui.sound`), so loading a file here never opens it
anew. A computer without sound plays nothing.
"""

from pathlib import Path
from typing import Final

from kivy.core.audio import Sound, SoundLoader


_playing: Final[dict[str, Sound]] = {}


def play_clip(path: Path) -> None:
    stop_clip()
    sound = SoundLoader.load(str(path))
    if sound is None:
        return
    _playing["clip"] = sound
    sound.play()


def stop_clip() -> None:
    sound = _playing.pop("clip", None)
    if sound is not None:
        sound.stop()
        sound.unload()
