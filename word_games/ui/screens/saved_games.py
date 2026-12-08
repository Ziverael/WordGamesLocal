"""Saved games: every game file in Documents/Word Games, in both clients.

An entry shows its title and best score; pressing it unfolds the game type,
the subtype with its icon, and the date the file appeared on this computer.
The bar on its left tells not played, completed and perfect games apart.
Reading the folder and deleting files run in the background.

Typing in the search field leaves only the games with that phrase in their
title. The teacher client adds editing (see
`word_games.ui.screens.teacher_games`).
"""

from functools import partial
from pathlib import Path
from typing import Final

from kivy.lang import Builder
from kivy.properties import (
    BooleanProperty,
    ObjectProperty,
    StringProperty,
)
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.screenmanager import Screen

from word_games.assignment.controller import (
    filter_by_title,
    list_saved_games,
    remove_saved_game,
)
from word_games.assignment.model import (
    PlayStatus,
    SavedGame,
    SavedGames,
    SavedGameWithChecksum,
)
from word_games.game.model import GameType
from word_games.i18n import gettext as _
from word_games.i18n import gettext_noop as N_
from word_games.io_ import locate_saved_games_folder
from word_games.ui import widgets  # noqa: F401  registers the kv widgets
from word_games.ui.background import run_in_background
from word_games.ui.effort import NO_TIME, format_duration
from word_games.ui.game_labels import (
    GAME_LABELS,
    SUBTYPE_LABELS,
    find_game_icon,
)
from word_games.ui.hover import HoverBehavior
from word_games.ui.shared_route import SharedRoute
from word_games.ui.widgets import ConfirmPrompt


# Shown in place of the best score before the first play.
_NO_SCORE: Final = "\N{EN DASH}"
_TIMED_GAMES: Final = frozenset({GameType.memory})
_STATUS_NAMES: Final = {
    PlayStatus.not_played: N_("Not played yet"),
    PlayStatus.completed: N_("Completed"),
    PlayStatus.perfect: N_("Full score"),
}


class EntryToggle(HoverBehavior, ButtonBehavior, BoxLayout):
    """The title row of an entry: pressing it unfolds the details."""


class SavedGameEntry(BoxLayout):
    path = ObjectProperty()
    title = StringProperty()
    score = StringProperty()
    status = StringProperty(PlayStatus.not_played)
    status_name = StringProperty()
    game_name = StringProperty()
    subtype_name = StringProperty()
    icon = StringProperty()
    saved_on = StringProperty()
    expanded = BooleanProperty(defaultvalue=False)
    editable = BooleanProperty(defaultvalue=False)

    __events__ = ("on_play", "on_edit", "on_remove")

    def on_play(self) -> None: ...

    def on_edit(self) -> None: ...

    def on_remove(self) -> None: ...


class SavedGamesScreen(Screen):
    heading = StringProperty(N_("Play"))
    editable = BooleanProperty(defaultvalue=False)
    phrase = StringProperty()
    message = StringProperty()
    loading = BooleanProperty(defaultvalue=False)

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._cache: dict[Path, SavedGameWithChecksum] = {}
        self._listed = SavedGames([], [])
        self._entries: dict[Path, SavedGameEntry] = {}

    def on_pre_enter(self, *_args: object) -> None:
        self.refresh()

    def refresh(self) -> None:
        self.loading = True
        run_in_background(
            partial(list_saved_games, locate_saved_games_folder(), self._cache),
            on_done=self._show_games,
            on_error=self._report_failure,
        )

    def play(self, entry: SavedGameEntry) -> None:
        player = self.manager.get_screen(SharedRoute.player)
        player.open_game(entry.path)
        self.manager.show(SharedRoute.player)

    def edit(self, entry: SavedGameEntry) -> None:
        """Only for a screen that is `editable`."""

    def confirm_removal(self, entry: SavedGameEntry) -> None:
        prompt = ConfirmPrompt(
            message=_(
                "Remove “{title}”? This deletes {file} from {folder} and"
                " cannot be undone."
            ).format(
                title=entry.title,
                file=entry.path.name,
                folder=entry.path.parent,
            ),
            confirm_text=_("Remove"),
        )
        prompt.bind(on_confirm=lambda _prompt: self._remove(entry.path))
        prompt.open()

    def _remove(self, path: Path) -> None:
        run_in_background(
            partial(remove_saved_game, path, locate_saved_games_folder()),
            on_done=lambda _result: self.refresh(),
            on_error=self._report_failure,
        )

    def _show_games(self, saved: SavedGames) -> None:
        self.loading = False
        self._listed = saved
        self._entries = {
            game.path: self._build_entry(game) for game in saved.games
        }
        self._show_matching()

    def _build_entry(self, game: SavedGame) -> SavedGameEntry:
        entry = build_entry(game)
        entry.editable = self.editable
        entry.bind(
            on_play=self.play,
            on_edit=self.edit,
            on_remove=self.confirm_removal,
        )
        return entry

    def on_phrase(self, *_args: object) -> None:
        self._show_matching()

    def _show_matching(self) -> None:
        """Entries are kept, so one that was unfolded stays so."""
        matching = filter_by_title(self._listed.games, self.phrase)
        self.ids.games.clear_widgets()
        for game in matching:
            self.ids.games.add_widget(self._entries[game.path])
        if self._listed.games and not matching:
            self.message = _("No game has “{phrase}” in its title.").format(
                phrase=self.phrase.strip()
            )
        else:
            self.message = describe_listing(
                self._listed, locate_saved_games_folder()
            )

    def _report_failure(self, error: Exception) -> None:
        self.loading = False
        self.message = _("Something went wrong: {error}").format(error=error)


def describe_score(game: SavedGame) -> str:
    """The record time of a game played for time, which only a full score
    sets, or else the points."""
    if game.game_type in _TIMED_GAMES:
        if game.effort is None or game.best != game.total:
            return NO_TIME
        return format_duration(game.effort.seconds)
    best = _NO_SCORE if game.best is None else str(game.best)
    return f"{best} / {game.total}"


def build_entry(game: SavedGame) -> SavedGameEntry:
    subtype = SUBTYPE_LABELS.get(game.subtype) if game.subtype else None
    return SavedGameEntry(
        path=game.path,
        title=game.title,
        score=describe_score(game),
        status=game.status,
        status_name=_(_STATUS_NAMES[game.status]),
        game_name=_(GAME_LABELS[game.game_type].title),
        subtype_name=_(subtype.title) if subtype else "",
        icon=find_game_icon(game.game_type, game.subtype),
        saved_on=game.saved_at.astimezone().strftime(
            # Translators: a strftime date format. The month name (%b) is
            # always English, so prefer the month's number (%m).
            _("%d %b %Y, %H:%M")
        ),
    )


def describe_listing(saved: SavedGames, folder: Path) -> str:
    parts = []
    if not saved.games:
        parts.append(
            _("No saved games yet. Game files in {folder} appear here.").format(
                folder=folder
            )
        )
    if saved.unreadable:
        names = ", ".join(path.name for path in saved.unreadable)
        parts.append(
            _("These files are not valid games: {files}.").format(files=names)
        )
    return " ".join(parts)


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
