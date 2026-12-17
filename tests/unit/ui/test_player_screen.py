from pathlib import Path
from unittest.mock import Mock

import pytest
from kivy.clock import Clock
from pytest_mock import MockerFixture

from word_games.assignment.model import (
    Assignment,
    Effort,
    Progress,
    ScryptParams,
    SealedAnswerKey,
)
from word_games.game.crossword import CrosswordLayout
from word_games.game.matching import MatchingLayout
from word_games.game.model import GameType
from word_games.ui.crossword_play.player import CrosswordPlayer
from word_games.ui.game_rules import GAME_RULES, SUBTYPE_RULES
from word_games.ui.matching_play.player import MatchingPlayer
from word_games.ui.memory_play.player import MemoryPlayer
from word_games.ui.screens import player as _player_screen


pytestmark = pytest.mark.atomic


@pytest.fixture
def run_in_background(mocker: MockerFixture) -> Mock:
    return mocker.patch.object(_player_screen, "run_in_background")


def assignment(game_type: GameType, content: dict) -> Assignment:
    return Assignment(
        title="Animals",
        game_type=game_type,
        content=content,
        answer_key=SealedAnswerKey(
            salt="00", params=ScryptParams(), digests={"cat": "00"}
        ),
    )


def open_game(
    game: Assignment, *, records_progress: bool = False
) -> _player_screen.PlayerScreen:
    screen = _player_screen.PlayerScreen(records_progress=records_progress)
    screen.open_game(Path("/games/Animals.json"))
    screen._show_game(game)
    return screen


def test_crossword_opens_in_the_crossword_player(
    run_in_background, freeform_puzzle
):
    # when
    screen = open_game(
        assignment(GameType.crossword, freeform_puzzle.model_dump())
    )

    # then
    assert (
        [type(child) for child in screen.ids.game.children],
        screen.message,
    ) == ([CrosswordPlayer], "")


@pytest.mark.parametrize(
    ("game_type", "content", "expected"),
    [
        pytest.param(
            GameType.matching,
            {},
            "This game cannot be opened: This game cannot be played: its"
            " cards are not valid.",
            id="broken-matching",
        ),
        pytest.param(
            GameType.crossword,
            {"layout": "freeform"},
            "This game cannot be opened: This crossword cannot be played:"
            " its grid is not valid.",
            id="broken-crossword",
        ),
    ],
)
def test_other_games_explain_why_they_cannot_be_played(
    run_in_background, game_type, content, expected
):
    # when
    screen = open_game(assignment(game_type, content))

    # then
    assert (screen.ids.game.children, screen.message) == ([], expected)


@pytest.mark.parametrize(
    ("records_progress", "expected"),
    [
        pytest.param(
            True,
            ("grade_and_record_attempt", Path("/games/Animals.json")),
            id="student-records",
        ),
        pytest.param(False, ("grade_attempt", None), id="teacher-test-play"),
    ],
)
def test_score_is_recorded_only_where_progress_is_kept(
    run_in_background,
    confirm_prompts,
    freeform_puzzle,
    records_progress,
    expected,
):
    # given
    screen = open_game(
        assignment(GameType.crossword, freeform_puzzle.model_dump()),
        records_progress=records_progress,
    )
    player = screen.ids.game.children[0]

    # when
    player.submit()
    task = run_in_background.call_args.args[0]

    # then
    assert (task.func.__name__, next(iter(task.args[2:]), None)) == expected


def test_game_takes_the_room_of_the_loading_message(
    run_in_background, freeform_puzzle
):
    # given
    screen = _player_screen.PlayerScreen(size=(800, 600))
    screen.open_game(Path("/games/Animals.json"))
    for _ in range(5):
        Clock.tick()

    # when
    screen._show_game(
        assignment(GameType.crossword, freeform_puzzle.model_dump())
    )
    for _ in range(5):
        Clock.tick()

    # then
    assert screen.ids.message.height == 0


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        pytest.param(False, None, id="nothing-typed"),
        pytest.param(
            True,
            "Your answers are not graded and will be lost.",
            id="typed",
        ),
    ],
)
def test_leaving_a_game_in_progress_is_unsaved_work(
    run_in_background, freeform_puzzle, typed, expected
):
    # given
    screen = open_game(
        assignment(GameType.crossword, freeform_puzzle.model_dump())
    )
    player = screen.ids.game.children[0]
    if typed:
        player.press_cell((0, 0))
        player.write("c")

    # when
    unsaved = screen.describe_unsaved_work()

    # then
    assert unsaved == expected


@pytest.mark.parametrize(
    ("game_type", "content", "expected"),
    [
        pytest.param(
            GameType.crossword,
            None,
            SUBTYPE_RULES[CrosswordLayout.freeform],
            id="crossword-by-its-layout",
        ),
        pytest.param(
            GameType.matching,
            {},
            GAME_RULES[GameType.matching],
            id="layout-missing",
        ),
    ],
)
def test_rules_of_every_game_are_shown_under_its_title(
    run_in_background, freeform_puzzle, game_type, content, expected
):
    # given
    game = assignment(
        game_type,
        freeform_puzzle.model_dump() if content is None else content,
    )

    # when
    screen = open_game(game)

    # then
    assert screen.rules == expected


@pytest.mark.parametrize(
    ("game_type", "expected"),
    [
        pytest.param(GameType.crossword, True, id="played-game"),
        pytest.param(GameType.matching, False, id="game-that-is-broken"),
    ],
)
def test_only_a_played_game_offers_its_shortcuts(
    run_in_background, freeform_puzzle, game_type, expected
):
    # when
    screen = open_game(assignment(game_type, freeform_puzzle.model_dump()))

    # then
    assert (screen.player is not None) == expected


def test_opening_another_game_forgets_the_rules(
    run_in_background, freeform_puzzle
):
    # given
    screen = open_game(
        assignment(GameType.crossword, freeform_puzzle.model_dump())
    )

    # when
    screen.open_game(Path("/games/Other.json"))

    # then
    assert (screen.rules, screen.player) == ("", None)


def test_info_button_follows_the_shortcuts(run_in_background, freeform_puzzle):
    # given
    screen = open_game(
        assignment(GameType.crossword, freeform_puzzle.model_dump())
    )

    # when
    screen.player.toggle_shortcuts()

    # then
    assert screen.shows_shortcuts is True


@pytest.fixture
def memory_game(memory_board) -> Assignment:
    return assignment(
        GameType.memory, memory_board.model_dump(mode="json", exclude_none=True)
    )


def test_memory_opens_in_the_memory_player(run_in_background, memory_game):
    # when
    screen = open_game(memory_game)

    # then
    assert (type(screen.player), screen.message) == (MemoryPlayer, "")


def test_memory_pictures_are_unpacked_before_playing(run_in_background):
    # given
    cards = [
        {"item_id": f"c{number}", "picture": f"{number:064}.jpg"}
        for number in range(4)
    ]
    game = assignment(
        GameType.memory, {"variant": "word_and_picture", "cards": cards}
    )

    # when
    screen = open_game(game)
    task = run_in_background.call_args.args[0]

    # then
    assert (screen.player, task.func) == (None, _player_screen.unpack_pictures)


def test_memory_compares_cards_in_the_background(
    run_in_background, memory_game
):
    # given
    screen = open_game(memory_game)

    # when
    screen.player.dispatch("on_compare", "go", "went")
    call = run_in_background.call_args

    # then
    assert (call.args[0].func, call.args[0].args[1:]) == (
        _player_screen.check_pair,
        ("go", "went"),
    )


def test_students_effort_is_recorded(run_in_background, memory_game):
    # given
    screen = open_game(memory_game, records_progress=True)
    effort = Effort(tries=3, seconds=20)

    # when
    screen.player.dispatch("on_submit", {}, effort)

    # then
    assert run_in_background.call_args.args[0].args[-1] == effort


def test_slow_file_does_not_replace_the_game_opened_after_it(
    run_in_background, memory_game
):
    # given
    screen = _player_screen.PlayerScreen()
    screen.open_game(Path("/games/Slow.json"))
    show_slow = run_in_background.call_args.kwargs["on_done"]
    screen.open_game(Path("/games/Other.json"))

    # when
    show_slow(memory_game)

    # then
    assert (screen.player, screen.heading) == (None, "Other")


def test_memory_is_played_against_the_saved_record(
    run_in_background, memory_game
):
    # given
    progress = Progress(best=1, effort=Effort(tries=4, seconds=33))

    # when
    screen = open_game(memory_game.model_copy(update={"progress": progress}))

    # then
    assert screen.player.record == 33


@pytest.fixture
def matching_game() -> Assignment:
    return assignment(
        GameType.matching,
        {
            "layout": "pile",
            "checking": "at_once",
            "targets": [
                {"item_id": "t1", "text": "dog"},
                {"item_id": "t2", "text": "cat"},
            ],
            "cards": [
                {"item_id": "c1", "text": "kot"},
                {"item_id": "c2", "text": "pies"},
            ],
        },
    )


def test_matching_opens_with_the_rules_of_its_layout(
    run_in_background, matching_game
):
    # when
    screen = open_game(matching_game)

    # then
    assert (type(screen.player), screen.rules) == (
        MatchingPlayer,
        SUBTYPE_RULES[MatchingLayout.pile],
    )


def test_placed_card_is_checked_in_the_background(
    run_in_background, matching_game
):
    # given
    screen = open_game(matching_game)

    # when
    screen.player.match("c1", "t2")
    call = run_in_background.call_args

    # then
    assert (call.args[0].func, call.args[0].args[1:]) == (
        _player_screen.check_placement,
        ("c1", "t2"),
    )
