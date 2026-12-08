"""Picking a picture file from the computer.

Kivy's own file list is used, so it works the same on every system. The
folder can be typed too, which is the way to another drive on Windows.
"""

from pathlib import Path

from kivy.lang import Builder
from kivy.properties import StringProperty
from kivy.uix.modalview import ModalView
from platformdirs import user_pictures_path

from word_games.picture import PICTURE_SUFFIXES
from word_games.ui import widgets  # noqa: F401  registers the kv widgets


def locate_pictures() -> Path:
    folder = user_pictures_path()
    return folder if folder.is_dir() else Path.home()


def is_shown(_folder: str, path: str) -> bool:
    return Path(path).suffix.lower() in PICTURE_SUFFIXES


class PictureChooser(ModalView):
    folder = StringProperty()

    __events__ = ("on_choose",)

    is_shown = staticmethod(is_shown)

    def on_choose(self, path: Path) -> None: ...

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
