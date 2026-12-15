"""Saving a game, the same in every editor.

The file is looked for first, and the teacher is asked before another game
is replaced. All of it runs in the background, and what is saved is what
the editor held when Save was pressed, whatever changes meanwhile. A game
made large by its pictures or sounds is saved only once the teacher, told
it will be hard to send, still wants to.
"""

from functools import partial
from pathlib import Path
from typing import ClassVar

from kivy.properties import BooleanProperty, ObjectProperty, StringProperty

from word_games.assignment.authoring import (
    OpenedGame,
    export_assignment,
    find_export_target,
)
from word_games.assignment.controller import LARGE_GAME_BYTES
from word_games.constants import MEGABYTE
from word_games.game.model import GameType
from word_games.i18n import gettext as _
from word_games.media import NO_MEDIA, Media, measure_media
from word_games.ui.background import run_in_background
from word_games.ui.widgets import ask_to_confirm


class SavesGame:
    """Mixin for an editor widget that keeps its work in `draft`.

    The editor calls `_mark_saved` once it shows a new or an opened game,
    and `_start_saving` with the content to save.
    """

    game_type: ClassVar[GameType]

    draft = ObjectProperty()
    assignment_title = StringProperty()
    saving = BooleanProperty(defaultvalue=False)
    hint = StringProperty()

    def __init__(self, **kwargs: object) -> None:
        self._opened: OpenedGame | None = None
        super().__init__(**kwargs)

    def follow_title(self, _field: object, title: str) -> None:
        """Bound to the title field, which is outside the editor."""
        self.assignment_title = title

    def has_unsaved_changes(self) -> bool:
        """The draft or the title differ from what was last saved; a new
        game counts as saved until something is written."""
        return self._take_snapshot() != self._saved

    def _take_snapshot(self) -> tuple[object, str]:
        return self.draft, self.assignment_title.strip()

    def _mark_saved(self) -> None:
        self._saved = self._saving = self._take_snapshot()

    def _start_saving(
        self,
        title: str,
        content: dict[str, object],
        media: Media = NO_MEDIA,
    ) -> None:
        self._saving = self._take_snapshot()
        find_file = partial(self._find_file, title, content, media)
        size = measure_media(media)
        if size <= LARGE_GAME_BYTES:
            find_file()
            return
        ask_to_confirm(
            _(
                "This game takes {size} MB because of its pictures or sounds,"
                " which makes it hard to send. Smaller ones are better. Save"
                " it anyway?"
            ).format(size=round(size / MEGABYTE)),
            _("Save anyway"),
            find_file,
        )

    def _find_file(
        self,
        title: str,
        content: dict[str, object],
        media: Media,
    ) -> None:
        self.saving = True
        run_in_background(
            partial(find_export_target, title, self._opened),
            on_done=lambda target: self._confirm_and_export(
                title, content, media, *target
            ),
            on_error=self._report_save_failure,
        )

    def _confirm_and_export(
        self,
        title: str,
        content: dict[str, object],
        media: Media,
        path: Path,
        replaces_another: bool,  # noqa: FBT001
    ) -> None:
        export = partial(self._export, title, content, media, path)
        if not replaces_another:
            export()
            return
        self.saving = False
        ask_to_confirm(
            _("{file} already exists in {folder}. Replace it?").format(
                file=path.name, folder=path.parent
            ),
            _("Replace"),
            export,
        )

    def _export(
        self,
        title: str,
        content: dict[str, object],
        media: Media,
        path: Path,
    ) -> None:
        self.saving = True
        run_in_background(
            partial(
                export_assignment,
                title,
                self.game_type,
                content,
                path,
                media,
            ),
            on_done=self._report_saved,
            on_error=self._report_save_failure,
        )

    def _report_saved(self, path: Path) -> None:
        self.saving = False
        self._saved = self._saving
        if self._opened is not None:
            self._opened = OpenedGame(path, self._saving[1])
        self.hint = _("Saved to {path}.").format(path=path)

    def _report_save_failure(self, error: Exception) -> None:
        self.saving = False
        self.hint = _("Could not save: {error}").format(error=error)
