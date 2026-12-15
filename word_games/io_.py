import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Final

from platformdirs import user_cache_path, user_documents_path
from pydantic import PositiveInt

from word_games.constants import APP_DIRECTORY_NAME


USER_DATA_FOLDER_NAME: Final[str] = "Word Games"
_MAX_FILE_NAME_LENGTH: Final[PositiveInt] = 100
_UNSAFE_FILE_NAME_CHARACTERS: Final = re.compile(r"[^\w\- ]+")
# Device names Windows refuses as file names, whatever the extension.
_WINDOWS_RESERVED_NAMES: Final = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {
        f"{device}{number}"
        for device in ("COM", "LPT")
        for number in range(1, 10)
    }
)


def write_text_atomically(text: str, path: Path) -> None:
    """In UTF-8: Windows would default to cp1252."""
    write_bytes_atomically(text.encode(), path)


def write_bytes_atomically(data: bytes, path: Path) -> None:
    """Writes to a temporary file in the same folder, then swaps it in, so
    after an error the old file is still there, whole.

    Binary, so that no system changes the line endings. The file is closed
    before the swap because Windows cannot rename an open file.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        "wb",
        dir=path.parent,
        suffix=".tmp",
        delete_on_close=False,
    ) as tmp_file:
        tmp_file.write(data)
        tmp_file.flush()
        os.fsync(tmp_file.fileno())
        tmp_file.close()
        Path(tmp_file.name).replace(path)


def locate_saved_games_folder() -> Path:
    """Documents/Word Games: where teachers save and students keep games."""
    return user_documents_path() / USER_DATA_FOLDER_NAME


def locate_clip_folder() -> Path:
    """Where clips are written for the sound player: the user's cache."""
    return user_cache_path(APP_DIRECTORY_NAME, appauthor=False) / "clips"


def locate_export_file(title: str) -> Path:
    """Documents/Word Games/<title>.json, safe on every operating system."""
    return locate_saved_games_folder() / f"{to_file_name(title)}.json"


def to_file_name(title: str) -> str:
    name = _UNSAFE_FILE_NAME_CHARACTERS.sub("", title).strip()
    name = name[:_MAX_FILE_NAME_LENGTH].strip() or "assignment"
    return (
        f"{name} assignment"
        if name.upper() in _WINDOWS_RESERVED_NAMES
        else name
    )
