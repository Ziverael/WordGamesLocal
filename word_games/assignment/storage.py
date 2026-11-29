import hashlib
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from pydantic import ValidationError

from word_games.assignment.model import Assignment
from word_games.error import InvalidAssignmentFileError, SavedGameRemovalError
from word_games.io_ import write_text_atomically


_logger: Final = logging.getLogger(__name__)


_MAX_ASSIGNMENT_FILE_BYTES: Final = 5 * 1024 * 1024


def save_assignment(assignment: Assignment, path: Path) -> None:
    write_text_atomically(
        assignment.model_dump_json(indent=2),
        path,
    )


def load_assignment(path: Path) -> Assignment:
    raise_if_file_too_large(path)
    try:
        return Assignment.model_validate_json(path.read_bytes())
    except ValidationError as error:
        msg = f"{path.name} is not a valid assignment file."
        raise InvalidAssignmentFileError(msg) from error


def raise_if_file_too_large(path: Path) -> None:
    if path.stat().st_size > _MAX_ASSIGNMENT_FILE_BYTES:
        msg = f"{path.name} exceeds {_MAX_ASSIGNMENT_FILE_BYTES} bytes."
        raise InvalidAssignmentFileError(msg)


def list_assignment_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(path for path in folder.glob("*.json") if path.is_file())


def read_file_date(path: Path) -> datetime:
    """When the file appeared on this computer. Linux does not report a
    creation time, so there it falls back to the last modification."""
    with path.open("rb") as f:
        file_content = json.load(f)
        if (ts := file_content.get("created_at")) is not None:
            return ts
    _logger.warning(
        "File does not contains timestamp field. Using native metadata to read date."
    )
    stat = path.stat()
    timestamp = getattr(stat, "st_birthtime", stat.st_mtime)
    return datetime.fromtimestamp(timestamp, tz=UTC)


def delete_assignment_file(path: Path, folder: Path) -> None:
    """Only a game file directly inside the saved-games folder can go, so a
    path from elsewhere can never make this delete another file."""
    if path.resolve().parent != folder.resolve() or path.suffix != ".json":
        msg = f"{path.name} is not a saved game."
        raise SavedGameRemovalError(msg)
    path.unlink(missing_ok=True)


def get_file_checksum(path: Path, algo: str = "sha256") -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, algo).hexdigest()
