from pathlib import Path
from unittest.mock import Mock

import pytest
from pytest_mock import MockerFixture

from word_games.assignment.authoring import EditableGame, OpenedGame
from word_games.error import NotEditableError
from word_games.game.crossword import Crossword, CrosswordLayout
from word_games.game.memory import Memory
from word_games.game.model import GameType
from word_games.ui.crossword.editor import CrosswordEditor
from word_games.ui.game_catalog import GameSelection
from word_games.ui.memory.editor import MemoryEditor
from word_games.ui.navigation import Navigator
from word_games.ui.screens import teacher_games as _teacher_games
from word_games.ui.screens.editor import EditorScreen
from word_games.ui.screens.saved_games import SavedGameEntry
from word_games.ui.shared_route import SharedRoute
from word_games.ui.teacher_route import TeacherRoute


pytestmark = pytest.mark.atomic

PATH = Path("/games/Animals.json")
CROSSWORD = Crossword.model_validate(
    {
        "layout": "blocked_grid",
        "entries": [
            {
                "item_id": "horizontal-1",
                "number": 1,
                "clue": "Purrs",
                "answer": "CAT",
                "row": 0,
                "column": 0,
                "direction": "horizontal",
            }
        ],
    }
)
MEMORY = Memory.model_validate(
    {
        "variant": "two_words",
        "pairs": [
            {"first": {"text": a}, "second": {"text": b}}
            for a, b in (("go", "went"), ("be", "was"))
        ],
    }
)


@pytest.fixture
def run_in_background(mocker: MockerFixture) -> Mock:
    mocker.patch("word_games.ui.screens.saved_games.run_in_background")
    return mocker.patch.object(_teacher_games, "run_in_background")


@pytest.fixture
def navigator(run_in_background) -> Navigator:
    navigator = Navigator(SharedRoute.saved_games)
    navigator.add_widget(
        _teacher_games.TeacherGamesScreen(name=SharedRoute.saved_games)
    )
    navigator.add_widget(EditorScreen(name=TeacherRoute.editor))
    navigator.add_widget(EditorScreen(name="elsewhere"))
    return navigator


@pytest.fixture
def screen(navigator) -> _teacher_games.TeacherGamesScreen:
    return navigator.get_screen(SharedRoute.saved_games)


def edit(game: Crossword | Memory) -> EditableGame:
    return EditableGame(OpenedGame(PATH, "Animals"), game, {}, {})


def test_teacher_can_edit(screen):
    # then
    assert (screen.heading, screen.editable) == ("Play & Edit", True)


def test_edit_reads_the_game_in_the_background(screen, run_in_background):
    # when
    screen.edit(SavedGameEntry(path=PATH))
    task = run_in_background.call_args.args[0]

    # then
    assert (task.func, task.args[0]) == (_teacher_games.open_for_editing, PATH)


@pytest.mark.parametrize(
    ("game", "expected"),
    [
        pytest.param(
            CROSSWORD,
            (CrosswordEditor, "Edit game: Crossword: Blocked Grid"),
            id="crossword",
        ),
        pytest.param(MEMORY, (MemoryEditor, "Edit game: Memory"), id="memory"),
    ],
)
def test_game_opens_in_its_editor(navigator, screen, game, expected):
    # when
    screen._open_editor(edit(game))

    # then
    editor_screen = navigator.current_screen
    editor = editor_screen.ids.content.children[0]
    assert (
        (type(editor), editor_screen.heading),
        editor_screen.ids.title.text,
        editor.assignment_title,
        editor.has_unsaved_changes(),
    ) == (expected, "Animals", "Animals", False)


def test_crossword_editor_shows_the_saved_words(navigator, screen):
    # when
    screen._open_editor(edit(CROSSWORD))

    # then
    editor = navigator.current_screen.ids.content.children[0]
    assert (
        editor.layout,
        "".join(editor.draft.letters.values()),
        [row.clue for row in editor._rows],
    ) == (CrosswordLayout.blocked_grid, "CAT", ["Purrs"])


def test_new_title_of_an_edited_game_is_unsaved(navigator, screen):
    # given
    screen._open_editor(edit(MEMORY))

    # when
    navigator.current_screen.ids.title.text = "Verbs"

    # then
    assert navigator.current_screen.describe_unsaved_work() is not None


def test_new_game_after_an_edited_one_starts_empty(navigator, screen):
    # given
    screen._open_editor(edit(MEMORY))
    editor_screen = navigator.current_screen

    # when
    editor_screen.edit_new_game(GameSelection(GameType.memory))

    # then
    editor = editor_screen.ids.content.children[0]
    assert (editor_screen.ids.title.text, editor._opened) == ("", None)


def test_slow_game_does_not_pull_the_teacher_back(navigator, screen):
    # given
    navigator.show("elsewhere")

    # when
    screen._open_editor(edit(MEMORY))

    # then
    assert navigator.current == "elsewhere"


def test_game_that_cannot_be_edited_is_explained(navigator, screen):
    # when
    screen._explain(NotEditableError("made on another computer"))

    # then
    assert (navigator.current, screen.message) == (
        SharedRoute.saved_games,
        "made on another computer",
    )


@pytest.mark.parametrize("game", [CROSSWORD, MEMORY])
def test_saving_under_a_new_title_goes_on_with_the_new_file(
    navigator, screen, game
):
    # given
    screen._open_editor(edit(game))
    editor = navigator.current_screen.ids.content.children[0]
    navigator.current_screen.ids.title.text = "Zoo"
    editor._saving = editor._take_snapshot()

    # when
    editor._report_saved(Path("/games/Zoo.json"))

    # then
    assert editor._opened == (Path("/games/Zoo.json"), "Zoo")
