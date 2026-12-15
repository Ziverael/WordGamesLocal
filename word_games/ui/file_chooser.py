"""Picking a picture or sound file from the computer; teacher client only.

Kivy's own file list is used, so it works the same on every system. The
folder can be typed too, which is the way to another drive on Windows.
"""

from pathlib import Path

from kivy.lang import Builder
from kivy.properties import ListProperty, StringProperty
from kivy.uix.modalview import ModalView
from platformdirs import user_music_path, user_pictures_path

from word_games.ui import widgets  # noqa: F401  registers the kv widgets


def locate_pictures() -> Path:
    return _or_home(user_pictures_path())


def locate_music() -> Path:
    return _or_home(user_music_path())


def _or_home(folder: Path) -> Path:
    return folder if folder.is_dir() else Path.home()


class MediaChooser(ModalView):
    """`heading` is shown as it is: translate it first."""

    heading = StringProperty()
    folder = StringProperty()
    suffixes = ListProperty()

    __events__ = ("on_choose",)

    def on_choose(self, path: Path) -> None: ...

    def is_shown(self, _folder: str, path: str) -> bool:
        return Path(path).suffix.lower() in self.suffixes

    def open_folder(self, folder: str) -> None:
        """A folder that does not exist leaves the list where it was."""
        if Path(folder).is_dir():
            self.folder = folder
        self.ids.folder.text = self.folder

    def choose(self, selection: list[str]) -> None:
        if not selection or not Path(selection[0]).is_file():
            return
        self.dismiss()
        self.dispatch("on_choose", Path(selection[0]))


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
