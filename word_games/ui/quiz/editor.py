"""Quiz editor: the questions in a strip of boxes, the one picked, and the
quiz's choices about answers, going back and time.

The rules live in `word_games.game.quiz_draft`. Pictures and sounds are
prepared in the background as they are added and kept here until the quiz
is saved: a picture compressed, a sound converted to a clip.
"""

from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Final

from kivy.lang import Builder
from kivy.properties import (
    BooleanProperty,
    NumericProperty,
    ObjectProperty,
    OptionProperty,
    StringProperty,
)
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget

from word_games.assignment.authoring import EditableGame
from word_games.assignment.controller import require_title
from word_games.clip import Clip, ClipName, measure_clip, store_clip
from word_games.clip_import import SOUND_SUFFIXES, import_clip
from word_games.error import GameEditorError
from word_games.game.model import GameType
from word_games.game.quiz import (
    OPTION_LETTERS,
    Quiz,
    RevealMode,
    TimerMode,
)
from word_games.game.quiz_draft import (
    DraftQuestion,
    QuestionKey,
    QuizDraft,
    add_question,
    build_quiz,
    find_problem,
    find_question,
    is_empty,
    list_pictures,
    list_sounds,
    move_option,
    move_question,
    remove_question,
    reopen_quiz,
    set_correct,
    set_option,
    set_option_count,
    set_picture,
    set_reveal,
    set_sound,
    set_text,
    set_timer,
    toggle_going_back,
)
from word_games.i18n import gettext as _
from word_games.io_ import locate_clip_folder
from word_games.media import Media
from word_games.picture import (
    PICTURE_SUFFIXES,
    Picture,
    PictureName,
    PixelData,
    compress_picture,
    decode_picture,
)
from word_games.ui import (  # noqa: F401  registers the kv widgets
    game_settings,
    widgets,
)
from word_games.ui.background import run_in_background
from word_games.ui.card_grid import MAX_CARD_PIXELS, build_texture
from word_games.ui.clip_player import play_clip, stop_clip
from word_games.ui.effort import format_duration
from word_games.ui.file_chooser import (
    MediaChooser,
    locate_music,
    locate_pictures,
)
from word_games.ui.hover import HoverBehavior
from word_games.ui.palette import palette
from word_games.ui.question_strip import (  # noqa: F401  used in kv
    BoxLook,
    QuestionStrip,
)
from word_games.ui.saving import SavesGame
from word_games.ui.score_gauge import blend_colors
from word_games.ui.tooltip import TooltipBehavior
from word_games.ui.widgets import ask_to_confirm


if TYPE_CHECKING:
    from kivy.graphics.texture import Texture

    from word_games.ui.question_strip import Rgba


# How far each box goes from the surface colour towards the accent: the
# question added first is the palest, the one added last the strongest.
# The strongest stays soft enough for its number to be read.
_PALEST_SHADE: Final = 0.12
_STRONGEST_SHADE: Final = 0.6


def shade_questions(keys: Sequence[QuestionKey]) -> list["Rgba"]:
    """The colour of each question, from the order the questions were
    added in, so that a moved question keeps its colour."""
    ranks = {key: rank for rank, key in enumerate(sorted(keys))}
    return [
        blend_colors(
            palette.surface,
            palette.accent,
            _PALEST_SHADE
            + (_STRONGEST_SHADE - _PALEST_SHADE)
            * _place_on_scale(ranks[key], len(keys)),
        )
        for key in keys
    ]


def _place_on_scale(rank: int, count: int) -> float:
    """0 for the first of `count`, 1 for the last; a lone one is the last."""
    return rank / (count - 1) if count > 1 else 1.0


class OptionGrip(TooltipBehavior, HoverBehavior, Widget):
    pass


class OptionRow(BoxLayout):
    """Dragged up or down by its grip; `on_dropped` fires once it is let
    go, where it was dropped."""

    index = NumericProperty()
    letter = StringProperty()
    text = StringProperty()
    right = BooleanProperty(defaultvalue=False)
    dragged = BooleanProperty(defaultvalue=False)

    __events__ = ("on_text_edited", "on_marked_right", "on_dropped")

    def on_text_edited(self, text: str) -> None: ...

    def on_marked_right(self) -> None: ...

    def on_dropped(self) -> None: ...

    def on_touch_down(self, touch: object) -> bool:
        if not self.ids.grip.collide_point(*touch.pos):  # type: ignore[attr-defined]
            return bool(super().on_touch_down(touch))
        touch.grab(self)  # type: ignore[attr-defined]
        self.dragged = True
        self._draw_on_top()
        return True

    def on_touch_move(self, touch: object) -> bool:
        if touch.grab_current is not self:  # type: ignore[attr-defined]
            return bool(super().on_touch_move(touch))
        self.y += touch.dy  # type: ignore[attr-defined]
        return True

    def on_touch_up(self, touch: object) -> bool:
        if touch.grab_current is not self:  # type: ignore[attr-defined]
            return bool(super().on_touch_up(touch))
        touch.ungrab(self)  # type: ignore[attr-defined]
        self.dragged = False
        self.dispatch("on_dropped")
        return True

    def _draw_on_top(self) -> None:
        """Over the rows it passes; only the drawing order changes, the
        order of the rows stays."""
        if self.parent is not None:
            self.parent.canvas.remove(self.canvas)
            self.parent.canvas.add(self.canvas)


def find_option_place(rows: Sequence[OptionRow], moved: OptionRow) -> int:
    """Among the other rows, top to bottom: after every one whose middle
    lies above the middle of the dropped row."""
    return sum(
        1 for row in rows if row is not moved and row.center_y > moved.center_y
    )


class QuizEditor(SavesGame, BoxLayout):
    game_type = GameType.quiz

    draft = ObjectProperty(QuizDraft())
    current = NumericProperty(0)
    # The draft's own, for the kv rules (see `MemoryEditor`).
    reveal = OptionProperty(RevealMode.at_end, options=list(RevealMode))
    allows_going_back = BooleanProperty(defaultvalue=True)
    timer_mode = OptionProperty(TimerMode.off, options=list(TimerMode))
    timer_seconds = NumericProperty(30)
    question_text = StringProperty()
    option_count = NumericProperty(4)
    picture = ObjectProperty(None, allownone=True)
    has_sound = BooleanProperty(defaultvalue=False)
    sound_length = StringProperty()
    problem = StringProperty()
    show_legend = BooleanProperty(defaultvalue=False)

    def __init__(self, **kwargs: object) -> None:
        self._pictures: dict[PictureName, Picture] = {}
        self._textures: dict[PictureName, Texture] = {}
        self._clips: dict[ClipName, Clip] = {}
        self._options: list[OptionRow] = []
        self._picture_folder: Path | None = None
        self._sound_folder: Path | None = None
        super().__init__(**kwargs)
        self._show_draft()
        self._mark_saved()
        palette.bind(theme_name=self._show_draft)

    def open_game(self, saved: EditableGame, quiz: Quiz) -> None:
        self._opened = saved.source
        self._pictures = dict(saved.pictures)
        self._textures = {
            name: build_texture(pixels)
            for name, pixels in saved.previews.items()
        }
        self._clips = dict(saved.sounds)
        self.draft = reopen_quiz(quiz)
        self.assignment_title = saved.source.title
        self._mark_saved()

    # Questions

    def add_question(self) -> None:
        if self._attempt(lambda: add_question(self.draft)):
            self.current = self.draft.questions[-1].key

    def remove_question(self, place: int) -> None:
        """Asks first, unless the question is still empty."""
        question = self.draft.questions[place]
        if is_empty(question):
            self._remove_question(place)
            return
        ask_to_confirm(
            _("Remove question {number}? It cannot be brought back.").format(
                number=place + 1
            ),
            _("Remove"),
            partial(self._remove_question, place),
        )

    def _remove_question(self, place: int) -> None:
        """The editor moves to a neighbour first: it must never show a
        question that is gone."""
        questions = self.draft.questions
        key = questions[place].key
        if len(questions) > 1 and self.current == key:
            following = place + 1 if place + 1 < len(questions) else place - 1
            self.current = questions[following].key
        self._attempt(lambda: remove_question(self.draft, key))

    def move_question(self, place: int, target: int) -> None:
        key = self.draft.questions[place].key
        self._attempt(lambda: move_question(self.draft, key, target))

    def pick_question(self, place: int) -> None:
        self.current = self.draft.questions[place].key

    def edit_text(self, text: str) -> None:
        self._edit(lambda: set_text(self.draft, self.current, text))

    def edit_option(self, index: int, text: str) -> None:
        self._edit(lambda: set_option(self.draft, self.current, index, text))

    def mark_right(self, index: int) -> None:
        self._attempt(lambda: set_correct(self.draft, self.current, index))

    def move_option(self, index: int, place: int) -> None:
        self._attempt(
            lambda: move_option(self.draft, self.current, index, place)
        )
        # Back into line, also when it was dropped where it was.
        self.ids.options.do_layout()

    def choose_option_count(self, count: int) -> None:
        self._attempt(lambda: set_option_count(self.draft, self.current, count))

    # Choices about the whole quiz

    def choose_reveal(self, reveal: RevealMode) -> None:
        self._attempt(lambda: set_reveal(self.draft, reveal))

    def toggle_going_back(self) -> None:
        self._attempt(lambda: toggle_going_back(self.draft))

    def choose_timer(self, mode: TimerMode, seconds: str) -> None:
        if not seconds.isdigit():
            self.hint = _("The time limit must be a whole number of seconds.")
            return
        self._attempt(lambda: set_timer(self.draft, mode, int(seconds)))

    # Pictures and sounds

    def pick_picture(self) -> None:
        key = self.current
        chooser = MediaChooser(
            heading=_("Choose a picture (PNG or JPG)"),
            folder=str(self._picture_folder or locate_pictures()),
            suffixes=list(PICTURE_SUFFIXES),
        )
        chooser.bind(
            on_choose=lambda _chooser, path: self.add_picture(key, path)
        )
        chooser.open()

    def add_picture(self, key: QuestionKey, path: Path) -> None:
        self._picture_folder = path.parent
        self.hint = _("Adding {file}…").format(file=path.name)
        run_in_background(
            partial(_prepare_picture, path),
            on_done=partial(self._keep_picture, key),
            on_error=self._report_failure,
        )

    def remove_picture(self) -> None:
        self._attempt(lambda: set_picture(self.draft, self.current, None))

    def pick_sound(self) -> None:
        key = self.current
        chooser = MediaChooser(
            heading=_("Choose a sound (WAV)"),
            folder=str(self._sound_folder or locate_music()),
            suffixes=list(SOUND_SUFFIXES),
        )
        chooser.bind(on_choose=lambda _chooser, path: self.add_sound(key, path))
        chooser.open()

    def add_sound(self, key: QuestionKey, path: Path) -> None:
        self._sound_folder = path.parent
        self.hint = _("Adding {file}…").format(file=path.name)
        run_in_background(
            partial(import_clip, path),
            on_done=partial(self._keep_sound, key),
            on_error=self._report_failure,
        )

    def remove_sound(self) -> None:
        stop_clip()
        self._attempt(lambda: set_sound(self.draft, self.current, None))

    def play_sound(self) -> None:
        name = find_question(self.draft, self.current).sound
        if name is None:
            return
        run_in_background(
            partial(store_clip, self._clips[name], locate_clip_folder()),
            on_done=play_clip,
            on_error=self._report_failure,
        )

    def _keep_picture(
        self, key: QuestionKey, prepared: tuple[Picture, PixelData]
    ) -> None:
        picture, pixels = prepared
        self._pictures[picture.name] = picture
        self._textures[picture.name] = build_texture(pixels)
        self._attempt(lambda: set_picture(self.draft, key, picture.name))

    def _keep_sound(self, key: QuestionKey, clip: Clip) -> None:
        self._clips[clip.name] = clip
        self._attempt(lambda: set_sound(self.draft, key, clip.name))

    def _report_failure(self, error: Exception) -> None:
        self.hint = str(error)

    # Saving

    def save(self) -> None:
        try:
            title = require_title(self.assignment_title)
            quiz = build_quiz(self.draft)
        except GameEditorError as error:
            self.hint = str(error)
            return
        media = Media(
            pictures=tuple(
                self._pictures[name]
                for name in sorted(list_pictures(self.draft))
            ),
            sounds=tuple(
                self._clips[name] for name in sorted(list_sounds(self.draft))
            ),
        )
        self._start_saving(title, quiz.model_dump(mode="json"), media)

    # Showing the draft

    def on_draft(self, *_args: object) -> None:
        self._show_draft()

    def on_current(self, *_args: object) -> None:
        stop_clip()
        self._show_draft()

    def _show_draft(self, *_args: object) -> None:
        settings = self.draft.settings
        self.reveal = settings.reveal
        self.allows_going_back = settings.allows_going_back
        self.timer_mode = settings.timer.mode
        self.timer_seconds = settings.timer.seconds
        questions = self.draft.questions
        shades = shade_questions([question.key for question in questions])
        self.ids.strip.show_boxes(
            [
                BoxLook(
                    shade=shade,
                    current=question.key == self.current,
                    problem=find_problem(question) is not None,
                )
                for question, shade in zip(questions, shades, strict=True)
            ]
        )
        self._show_question(find_question(self.draft, self.current))

    def _show_question(self, question: DraftQuestion) -> None:
        number = [q.key for q in self.draft.questions].index(question.key) + 1
        problem = find_problem(question)
        self.problem = (
            _("Question {number}: {problem}").format(
                number=number, problem=problem
            )
            if problem
            else ""
        )
        self.question_text = question.text
        self.option_count = len(question.options)
        self.picture = self._textures.get(question.picture or "")
        self.has_sound = question.sound is not None
        clip = self._clips.get(question.sound or "")
        self.sound_length = (
            format_duration(round(measure_clip(clip))) if clip else ""
        )
        self._show_options(question)

    def _show_options(self, question: DraftQuestion) -> None:
        """Keeps the rows there are, so an option being typed keeps its
        cursor."""
        container = self.ids.options
        while len(self._options) > len(question.options):
            container.remove_widget(self._options.pop())
        while len(self._options) < len(question.options):
            row = OptionRow(index=len(self._options))
            row.bind(
                on_text_edited=lambda row, text: self.edit_option(
                    row.index, text
                ),
                on_marked_right=lambda row: self.mark_right(row.index),
                on_dropped=lambda row: self.move_option(
                    row.index, find_option_place(self._options, row)
                ),
            )
            self._options.append(row)
            container.add_widget(row)
        for index, (row, text) in enumerate(
            zip(self._options, question.options, strict=True)
        ):
            row.letter = f"{OPTION_LETTERS[index]}."
            row.text = text
            row.right = question.correct == index

    def _edit(self, edit: Callable[[], QuizDraft]) -> None:
        """For a text field, which also fires when the draft fills it."""
        draft = edit()
        if draft != self.draft:
            self.draft = draft
            self.hint = ""

    def _attempt(self, edit: Callable[[], QuizDraft]) -> bool:
        try:
            self.draft = edit()
        except GameEditorError as error:
            self.hint = str(error)
            return False
        self.hint = ""
        return True


def _prepare_picture(path: Path) -> tuple[Picture, PixelData]:
    picture = compress_picture(path)
    return picture, decode_picture(picture.data, MAX_CARD_PIXELS)


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
