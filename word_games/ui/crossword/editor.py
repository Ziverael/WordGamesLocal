"""Crossword editor: grid, word list, toolbar, legend and saving.

The rules live in `word_games.game.crossword_draft`. This widget keeps the
cursor, the writing direction and the selection, calls a rule for every
action and shows its message when an edit is refused.
"""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Final

from kivy.factory import Factory
from kivy.lang import Builder
from kivy.properties import (
    BooleanProperty,
    ObjectProperty,
    OptionProperty,
    StringProperty,
)
from kivy.uix.boxlayout import BoxLayout

from word_games.assignment.authoring import (
    EditableGame,
    OpenedGame,
    export_assignment,
    find_export_target,
)
from word_games.assignment.controller import require_title
from word_games.error import CrosswordEditError, MissingTitleError
from word_games.game.crossword import (
    Cell,
    Crossword,
    CrosswordLayout,
    Direction,
)
from word_games.game.crossword_draft import (
    DIRECTION_NAMES,
    DIRECTIONS,
    CrosswordDraft,
    DraftEntry,
    GridSize,
    WordKey,
    build_crossword,
    collect_warnings,
    delete_at_cursor,
    delete_letters,
    ensure_can_stop_writing,
    next_cell,
    number_words,
    place_letter,
    renumber,
    reopen_crossword,
    resize,
    set_clue,
    set_layout,
    shuffle_codes,
    toggle_starter,
    uses_codes,
    uses_grid_numbering,
)
from word_games.game.model import GameType
from word_games.i18n import gettext as _
from word_games.ui import widgets  # noqa: F401  registers the kv widgets
from word_games.ui.background import run_in_background
from word_games.ui.crossword.grid import CrosswordGrid  # noqa: F401  used in kv
from word_games.ui.widgets import ConfirmPrompt


_EDIT_ERRORS: Final = (CrosswordEditError, MissingTitleError)


class WordRow(BoxLayout):
    """One word in the list: its editable number, the word and its clue."""

    key = ObjectProperty()
    number = StringProperty()
    number_editable = BooleanProperty(defaultvalue=True)
    direction = StringProperty()
    answer = StringProperty()
    clue = StringProperty()

    # Not `on_clue`/`on_number`: Kivy calls `on_<property>` on every change
    # of the property with that name, which would fire these on refresh.
    __events__ = ("on_clue_edited", "on_number_entered")

    def on_clue_edited(self, clue: str) -> None: ...

    def on_number_entered(self, number: str) -> None: ...


class LetterRow(BoxLayout):
    """One letter of a codeword's key: its number and whether it is given."""

    letter = StringProperty()
    code = StringProperty()
    given = BooleanProperty(defaultvalue=False)

    __events__ = ("on_given_toggled",)

    def on_given_toggled(self) -> None: ...


class CrosswordEditor(BoxLayout):
    draft = ObjectProperty(CrosswordDraft())
    layout = OptionProperty(
        CrosswordLayout.freeform, options=list(CrosswordLayout)
    )
    active = ObjectProperty(None, allownone=True)
    direction = OptionProperty(Direction.horizontal, options=DIRECTIONS)
    selection = ObjectProperty(frozenset())
    select_mode = BooleanProperty(defaultvalue=False)
    show_legend = BooleanProperty(defaultvalue=False)
    saving = BooleanProperty(defaultvalue=False)
    hint = StringProperty()
    assignment_title = StringProperty()
    has_words = BooleanProperty(defaultvalue=False)
    uses_codes = BooleanProperty(defaultvalue=False)
    description = StringProperty()

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._listed: object = None
        self._rows: list[WordRow] = []
        self._opened: OpenedGame | None = None
        self.bind(layout=self._apply_layout)
        self._apply_layout()
        self._refresh_word_list()
        self._saved = self._take_snapshot()
        self._saving = self._saved

    def open_game(self, saved: EditableGame, crossword: Crossword) -> None:
        self._opened = saved.source
        self.layout = crossword.layout
        self.draft = reopen_crossword(crossword)
        self.assignment_title = saved.source.title
        self._saved = self._take_snapshot()

    def has_unsaved_changes(self) -> bool:
        """The grid, clues or title differ from what was last saved; a new
        crossword counts as saved until something is written."""
        return self._take_snapshot() != self._saved

    def _take_snapshot(self) -> tuple[CrosswordDraft, str]:
        return self.draft, self.assignment_title.strip()

    def press_cell(self, cell: Cell, *, ctrl: bool) -> None:
        if not self.draft.size.contains(cell) or not self._stop_writing():
            return
        self.hint = ""
        if ctrl or self.select_mode:
            self.active = None
            self.selection = self.selection ^ {cell}
            return
        self.selection = frozenset()
        self.active = cell

    def write(self, letter: str) -> None:
        if self.active is None:
            return
        active = self.active
        if self._attempt(lambda: place_letter(self.draft, active, letter)):
            self.active = next_cell(self.draft.size, active, self.direction)

    def backspace(self) -> None:
        if self.selection:
            if self._attempt(
                lambda: delete_letters(self.draft, self.selection)
            ):
                self.selection = frozenset()
        elif self.active is not None:
            try:
                draft, cursor = delete_at_cursor(
                    self.draft, self.active, self.direction
                )
            except _EDIT_ERRORS as error:
                self.hint = str(error)
                return
            self.draft, self.active, self.hint = draft, cursor, ""

    def finish(self) -> None:
        if self._stop_writing():
            self.active = None
            self.selection = frozenset()
            self.ids.grid.focus = False

    def move(self, offset: tuple[int, int]) -> None:
        if self.active is None:
            return
        row, column = self.active
        target = (row + offset[0], column + offset[1])
        if self.draft.size.contains(target) and self._stop_writing():
            self.active = target

    def toggle_direction(self) -> None:
        self.direction = (
            Direction.vertical
            if self.direction == Direction.horizontal
            else Direction.horizontal
        )

    # Toolbar

    def _apply_layout(self, *_args: object) -> None:
        self.draft = set_layout(self.draft, self.layout)
        self.uses_codes = uses_codes(self.draft)

    # Letter key (codeword)

    def toggle_given(self, letter: str) -> None:
        self._attempt(lambda: toggle_starter(self.draft, letter))

    def shuffle(self) -> None:
        self._attempt(lambda: shuffle_codes(self.draft))

    def toggle_select_mode(self) -> None:
        if self._stop_writing():
            self.select_mode = not self.select_mode
            self.active = None

    def apply_size(self, rows: str, columns: str) -> None:
        if not (rows.isdigit() and columns.isdigit()):
            self.hint = _("Rows and columns must be whole numbers.")
            return
        size = GridSize(int(rows), int(columns))
        if self._attempt(lambda: resize(self.draft, size)) and (
            self.active is not None and not size.contains(self.active)
        ):
            self.active = None

    # Word list

    def change_clue(self, key: WordKey, clue: str) -> None:
        self.draft = set_clue(self.draft, key, clue)

    def change_number(self, key: WordKey, number: str) -> None:
        if not number.isdigit():
            self.hint = _("A word number must be a whole number.")
        else:
            self._attempt(lambda: renumber(self.draft, key, int(number)))
        self._refresh_word_list(force=True)

    def on_draft(self, *_args: object) -> None:
        self._refresh_word_list()

    def _refresh_word_list(self, *, force: bool = False) -> None:
        """Rebuilds rows only when words come, go or change order, so a
        clue being typed keeps its cursor."""
        words = number_words(self.draft)
        self.has_words = bool(words)
        if uses_codes(self.draft):
            self._list_letter_key(force=force)
            return
        grouped = uses_grid_numbering(self.draft)
        listed = (grouped, tuple(item.word.key for item in words))
        if force or listed != self._listed:
            self._rows = self._rebuild_word_rows(words, grouped=grouped)
            self._listed = listed
        for row, item in zip(self._rows, words, strict=True):
            row.number = str(item.number)
            row.number_editable = not grouped
            row.direction = (
                "" if grouped else _(DIRECTION_NAMES[item.word.direction])
            )
            row.answer = item.word.text

    def _list_letter_key(self, *, force: bool) -> None:
        """Letters in number order; rebuilt on any change of the key or of
        the given letters, which is cheap as the rows hold no text input."""
        key = sorted(self.draft.codes.items(), key=lambda pair: pair[1])
        listed = (tuple(key), self.draft.starters)
        if not force and listed == self._listed:
            return
        container = self.ids.words
        container.clear_widgets()
        self._rows = []
        for letter, code in key:
            row = LetterRow(
                letter=letter,
                code=str(code),
                given=letter in self.draft.starters,
            )
            row.bind(on_given_toggled=lambda row: self.toggle_given(row.letter))
            container.add_widget(row)
        self._listed = listed

    def _rebuild_word_rows(
        self, words: tuple[DraftEntry, ...], *, grouped: bool
    ) -> list[WordRow]:
        """A blocked grid lists its words under Across and Down headings,
        like the clues of a printed crossword."""
        container = self.ids.words
        container.clear_widgets()
        rows = []
        heading = None
        for item in words:
            if grouped and item.word.direction != heading:
                heading = item.word.direction
                container.add_widget(
                    Factory.SectionLabel(text=_(DIRECTION_NAMES[heading]))
                )
            row = WordRow(key=item.word.key, clue=item.clue)
            row.bind(
                on_clue_edited=lambda row, clue: self.change_clue(
                    row.key, clue
                ),
                on_number_entered=lambda row, n: self.change_number(row.key, n),
            )
            container.add_widget(row)
            rows.append(row)
        return rows

    # Saving

    def save(self) -> None:
        try:
            title = require_title(self.assignment_title)
            crossword = build_crossword(self.draft)
        except _EDIT_ERRORS as error:
            self.hint = str(error)
            return
        content = crossword.model_dump(mode="json")
        self.saving = True
        # What is saved is what was there now, whatever changes meanwhile.
        self._saving = self._take_snapshot()
        run_in_background(
            partial(find_export_target, title, self._opened),
            on_done=lambda target: self._confirm_and_export(
                title, content, *target
            ),
            on_error=self._report_save_failure,
        )

    def _confirm_and_export(
        self,
        title: str,
        content: dict[str, object],
        path: Path,
        replaces_another: bool,  # noqa: FBT001
    ) -> None:
        export = partial(self._export, title, content, path)
        if not replaces_another:
            export()
            return
        self.saving = False
        prompt = ConfirmPrompt(
            message=_("{file} already exists in {folder}. Replace it?").format(
                file=path.name, folder=path.parent
            ),
            confirm_text=_("Replace"),
        )
        prompt.bind(on_confirm=lambda _prompt: export())
        prompt.open()

    def _export(
        self, title: str, content: dict[str, object], path: Path
    ) -> None:
        self.saving = True
        run_in_background(
            partial(
                export_assignment, title, GameType.crossword, content, path
            ),
            on_done=self._report_saved,
            on_error=self._report_save_failure,
        )

    def _report_saved(self, path: Path) -> None:
        self.saving = False
        self._saved = self._saving
        if self._opened is not None:
            self._opened = OpenedGame(path, self._saving[1])
        self.hint = " ".join(
            (
                _("Saved to {path}.").format(path=path),
                *collect_warnings(self.draft),
            )
        )

    def _report_save_failure(self, error: Exception) -> None:
        self.saving = False
        self.hint = _("Could not save: {error}").format(error=error)

    # Helpers

    def _stop_writing(self) -> bool:
        if self.active is None:
            return True
        try:
            ensure_can_stop_writing(self.draft)
        except _EDIT_ERRORS as error:
            self.hint = str(error)
            return False
        return True

    def _attempt(self, edit: Callable[[], CrosswordDraft]) -> bool:
        try:
            self.draft = edit()
        except _EDIT_ERRORS as error:
            self.hint = str(error)
            return False
        self.hint = ""
        return True


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
