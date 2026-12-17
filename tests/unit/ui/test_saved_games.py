from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import Mock

import pytest
from kivy.clock import Clock
from kivy.input.motionevent import MotionEvent
from pytest_mock import MockerFixture

from word_games.assignment.model import (
    Effort,
    PlayStatus,
    SavedGame,
    SavedGames,
)
from word_games.game.crossword import CrosswordLayout
from word_games.game.matching import MatchingLayout
from word_games.game.model import GameType
from word_games.ui import game_labels as _game_labels
from word_games.ui.navigation import Navigator
from word_games.ui.screens import saved_games as _saved_games
from word_games.ui.screens.player import PlayerScreen
from word_games.ui.shared_route import SharedRoute
from word_games.ui.widgets import PillButton


pytestmark = pytest.mark.atomic


def saved_game(
    best: int | None = None, status: PlayStatus = PlayStatus.not_played
) -> SavedGame:
    return SavedGame(
        path=Path("/games/Animals.json"),
        title="Animals",
        game_type=GameType.crossword,
        subtype=CrosswordLayout.codeword,
        saved_at=datetime(2026, 11, 28, 9, 30, tzinfo=UTC),
        best=best,
        total=9,
        status=status,
    )


@pytest.mark.parametrize(
    ("game", "expected"),
    [
        pytest.param(
            saved_game(), ("\N{EN DASH} / 9", "Not played yet"), id="not-played"
        ),
        pytest.param(
            saved_game(best=7, status=PlayStatus.completed),
            ("7 / 9", "Completed"),
            id="completed",
        ),
        pytest.param(
            saved_game(best=9, status=PlayStatus.perfect),
            ("9 / 9", "Full score"),
            id="perfect",
        ),
    ],
)
def test_entry_shows_best_score_out_of_total(game, expected):
    # when
    entry = _saved_games.build_entry(game)

    # then
    assert (entry.score, entry.status_name) == expected


def test_entry_names_the_subtype_and_uses_its_icon():
    # when
    entry = _saved_games.build_entry(saved_game())

    # then
    assert (entry.game_name, entry.subtype_name, entry.icon) == (
        "Crossword",
        "Codeword",
        "crossword_codeword",
    )


@pytest.mark.parametrize(
    ("saved", "expected"),
    [
        pytest.param(SavedGames([saved_game()], []), "", id="games"),
        pytest.param(
            SavedGames([], []),
            "No saved games yet. Game files in /games appear here.",
            id="empty",
        ),
        pytest.param(
            SavedGames([saved_game()], [Path("/games/notes.json")]),
            "These files are not valid games: notes.json.",
            id="unreadable",
        ),
    ],
)
def test_listing_message_explains_empty_and_broken_folders(saved, expected):
    # when
    message = _saved_games.describe_listing(saved, Path("/games"))

    # then
    assert message == expected


@pytest.fixture
def run_in_background(mocker: MockerFixture) -> Mock:
    return mocker.patch.object(_saved_games, "run_in_background")


@pytest.fixture
def open_prompt(mocker: MockerFixture) -> Mock:
    return mocker.patch.object(
        _saved_games.ConfirmPrompt, "open", autospec=True
    )


def test_remove_asks_before_deleting(run_in_background, open_prompt):
    # given
    screen = _saved_games.SavedGamesScreen()
    entry = _saved_games.build_entry(saved_game())

    # when
    screen.confirm_removal(entry)

    # then
    assert (open_prompt.call_count, run_in_background.call_count) == (1, 0)


def test_confirming_removal_deletes_in_the_background(
    run_in_background, open_prompt
):
    # given
    screen = _saved_games.SavedGamesScreen()
    screen.confirm_removal(_saved_games.build_entry(saved_game()))
    prompt = open_prompt.call_args.args[0]

    # when
    prompt.dispatch("on_confirm")
    task = run_in_background.call_args.args[0]

    # then
    assert (task.func, task.args[0]) == (
        _saved_games.remove_saved_game,
        Path("/games/Animals.json"),
    )


def test_every_game_and_layout_has_a_label():
    # then
    assert (
        set(_game_labels.GAME_LABELS),
        set(_game_labels.SUBTYPE_LABELS),
    ) == (set(GameType), {*CrosswordLayout, *MatchingLayout})


@pytest.fixture
def open_game(mocker: MockerFixture) -> Mock:
    return mocker.patch.object(PlayerScreen, "open_game", autospec=True)


@pytest.fixture
def navigator(run_in_background) -> Navigator:
    navigator = Navigator(SharedRoute.saved_games)
    navigator.add_widget(
        _saved_games.SavedGamesScreen(name=SharedRoute.saved_games)
    )
    navigator.add_widget(PlayerScreen(name=SharedRoute.player))
    return navigator


def test_play_opens_the_player_on_the_entry_file(navigator, open_game):
    # given
    screen = navigator.get_screen(SharedRoute.saved_games)
    entry = _saved_games.build_entry(saved_game())

    # when
    screen.play(entry)

    # then
    assert (navigator.current, open_game.call_args.args[1]) == (
        SharedRoute.player,
        Path("/games/Animals.json"),
    )


class Click(MotionEvent):
    def depack(self, args: tuple[float, float]) -> None:
        self.is_touch = True
        self.sx, self.sy = args
        self.x, self.y = self.pos = args
        super().depack(args)


def release(click: Click) -> None:
    """As Kivy's event loop does: a widget that grabbed the touch on press
    gets the release itself."""
    for grabbed in list(click.grab_list):
        widget = grabbed()
        click.grab_current = widget
        widget.on_touch_up(click)
    click.grab_current = None


@pytest.mark.parametrize("label", ["Play", "Edit", "Remove"])
def test_entry_buttons_take_clicks_when_folded(label):
    # given
    entry = _saved_games.build_entry(saved_game())
    entry.editable = True
    entry.size = (800, entry.minimum_height)
    for _ in range(5):
        Clock.tick()
    button = next(
        child
        for child in entry.walk()
        if isinstance(child, PillButton) and child.text == label
    )
    pressed = Mock()
    entry.bind(on_play=pressed, on_edit=pressed, on_remove=pressed)
    click = Click("test", 1, button.center)

    # when
    entry.on_touch_down(click)
    release(click)

    # then
    assert pressed.call_count == 1


@pytest.mark.parametrize(
    ("best", "effort", "expected"),
    [
        pytest.param(
            9, Effort(tries=12, seconds=65), "1:05", id="every-pair-found"
        ),
        pytest.param(
            4, Effort(tries=12, seconds=65), "--:--", id="some-pairs-found"
        ),
        pytest.param(None, None, "--:--", id="not-played"),
    ],
)
def test_memory_shows_its_record_time(best, effort, expected):
    # given
    game = saved_game(best=best)._replace(
        game_type=GameType.memory, effort=effort
    )

    # when
    score = _saved_games.describe_score(game)

    # then
    assert score == expected


@pytest.fixture
def listing(run_in_background) -> _saved_games.SavedGamesScreen:
    screen = _saved_games.SavedGamesScreen()
    games = [
        saved_game()._replace(title=title, path=Path(f"/games/{title}.json"))
        for title in ("Animals", "Big cats")
    ]
    screen._show_games(SavedGames(games, []))
    return screen


def list_titles(screen: _saved_games.SavedGamesScreen) -> list[str]:
    return [entry.title for entry in reversed(screen.ids.games.children)]


@pytest.mark.parametrize(
    ("phrase", "expected"),
    [
        pytest.param("CAT", (["Big cats"], ""), id="some"),
        pytest.param("", (["Animals", "Big cats"], ""), id="cleared"),
        pytest.param("dog", ([], "No game has “dog” in its title."), id="none"),
    ],
)
def test_search_field_filters_the_list(listing, phrase, expected):
    # given
    listing.ids.search.text = "animals"

    # when
    listing.ids.search.text = phrase

    # then
    assert (list_titles(listing), listing.message) == expected


def test_filter_stays_when_the_list_is_read_again(listing):
    # given
    listing.ids.search.text = "cat"

    # when
    listing._show_games(listing._listed)

    # then
    assert list_titles(listing) == ["Big cats"]


def test_students_cannot_edit(listing):
    # then
    assert (
        listing.heading,
        [entry.editable for entry in listing.ids.games.children],
    ) == ("Play", [False, False])
