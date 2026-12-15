"""Saving and reopening games, for the teacher client only.

A game file holds no answers that can be read back (see
`word_games.assignment.protection`), so it cannot be edited by itself. Each
time a teacher saves a game, its authored content, answers included, is
also kept in the program's own data folder on that computer. It is named
after the salt of the sealed answers, which is random and new for every
save: the two stay connected when the game file is renamed or copied, and
the game file gets nothing that helps a student.

Authored content is never deleted: it takes a few kilobytes without its
pictures, which are in the game file, and a removed game restored from an
email can still be edited.
"""

import hashlib
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Final, NamedTuple

from platformdirs import user_data_path
from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from word_games.assignment.controller import (
    create_assignment,
    require_title,
    unpack_pictures,
)
from word_games.assignment.model import Assignment
from word_games.assignment.storage import load_assignment, save_assignment
from word_games.clip import Clip, ClipName, restore_clip
from word_games.config.app import APP_DIRECTORY_NAME
from word_games.error import InvalidGameContentError, NotEditableError
from word_games.game.factory import create_game
from word_games.game.model import GameType
from word_games.game.protocol import Game
from word_games.i18n import gettext as _
from word_games.io_ import locate_export_file, write_text_atomically
from word_games.media import NO_MEDIA, Media
from word_games.picture import (
    Picture,
    PictureName,
    PixelData,
    restore_picture,
)


_AUTHORED_FOLDER_NAME: Final = "authored"


class AuthoredGame(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    game_type: GameType
    content: dict[str, JsonValue]


class OpenedGame(NamedTuple):
    """The saved game an editor works on."""

    path: Path
    title: str


class EditableGame(NamedTuple):
    source: OpenedGame
    game: Game
    pictures: dict[PictureName, Picture]
    previews: dict[PictureName, PixelData]
    sounds: Mapping[ClipName, Clip] = MappingProxyType({})


class ExportTarget(NamedTuple):
    path: Path
    replaces_another: bool


def locate_authored_folder() -> Path:
    """~/.local/share on Linux, AppData on Windows, Application Support on
    macOS."""
    return (
        user_data_path(APP_DIRECTORY_NAME, appauthor=False)
        / _AUTHORED_FOLDER_NAME
    )


def find_export_target(title: str, opened: OpenedGame | None) -> ExportTarget:
    """An opened game goes back to its own file, whatever that is called.
    Under a new title it becomes a new game and the old one stays."""
    if opened is not None and opened.title == title:
        return ExportTarget(opened.path, replaces_another=False)
    path = locate_export_file(title)
    return ExportTarget(path, replaces_another=path.exists())


def export_assignment(
    title: str,
    game_type: GameType,
    authored_content: Mapping[str, object],
    path: Path,
    media: Media = NO_MEDIA,
) -> Path:
    """The authored content goes first: a game file without it could never
    be edited."""
    assignment = create_assignment(
        require_title(title), game_type, authored_content, media
    )
    authored = AuthoredGame.model_validate(
        {"game_type": game_type, "content": authored_content}
    )
    write_text_atomically(
        authored.model_dump_json(), _locate_authored_file(assignment)
    )
    save_assignment(assignment, path)
    return path


def open_for_editing(path: Path, preview_side: int) -> EditableGame:
    assignment = load_assignment(path)
    return EditableGame(
        source=OpenedGame(path, assignment.title),
        game=_load_authored_game(assignment),
        pictures={
            name: restore_picture(name, encoded)
            for name, encoded in assignment.pictures.items()
        },
        previews=unpack_pictures(assignment, assignment.pictures, preview_side),
        sounds={
            name: restore_clip(name, encoded)
            for name, encoded in assignment.sounds.items()
        },
    )


def _load_authored_game(assignment: Assignment) -> Game:
    try:
        authored = AuthoredGame.model_validate_json(
            _locate_authored_file(assignment).read_bytes()
        )
        return create_game(authored.game_type, authored.content)
    except FileNotFoundError as error:
        msg = _(
            "“{title}” cannot be edited: it was made on another computer or"
            " with an older version of the program, and the answers in a game"
            " file cannot be read back."
        ).format(title=assignment.title)
        raise NotEditableError(msg) from error
    except (ValidationError, InvalidGameContentError) as error:
        msg = _(
            "“{title}” cannot be edited: the program's own copy of it is"
            " damaged."
        ).format(title=assignment.title)
        raise NotEditableError(msg) from error


def _locate_authored_file(assignment: Assignment) -> Path:
    """Hashed, as the salt of a file made by someone else can be too long
    for a file name."""
    salt = assignment.answer_key.salt
    name = hashlib.sha256(salt.encode()).hexdigest()
    return locate_authored_folder() / f"{name}.json"
