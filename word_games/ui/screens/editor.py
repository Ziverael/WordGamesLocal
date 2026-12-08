from pathlib import Path
from typing import TYPE_CHECKING

from kivy.lang import Builder
from kivy.properties import ObjectProperty, StringProperty
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen
from kivy.uix.widget import Widget

from word_games.game.crossword import CrosswordLayout
from word_games.game.model import GameType
from word_games.i18n import gettext as _
from word_games.ui import widgets  # noqa: F401  registers the kv widgets
from word_games.ui.crossword.editor import CrosswordEditor
from word_games.ui.game_catalog import (
    GameSelection,
    describe_selection,
    find_description,
)
from word_games.ui.memory.editor import MemoryEditor
from word_games.ui.palette import palette


if TYPE_CHECKING:
    from kivy.uix.boxlayout import BoxLayout


class EditorScreen(Screen):
    heading = StringProperty()
    selection = ObjectProperty(None, allownone=True)

    def describe_unsaved_work(self) -> str | None:
        editor = next(
            (
                child
                for child in self.ids.content.children
                if isinstance(child, CrosswordEditor | MemoryEditor)
            ),
            None,
        )
        if editor is None or not editor.has_unsaved_changes():
            return None
        return _("This game has changes that are not saved.")

    def edit_new_game(self, selection: GameSelection) -> None:
        self.selection = selection
        self.heading = _("New game: {game}").format(
            game=describe_selection(selection)
        )
        self.ids.title.text = ""
        self.ids.content.clear_widgets()
        self.ids.content.add_widget(self._build_game_editor(selection))

    def _build_game_editor(self, selection: GameSelection) -> Widget:
        editor: None | BoxLayout = None
        match selection.game_type:
            case GameType.crossword:
                editor = CrosswordEditor(
                    layout=selection.subtype or CrosswordLayout.freeform,
                    description=_(find_description(selection)),
                )
            case GameType.memory:
                editor = MemoryEditor()
            case _:
                ...
        if editor is None:
            return Label(
                text=_(
                    "The content editor for this game is not available yet."
                ),
                color=palette.text_muted,
            )
        self.ids.title.bind(text=editor.setter("assignment_title"))
        return editor


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
