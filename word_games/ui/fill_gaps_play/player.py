"""Fill-the-gaps player: the sentences with boxes to type in, and the
result.

The rules live in `word_games.game.fill_gaps_play`. Checking runs outside:
`on_submit` carries what was typed and the screen answers with
`show_result`. Then every box turns into its answer: ticked when right,
struck through when wrong, followed by the correct one if the game shows
it.
"""

from pathlib import Path

from kivy.clock import Clock
from kivy.lang import Builder
from kivy.properties import (
    BooleanProperty,
    ObjectProperty,
    OptionProperty,
    StringProperty,
)
from kivy.uix.behaviors import FocusBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.stacklayout import StackLayout
from kivy.uix.widget import Widget

from word_games.assignment.model import Grading, StudentAnswers
from word_games.game.fill_gaps_play import (
    Chunk,
    GapMark,
    GapPiece,
    OpenSentence,
    TextPiece,
    count_empty_gaps,
    has_progress,
    list_gaps,
    mark_gap,
    split_into_chunks,
)
from word_games.game.model import ItemId
from word_games.i18n import gettext as _
from word_games.i18n import ngettext
from word_games.ui import result_bar, widgets  # noqa: F401  registers kv rules
from word_games.ui.confetti import celebrate
from word_games.ui.keyboard import ENTER_KEYS
from word_games.ui.widgets import (
    TextField,
    ask_to_confirm,
    scroll_into_view,
)


def describe_submission(empty: int) -> str:
    checked = _("Answers cannot be changed once they are checked.")
    if empty == 0:
        return _("Grade your answers? {checked}").format(checked=checked)
    return ngettext(
        "{count} gap is empty. Grade anyway? {checked}",
        "{count} gaps are empty. Grade anyway? {checked}",
        empty,
    ).format(count=empty, checked=checked)


class SentenceText(Label):
    """A word of the sentence, as wide as it is."""


class GapField(TextField):
    """Every empty gap is equally wide, so its width tells nothing about
    the answer."""


class CheckedAnswer(BoxLayout):
    """What was typed, with its mark, and the correct answer if shown."""

    text = StringProperty()
    mark = OptionProperty(GapMark.empty, options=list(GapMark))
    correction = StringProperty()


class SentenceLine(StackLayout):
    """A sentence, breaking into as many lines as it needs."""


class GapSheet(FocusBehavior, BoxLayout):
    """Holds the sentences. Once they are checked no field is left to take
    the keyboard, so the sheet does, for Enter to close the game."""

    __events__ = ("on_finish",)

    def on_finish(self) -> None: ...

    def keyboard_on_key_down(
        self,
        _window: object,
        keycode: tuple[int, str],
        _text: str,
        _modifiers: list[str],
    ) -> bool:
        if keycode[1] in ENTER_KEYS:
            self.dispatch("on_finish")
            return True
        return False

    def keyboard_on_key_up(
        self, _window: object, _keycode: tuple[int, str]
    ) -> bool:
        """Keeps the keyboard when Esc is released, as `CellGrid` does."""
        return True


class FillGapsPlayer(BoxLayout):
    exercise = ObjectProperty()
    case_sensitive = BooleanProperty(defaultvalue=False)
    checking = BooleanProperty(defaultvalue=False)
    submitted = BooleanProperty(defaultvalue=False)
    verdict = StringProperty()
    show_shortcuts = BooleanProperty(defaultvalue=False)

    __events__ = ("on_submit", "on_close")

    def __init__(self, **kwargs: object) -> None:
        self._asking_to_submit = False
        self._fields: dict[ItemId, GapField] = {}
        super().__init__(**kwargs)
        self.case_sensitive = self.exercise.case_sensitive
        self.retake()

    def on_submit(self, answers: StudentAnswers) -> None: ...

    def on_close(self) -> None: ...

    def take_keyboard(self) -> None:
        """Goes to the first empty gap."""
        if self._is_locked():
            self.ids.sheet.focus = True
            return
        fields = list(self._fields.values())
        empty = (field for field in fields if not field.text.strip())
        next(empty, fields[0]).focus = True

    def go_to_next_gap(self, gap: ItemId) -> None:
        """Enter: to the next gap, and after the last one, submits."""
        gaps = list_gaps(self.exercise)
        place = gaps.index(gap) + 1
        if place == len(gaps):
            self.submit()
            return
        # A frame later: a field gives the keyboard up after Enter.
        following = self._fields[gaps[place]]
        Clock.schedule_once(lambda _dt: self._enter(following))

    def submit(self) -> None:
        """Asks first: answers cannot be changed once checked."""
        if self._is_locked() or self._asking_to_submit:
            return
        self._asking_to_submit = True
        prompt = ask_to_confirm(
            describe_submission(
                count_empty_gaps(self.exercise, self._read_texts())
            ),
            _("Grade"),
            self._send_answers,
        )
        prompt.bind(on_dismiss=self._stop_asking_to_submit)

    def finish(self) -> None:
        if self.submitted:
            self.close()

    def is_in_progress(self) -> bool:
        return not self._is_locked() and has_progress(self._read_texts())

    def show_result(self, grading: Grading) -> None:
        self.checking = False
        self.submitted = True
        for gap, field in self._fields.items():
            self._replace_field(
                field,
                CheckedAnswer(
                    text=field.text.strip(),
                    mark=mark_gap(gap, field.text, grading.correct),
                    correction=grading.revealed.get(gap, ""),
                ),
            )
        correct, total = grading.score
        self.verdict = (
            _("Full score!")
            if correct == total
            else ngettext(
                "{correct} of {total} gap correct",
                "{correct} of {total} gaps correct",
                total,
            ).format(correct=correct, total=total)
        )
        self.ids.result.show_score(correct, total)
        self.ids.sheet.is_focusable = True
        self.ids.sheet.focus = True
        if correct == total:
            celebrate()

    def show_failure(self, error: Exception) -> None:
        self.checking = False
        self.verdict = _("Your answers could not be checked: {error}").format(
            error=error
        )

    def retake(self) -> None:
        self.submitted = False
        self.verdict = ""
        self.ids.result.clear_score()
        self.ids.sheet.focus = False
        self.ids.sheet.is_focusable = False
        self._fields = {}
        self.ids.sheet.clear_widgets()
        for number, sentence in enumerate(self.exercise.sentences, start=1):
            self.ids.sheet.add_widget(self._build_line(number, sentence))

    def toggle_shortcuts(self) -> None:
        self.show_shortcuts = not self.show_shortcuts

    def close(self) -> None:
        self.dispatch("on_close")

    def _build_line(self, number: int, sentence: OpenSentence) -> SentenceLine:
        line = SentenceLine()
        line.add_widget(SentenceText(text=f"{number}.", bold=True))
        for chunk in split_into_chunks(sentence):
            line.add_widget(self._build_chunk(chunk))
        return line

    def _build_chunk(self, chunk: Chunk) -> Widget:
        widget = BoxLayout(size_hint=(None, None))
        widget.bind(minimum_size=widget.setter("size"))
        for piece in chunk:
            match piece:
                case TextPiece(text):
                    widget.add_widget(SentenceText(text=text))
                case GapPiece(gap):
                    widget.add_widget(self._build_field(gap))
        return widget

    def _build_field(self, gap: ItemId) -> GapField:
        field = GapField()
        field.bind(
            on_text_validate=lambda _field: self.go_to_next_gap(gap),
            focus=self._scroll_to_focused,
        )
        self.bind(checking=field.setter("disabled"))
        self._fields[gap] = field
        return field

    def _replace_field(self, field: GapField, answer: CheckedAnswer) -> None:
        chunk = field.parent
        place = chunk.children.index(field)
        field.focus = False
        chunk.remove_widget(field)
        chunk.add_widget(answer, index=place)

    def _scroll_to_focused(self, field: GapField, focused: bool) -> None:  # noqa: FBT001
        if focused and field.get_root_window() is not None:
            scroll_into_view(self.ids.scroll, field)

    def _enter(self, field: GapField) -> None:
        if field.parent is not None and not self._is_locked():
            field.focus = True

    def _read_texts(self) -> StudentAnswers:
        return {gap: field.text for gap, field in self._fields.items()}

    def _send_answers(self) -> None:
        self._asking_to_submit = False
        if self._is_locked():
            return
        self.checking = True
        self.dispatch("on_submit", self._read_texts())

    def _stop_asking_to_submit(self, *_args: object) -> None:
        self._asking_to_submit = False

    def _is_locked(self) -> bool:
        return self.checking or self.submitted


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
