"""Player: loads a saved game and plays it.

The game file is loaded and checked in the background. Not every game can
be played yet. Answers are compared with the sealed key in the background
too, as scrypt is slow on purpose.

Only the student client keeps the best score in the game file
(`records_progress`). A teacher's test plays leave the file as exported, so
a teacher's score never travels to students.

Under the title are the game's rules, for every game; the "I" button
beside them shows the shortcuts of a game that can be played.
"""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import assert_never

from kivy.lang import Builder
from kivy.properties import BooleanProperty, ObjectProperty, StringProperty
from kivy.uix.screenmanager import Screen

from word_games.assignment.controller import (
    UnpackedMedia,
    check_choice,
    check_pair,
    check_placement,
    find_record,
    grade_and_record_attempt,
    grade_and_record_quiz,
    grade_attempt,
    grade_quiz,
    unpack_media,
    unpack_pictures,
)
from word_games.assignment.model import (
    Assignment,
    Effort,
    Grading,
    StudentAnswers,
)
from word_games.assignment.storage import load_assignment
from word_games.error import InvalidGameContentError
from word_games.game.crossword_play import load_puzzle
from word_games.game.factory import find_subtype
from word_games.game.fill_gaps_play import load_exercise
from word_games.game.matching_play import MatchingSheet, load_matching
from word_games.game.memory_play import (
    MemoryBoard,
    list_board_pictures,
    load_board,
)
from word_games.game.model import GameType, ItemId
from word_games.game.quiz_play import (
    QuizSheet,
    list_sheet_pictures,
    list_sheet_sounds,
    load_sheet,
)
from word_games.i18n import gettext as _
from word_games.io_ import locate_clip_folder
from word_games.picture import PictureName, PixelData
from word_games.ui import widgets  # noqa: F401  registers the kv widgets
from word_games.ui.background import run_in_background
from word_games.ui.card_grid import MAX_CARD_PIXELS, build_texture
from word_games.ui.clip_player import stop_clip
from word_games.ui.crossword_play.player import CrosswordPlayer
from word_games.ui.fill_gaps_play.player import FillGapsPlayer
from word_games.ui.game_rules import find_game_rules
from word_games.ui.matching_play.player import MatchingPlayer
from word_games.ui.memory_play.player import MemoryPlayer
from word_games.ui.quiz_play.player import QuizPlayer


type GamePlayer = (
    CrosswordPlayer
    | MatchingPlayer
    | MemoryPlayer
    | FillGapsPlayer
    | QuizPlayer
)


class PlayerScreen(Screen):
    heading = StringProperty()
    message = StringProperty()
    rules = StringProperty()
    player = ObjectProperty(None, allownone=True)
    # Follows the player's own, for the "I" button to show it.
    shows_shortcuts = BooleanProperty(defaultvalue=False)
    assignment = ObjectProperty(None, allownone=True)
    records_progress = BooleanProperty(defaultvalue=False)

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._path: Path | None = None

    def describe_unsaved_work(self) -> str | None:
        if self.player is None or not self.player.is_in_progress():
            return None
        return _("Your answers are not graded and will be lost.")

    def take_keyboard(self) -> None:
        if self.player is not None:
            self.player.take_keyboard()

    def open_game(self, path: Path) -> None:
        self._path = path
        self.assignment = None
        self.player = None
        self.shows_shortcuts = False
        self.rules = ""
        self.ids.game.clear_widgets()
        self.heading = path.stem
        self.message = _("Loading…")
        run_in_background(
            partial(load_assignment, path),
            on_done=self._unless_replaced(self._show_game),
            on_error=self._unless_replaced(self._report_failure),
        )

    def _unless_replaced[T](
        self, show: Callable[[T], None]
    ) -> Callable[[T], None]:
        """Drops what a slow file brings after another game was opened."""
        path = self._path

        def show_if_current(result: T) -> None:
            if self._path == path:
                show(result)

        return show_if_current

    def _show_game(self, assignment: Assignment) -> None:
        self.assignment = assignment
        self.heading = assignment.title
        self.rules = find_game_rules(
            assignment.game_type,
            find_subtype(assignment.game_type, assignment.content),
        )
        try:
            match assignment.game_type:
                case GameType.crossword:
                    puzzle = load_puzzle(assignment.content)
                    self._show_player(CrosswordPlayer(puzzle=puzzle))
                case GameType.matching:
                    self._show_matching(load_matching(assignment.content))
                case GameType.memory:
                    self._open_memory(load_board(assignment.content))
                case GameType.quiz:
                    self._open_quiz(load_sheet(assignment.content))
                case GameType.fill_gaps:
                    exercise = load_exercise(assignment.content)
                    self._show_player(FillGapsPlayer(exercise=exercise))
                case _:
                    assert_never(assignment.game_type)
        except InvalidGameContentError as error:
            self._report_failure(error)

    def _show_matching(self, sheet: MatchingSheet) -> None:
        player = MatchingPlayer(sheet=sheet)
        player.bind(on_check=self._check_placement)
        self._show_player(player)

    def _check_placement(
        self, player: MatchingPlayer, card: ItemId, target: ItemId
    ) -> None:
        run_in_background(
            partial(check_placement, self.assignment, card, target),
            on_done=partial(player.show_check, card),
            on_error=partial(player.show_check_failure, card),
        )

    def _open_memory(self, board: MemoryBoard) -> None:
        names = list_board_pictures(board)
        if not names:
            self._show_memory(board, {})
            return
        run_in_background(
            partial(
                unpack_pictures,
                self.assignment,
                names,
                MAX_CARD_PIXELS,
            ),
            on_done=self._unless_replaced(partial(self._show_memory, board)),
            on_error=self._unless_replaced(self._report_failure),
        )

    def _open_quiz(self, sheet: QuizSheet) -> None:
        run_in_background(
            partial(
                unpack_media,
                self.assignment,
                list_sheet_pictures(sheet),
                list_sheet_sounds(sheet),
                MAX_CARD_PIXELS,
                locate_clip_folder(),
            ),
            on_done=self._unless_replaced(partial(self._show_quiz, sheet)),
            on_error=self._unless_replaced(self._report_failure),
        )

    def _show_quiz(self, sheet: QuizSheet, media: UnpackedMedia) -> None:
        player = QuizPlayer(
            sheet=sheet,
            pictures={
                name: build_texture(pixels)
                for name, pixels in media.pictures.items()
            },
            sounds=media.sounds,
        )
        player.bind(on_check=self._check_choice)
        self._show_player(player)

    def _check_choice(
        self,
        player: QuizPlayer,
        item_id: ItemId,
        options: list[str],
        chosen: int,
    ) -> None:
        run_in_background(
            partial(check_choice, self.assignment, item_id, options, chosen),
            on_done=partial(player.show_mark, item_id),
            on_error=player.show_choice_failure,
        )

    def on_leave(self, *_args: object) -> None:
        stop_clip()

    def _show_memory(
        self, board: MemoryBoard, pictures: dict[PictureName, PixelData]
    ) -> None:
        player = MemoryPlayer(
            board=board,
            record=find_record(self.assignment),
            pictures={
                name: build_texture(pixels) for name, pixels in pictures.items()
            },
        )
        player.bind(on_compare=self._compare)
        self._show_player(player)

    def _show_player(self, player: GamePlayer) -> None:
        self.message = ""
        player.bind(
            on_submit=self._check,
            on_close=self._close,
            show_shortcuts=self.setter("shows_shortcuts"),
        )
        self.ids.game.clear_widgets()
        self.ids.game.add_widget(player)
        self.player = player

    def _compare(
        self, player: MemoryPlayer, first: ItemId, second: ItemId
    ) -> None:
        run_in_background(
            partial(check_pair, self.assignment, first, second),
            on_done=player.show_comparison,
            on_error=player.show_comparison_failure,
        )

    def _check(
        self,
        player: GamePlayer,
        answers: StudentAnswers,
        effort: Effort | None = None,
    ) -> None:
        if isinstance(player, QuizPlayer):
            task = self._grade_quiz(player, answers)
        elif self.records_progress and self._path is not None:
            task = partial(
                grade_and_record_attempt,
                self.assignment,
                answers,
                self._path,
                effort,
            )
        else:
            task = partial(grade_attempt, self.assignment, answers)
        run_in_background(
            task,
            on_done=partial(self._show_grading, player),
            on_error=player.show_failure,
        )

    def _grade_quiz(
        self, player: QuizPlayer, answers: StudentAnswers
    ) -> Callable[[], Grading]:
        options = {q.item_id: q.options for q in player.sheet.questions}
        if self.records_progress and self._path is not None:
            return partial(
                grade_and_record_quiz,
                self.assignment,
                answers,
                options,
                self._path,
            )
        return partial(grade_quiz, self.assignment, answers, options)

    def _show_grading(self, player: GamePlayer, grading: Grading) -> None:
        self.assignment = grading.assignment
        player.show_result(grading)

    def _close(self, _player: GamePlayer) -> None:
        self.manager.go_back()

    def _report_failure(self, error: Exception) -> None:
        self.message = _("This game cannot be opened: {error}").format(
            error=error
        )


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
