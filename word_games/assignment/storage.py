"""Game files on disk.

A file may come from anyone, so it is checked before it is parsed. A game
with many pictures is large, but parsing turns every list, object and value
of a file into far more memory than it takes on disk, and a file made of
nothing else would exhaust it. Pictures are single long texts without
commas or brackets, so a real game has few of those, whatever its size.
"""

import hashlib
from datetime import UTC, datetime
from math import ceil
from pathlib import Path
from typing import Final

from pydantic import ValidationError

from word_games.assignment.model import Assignment
from word_games.constants import MEGABYTE
from word_games.error import InvalidAssignmentFileError, SavedGameRemovalError
from word_games.i18n import gettext as _
from word_games.io_ import write_text_atomically


_MAX_ASSIGNMENT_FILE_BYTES: Final = 200 * MEGABYTE
_MAX_VALUES: Final = 1_000_000
_VALUE_MARKS: Final = (b",", b"[", b"{")


def save_assignment(assignment: Assignment, path: Path) -> None:
    """Refuses a game that could not be opened again."""
    content = assignment.model_dump_json(indent=2)
    size = len(content.encode())
    if size > _MAX_ASSIGNMENT_FILE_BYTES:
        msg = _(
            "The game takes {size} MB and the limit is {limit} MB. Use fewer"
            " or smaller pictures."
        ).format(
            size=ceil(size / MEGABYTE),
            limit=_MAX_ASSIGNMENT_FILE_BYTES // MEGABYTE,
        )
        raise InvalidAssignmentFileError(msg)
    write_text_atomically(content, path)


def load_assignment(path: Path) -> Assignment:
    raise_if_file_too_large(path)
    data = path.read_bytes()
    msg = _("{file} is not a valid assignment file.").format(file=path.name)
    if sum(data.count(mark) for mark in _VALUE_MARKS) > _MAX_VALUES:
        raise InvalidAssignmentFileError(msg)
    try:
        return Assignment.model_validate_json(data)
    except ValidationError as error:
        raise InvalidAssignmentFileError(msg) from error


def raise_if_file_too_large(path: Path) -> None:
    if path.stat().st_size > _MAX_ASSIGNMENT_FILE_BYTES:
        msg = _("{file} exceeds {limit} bytes.").format(
            file=path.name, limit=_MAX_ASSIGNMENT_FILE_BYTES
        )
        raise InvalidAssignmentFileError(msg)


def list_assignment_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(path for path in folder.glob("*.json") if path.is_file())


def read_file_date(path: Path) -> datetime:
    """When the file appeared on this computer. Linux does not report a
    creation time, so there it falls back to the last modification."""
    stat = path.stat()
    timestamp = getattr(stat, "st_birthtime", stat.st_mtime)
    return datetime.fromtimestamp(timestamp, tz=UTC)


def delete_assignment_file(path: Path, folder: Path) -> None:
    """Only a game file directly inside the saved-games folder can go, so a
    path from elsewhere can never make this delete another file."""
    if path.resolve().parent != folder.resolve() or path.suffix != ".json":
        msg = _("{file} is not a saved game.").format(file=path.name)
        raise SavedGameRemovalError(msg)
    path.unlink(missing_ok=True)


def get_file_checksum(path: Path, algo: str = "sha256") -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, algo).hexdigest()
