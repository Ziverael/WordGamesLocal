from pathlib import Path
from typing import assert_never

from kivy.lang import Builder
from kivy.properties import ObjectProperty, StringProperty
from kivy.uix.screenmanager import Screen
from kivy.uix.widget import Widget

from word_games.assignment.authoring import EditableGame
from word_games.game.crossword import Crossword, CrosswordLayout
from word_games.game.fill_gaps import FillGaps
from word_games.game.matching import Matching, MatchingLayout
from word_games.game.memory import Memory
from word_games.game.model import GameType
from word_games.game.quiz import Quiz
from word_games.i18n import gettext as _
from word_games.ui import widgets  # noqa: F401  registers the kv widgets
from word_games.ui.crossword.editor import CrosswordEditor
from word_games.ui.fill_gaps.editor import FillGapsEditor
from word_games.ui.game_catalog import (
    GameSelection,
    describe_selection,
    find_description,
)
from word_games.ui.matching.editor import MatchingEditor
from word_games.ui.memory.editor import MemoryEditor
from word_games.ui.quiz.editor import QuizEditor
from word_games.ui.saving import SavesGame


class EditorScreen(Screen):
    heading = StringProperty()
    selection = ObjectProperty(None, allownone=True)

    def describe_unsaved_work(self) -> str | None:
        editor = self._find_editor()
        if editor is None or not editor.has_unsaved_changes():
            return None
        return _("This game has changes that are not saved.")

    def edit_new_game(self, selection: GameSelection) -> None:
        heading = _("New game: {game}").format(
            game=describe_selection(selection)
        )
        self._show_editor(
            selection, self._build_game_editor(selection), heading, title=""
        )

    def edit_saved_game(self, saved: EditableGame) -> None:
        editor: SavesGame
        match saved.game:
            case Crossword() as crossword:
                selection = GameSelection(GameType.crossword, crossword.layout)
                editor = _build_crossword_editor(selection)
                editor.open_game(saved, crossword)
            case Memory() as memory:
                selection = GameSelection(GameType.memory)
                editor = MemoryEditor()
                editor.open_game(saved, memory)
            case Matching() as matching:
                selection = GameSelection(GameType.matching, matching.layout)
                editor = _build_matching_editor(selection)
                editor.open_game(saved, matching)
            case Quiz() as quiz:
                selection = GameSelection(GameType.quiz)
                editor = QuizEditor()
                editor.open_game(saved, quiz)
            case FillGaps() as fill_gaps:
                selection = GameSelection(GameType.fill_gaps)
                editor = FillGapsEditor()
                editor.open_game(saved, fill_gaps)
            case _:
                # No other game has an editor that could have saved it.
                return
        heading = _("Edit game: {game}").format(
            game=describe_selection(selection)
        )
        self._show_editor(selection, editor, heading, saved.source.title)

    def _show_editor(
        self, selection: GameSelection, editor: Widget, heading: str, title: str
    ) -> None:
        """The title is written before the editor follows the field, so
        the last game's editor does not hand its title on."""
        self.selection = selection
        self.heading = heading
        self.ids.title.text = title
        if isinstance(editor, SavesGame):
            self.ids.title.bind(text=editor.follow_title)
        self.ids.content.clear_widgets()
        self.ids.content.add_widget(editor)

    def _find_editor(self) -> SavesGame | None:
        return next(
            (
                child
                for child in self.ids.content.children
                if isinstance(child, SavesGame)
            ),
            None,
        )

    def _build_game_editor(self, selection: GameSelection) -> Widget:
        match selection.game_type:
            case GameType.crossword:
                return _build_crossword_editor(selection)
            case GameType.matching:
                return _build_matching_editor(selection)
            case GameType.memory:
                return MemoryEditor()
            case GameType.fill_gaps:
                return FillGapsEditor()
            case GameType.quiz:
                return QuizEditor()
            case _:
                assert_never(selection.game_type)


def _build_crossword_editor(selection: GameSelection) -> CrosswordEditor:
    return CrosswordEditor(
        layout=selection.subtype or CrosswordLayout.freeform,
        description=_(find_description(selection)),
    )


def _build_matching_editor(selection: GameSelection) -> MatchingEditor:
    return MatchingEditor(
        layout=selection.subtype or MatchingLayout.side_by_side,
        description=_(find_description(selection)),
    )


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
