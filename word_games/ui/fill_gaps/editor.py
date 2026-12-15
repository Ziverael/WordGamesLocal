"""Fill-the-gaps editor: sentences, the gaps in them, and two choices about
checking.

The rules live in `word_games.game.fill_gaps_draft`. A gap is made from the
text selected in a sentence. Under each sentence its gaps are shown, and
clicking one there turns it back into text.
"""

from collections.abc import Callable
from pathlib import Path

from kivy.clock import Clock
from kivy.lang import Builder
from kivy.properties import BooleanProperty, ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.utils import escape_markup, get_hex_from_color

from word_games.assignment.authoring import EditableGame
from word_games.assignment.controller import require_title
from word_games.error import GameEditorError
from word_games.game.fill_gaps import FillGaps
from word_games.game.fill_gaps_draft import (
    DraftSentence,
    FillGapsDraft,
    SentenceKey,
    add_sentence,
    build_fill_gaps,
    mark_gap,
    remove_gap,
    remove_sentence,
    reopen_fill_gaps,
    set_text,
    split_sentence,
    toggle_case_sensitive,
    toggle_reveals_answers,
)
from word_games.game.model import GameType
from word_games.i18n import gettext as _
from word_games.ui import (  # noqa: F401  registers the kv widgets
    game_settings,
    widgets,
)
from word_games.ui.palette import palette
from word_games.ui.saving import SavesGame
from word_games.ui.widgets import TextField, scroll_into_view


def describe_gaps(sentence: DraftSentence) -> str:
    """The sentence in Kivy's markup, its gaps standing out and clickable.
    What the teacher wrote is escaped: it may hold brackets of its own."""
    if not sentence.gaps:
        return ""
    colour = get_hex_from_color(palette.accent)
    segments, answers = split_sentence(sentence)
    parts = [escape_markup(segments[0])]
    for index, (answer, segment) in enumerate(
        zip(answers, segments[1:], strict=True)
    ):
        parts.append(
            f"[ref={index}][b][u][color={colour}]{escape_markup(answer)}"
            f"[/color][/u][/b][/ref]{escape_markup(segment)}"
        )
    return "".join(parts)


class SentenceField(TextField):
    """Ctrl + G makes a gap from the selected text."""

    __events__ = ("on_make_gap",)

    def on_make_gap(self) -> None: ...

    def keyboard_on_key_down(
        self,
        window: object,
        keycode: tuple[int, str],
        text: str,
        modifiers: list[str],
    ) -> bool:
        if keycode[1] == "g" and "ctrl" in modifiers:
            self.dispatch("on_make_gap")
            return True
        return bool(
            super().keyboard_on_key_down(window, keycode, text, modifiers)
        )


class SentenceRow(BoxLayout):
    key = ObjectProperty()
    number = StringProperty()
    text = StringProperty()
    preview = StringProperty()

    __events__ = (
        "on_text_edited",
        "on_gap_selected",
        "on_gap_removed",
        "on_remove",
        "on_next",
    )

    def on_text_edited(self, text: str) -> None: ...

    def on_gap_selected(self, start: int, end: int) -> None: ...

    def on_gap_removed(self, index: int) -> None: ...

    def on_remove(self) -> None: ...

    def on_next(self) -> None: ...

    def make_gap(self) -> None:
        field = self.ids.field
        if field.selection_text:
            selected = field.selection_from, field.selection_to
        else:
            selected = 0, 0
        self.dispatch("on_gap_selected", *selected)


class FillGapsEditor(SavesGame, BoxLayout):
    game_type = GameType.fill_gaps

    draft = ObjectProperty(FillGapsDraft())
    case_sensitive = BooleanProperty(defaultvalue=False)
    reveals_answers = BooleanProperty(defaultvalue=False)
    show_legend = BooleanProperty(defaultvalue=False)

    def __init__(self, **kwargs: object) -> None:
        self._rows: dict[SentenceKey, SentenceRow] = {}
        super().__init__(**kwargs)
        self._show_draft()
        self._mark_saved()
        palette.bind(theme_name=self._show_draft)

    def open_game(self, saved: EditableGame, game: FillGaps) -> None:
        self._opened = saved.source
        self.draft = reopen_fill_gaps(game)
        self.assignment_title = saved.source.title
        self._mark_saved()

    def toggle_case_sensitive(self) -> None:
        self.draft = toggle_case_sensitive(self.draft)

    def toggle_reveals_answers(self) -> None:
        self.draft = toggle_reveals_answers(self.draft)

    def add_sentence(self) -> None:
        if self._attempt(lambda: add_sentence(self.draft)):
            self._focus_sentence(len(self.draft.sentences) - 1)

    def make_gap(self, key: SentenceKey, start: int, end: int) -> None:
        try:
            self.draft, was_trimmed = mark_gap(self.draft, key, start, end)
        except GameEditorError as error:
            self.hint = str(error)
            return
        self.hint = (
            _(
                "The gap was shortened: spaces at its beginning or end were"
                " left out."
            )
            if was_trimmed
            else ""
        )

    def go_to_next_sentence(self, key: SentenceKey) -> None:
        """Enter: to the next sentence, adding one after the last."""
        place = [item.key for item in self.draft.sentences].index(key) + 1
        if place == len(self.draft.sentences):
            self.add_sentence()
        else:
            self._focus_sentence(place)

    def save(self) -> None:
        try:
            title = require_title(self.assignment_title)
            game = build_fill_gaps(self.draft)
        except GameEditorError as error:
            self.hint = str(error)
            return
        self._start_saving(title, game.model_dump(mode="json"))

    def on_draft(self, *_args: object) -> None:
        self._show_draft()

    def _show_draft(self, *_args: object) -> None:
        """Keeps the rows there are, so a sentence being typed keeps its
        cursor and its selection."""
        self.case_sensitive = self.draft.case_sensitive
        self.reveals_answers = self.draft.reveals_answers
        present = {item.key for item in self.draft.sentences}
        for key in self._rows.keys() - present:
            self.ids.sentences.remove_widget(self._rows.pop(key))
        for number, sentence in enumerate(self.draft.sentences, start=1):
            if sentence.key not in self._rows:
                self._rows[sentence.key] = self._build_row(sentence.key)
                self.ids.sentences.add_widget(self._rows[sentence.key])
            row = self._rows[sentence.key]
            row.number = str(number)
            row.text = sentence.text
            row.preview = describe_gaps(sentence)

    def _build_row(self, key: SentenceKey) -> SentenceRow:
        row = SentenceRow(key=key)
        row.bind(
            on_text_edited=lambda row, text: self._edit_text(row.key, text),
            on_gap_selected=lambda row, start, end: self.make_gap(
                row.key, start, end
            ),
            on_gap_removed=lambda row, index: self._attempt(
                lambda: remove_gap(self.draft, row.key, index)
            ),
            on_remove=lambda row: self._attempt(
                lambda: remove_sentence(self.draft, row.key)
            ),
            on_next=lambda row: self.go_to_next_sentence(row.key),
        )
        return row

    def _edit_text(self, key: SentenceKey, text: str) -> None:
        """The field also fires when the draft fills it."""
        draft = set_text(self.draft, key, text)
        if draft != self.draft:
            self.draft = draft
            self.hint = ""

    def _focus_sentence(self, place: int) -> None:
        """A frame later: a field gives the keyboard up after Enter, and a
        new row has no place to scroll to yet."""
        row = self._rows[self.draft.sentences[place].key]
        Clock.schedule_once(lambda _dt: self._enter_row(row))

    def _enter_row(self, row: SentenceRow) -> None:
        if row.parent is not None:
            row.ids.field.focus = True
            scroll_into_view(self.ids.scroll, row)

    def _attempt(self, edit: Callable[[], FillGapsDraft]) -> bool:
        try:
            self.draft = edit()
        except GameEditorError as error:
            self.hint = str(error)
            return False
        self.hint = ""
        return True


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
