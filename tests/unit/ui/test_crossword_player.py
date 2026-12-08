from collections.abc import Iterator
from unittest.mock import Mock

import pytest
from pytest_mock import MockerFixture

from word_games.assignment.model import Assignment, Grading, Score
from word_games.game.crossword import Direction
from word_games.ui.crossword_play import player as _player
from word_games.ui.crossword_play.board import CrosswordBoard


pytestmark = pytest.mark.atomic


@pytest.fixture
def celebrate(mocker: MockerFixture) -> Mock:
    return mocker.patch.object(_player, "celebrate")


@pytest.fixture
def player(freeform_puzzle, celebrate) -> Iterator[_player.CrosswordPlayer]:
    """Its board lets go of the keyboard afterwards: submitting gives it
    the keyboard, which every test shares."""
    player = _player.CrosswordPlayer(puzzle=freeform_puzzle)
    yield player
    player.ids.board.focus = False


def grade(*correct: str) -> Grading:
    return Grading(
        correct=frozenset(correct),
        score=Score(correct=len(correct), total=2),
        assignment=Mock(spec=Assignment),
    )


def write_across(player: _player.CrosswordPlayer, text: str) -> None:
    player.press_cell((0, 1))
    player.press_cell((0, 0))
    for letter in text:
        player.write(letter)


def test_typing_fills_the_word_and_stops_at_its_end(player):
    # when
    write_across(player, "cats")

    # then
    assert (player.attempt.letters, player.active) == (
        {(0, 0): "C", (0, 1): "A", (0, 2): "S"},
        (0, 2),
    )


def test_backspace_on_an_empty_cell_erases_the_one_before(player):
    # given
    write_across(player, "ca")

    # when
    player.backspace()

    # then
    assert (player.attempt.letters, player.active) == ({(0, 0): "C"}, (0, 1))


def test_submit_sends_the_words_and_locks_the_board(player, confirm_prompts):
    # given
    write_across(player, "cat")
    submitted = Mock()
    player.bind(on_submit=submitted)

    # when
    player.submit()
    player.write("x")

    # then
    assert (submitted.call_args.args[1], player.attempt.letters[(0, 2)]) == (
        {"cat": "CAT", "cow": ""},
        "T",
    )


def test_result_marks_cells_without_celebrating_a_partial_score(
    player, celebrate, confirm_prompts
):
    # given
    player.submit()

    # when
    player.show_result(grade("cat"))

    # then
    assert (
        player.marks[(0, 1)],
        player.marks[(1, 0)],
        player.verdict,
        celebrate.called,
    ) == (True, False, "1 of 2 words correct", False)


def test_full_score_is_celebrated(player, celebrate, confirm_prompts):
    # given
    player.submit()

    # when
    player.show_result(grade("cat", "cow"))

    # then
    assert (player.verdict, celebrate.call_count) == ("Full score!", 1)


def test_retake_clears_the_board(player, confirm_prompts):
    # given
    write_across(player, "cat")
    player.submit()
    player.show_result(grade("cat"))

    # when
    player.retake()

    # then
    assert (player.attempt.letters, player.marks, player.submitted) == (
        {},
        {},
        False,
    )


def test_codeword_lists_its_letter_key(codeword_puzzle, celebrate):
    # when
    player = _player.CrosswordPlayer(puzzle=codeword_puzzle)

    # then
    assert [label.text for label in reversed(player.ids.clues.children)] == [
        "Letter key",
        "1    ·",
        "2    A",
        "3    ·",
        "4    ·",
    ]


@pytest.mark.parametrize(
    ("modifiers", "expected"),
    [
        pytest.param([], 1, id="tab"),
        pytest.param(["shift"], -1, id="shift-tab"),
    ],
)
def test_tab_asks_for_the_next_or_previous_word(
    freeform_puzzle, modifiers, expected
):
    # given
    board = CrosswordBoard(puzzle=freeform_puzzle)
    stepped: list[int] = []
    board.bind(on_step_word=lambda _board, steps: stepped.append(steps))

    # when
    handled = board.keyboard_on_key_down(None, (9, "tab"), "\t", modifiers)

    # then
    assert (handled, stepped) == (True, [expected])


@pytest.fixture
def focused_board(freeform_puzzle) -> Iterator[CrosswordBoard]:
    board = CrosswordBoard(puzzle=freeform_puzzle)
    board.focus = True
    yield board
    board.focus = False


def test_releasing_esc_keeps_the_keyboard_on_the_board(focused_board):
    # when
    handled = focused_board.keyboard_on_key_up(None, (27, "escape"))

    # then
    assert (handled, focused_board.focus) == (True, True)


def test_jump_moves_to_the_next_word_and_its_direction(player):
    # given
    player.press_cell((0, 1))

    # when
    player.jump_to_word(1)

    # then
    assert (player.active, player.direction) == ((0, 0), Direction.vertical)


def test_jump_does_nothing_after_submitting(player, confirm_prompts):
    # given
    player.press_cell((0, 1))
    player.submit()

    # when
    player.jump_to_word(1)

    # then
    assert (player.active, player.direction) == ((0, 1), Direction.horizontal)


def test_submit_asks_before_sending(player, prompts):
    # given
    submitted = Mock()
    player.bind(on_submit=submitted)

    # when
    player.submit()

    # then
    assert (len(prompts), submitted.called, player.checking) == (
        1,
        False,
        False,
    )


def test_confirmed_submit_sends_the_answers(player, prompts):
    # given
    submitted = Mock()
    player.bind(on_submit=submitted)
    player.submit()

    # when
    prompts[0].dispatch("on_confirm")

    # then
    assert (submitted.call_count, player.checking) == (1, True)


def test_submit_asks_once_at_a_time(player, prompts):
    # given
    player.submit()

    # when
    player.submit()

    # then
    assert len(prompts) == 1


def test_cancelled_submit_can_be_asked_again(player, prompts):
    # given
    player.submit()
    prompts[0].dispatch("on_dismiss")

    # when
    player.submit()

    # then
    assert len(prompts) == 2


@pytest.mark.parametrize(
    ("unfinished", "expected"),
    [
        pytest.param(
            0,
            "Submit your answers? Answers cannot be changed once they are"
            " checked.",
            id="all-complete",
        ),
        pytest.param(
            1,
            "1 word is not complete. Submit anyway? Answers cannot be changed"
            " once they are checked.",
            id="one-unfinished",
        ),
        pytest.param(
            3,
            "3 words are not complete. Submit anyway? Answers cannot be"
            " changed once they are checked.",
            id="several-unfinished",
        ),
    ],
)
def test_submit_prompt_counts_unfinished_words(unfinished, expected):
    # when
    message = _player.describe_submission(unfinished)

    # then
    assert message == expected


@pytest.mark.parametrize(
    ("typed", "submitted", "expected"),
    [
        pytest.param("", False, False, id="nothing-typed"),
        pytest.param("ca", False, True, id="typed"),
        pytest.param("ca", True, False, id="submitted"),
    ],
)
def test_attempt_is_in_progress_once_typed_until_submitted(
    player, confirm_prompts, typed, submitted, expected
):
    # given
    write_across(player, typed)
    if submitted:
        player.submit()

    # when
    in_progress = player.is_in_progress()

    # then
    assert in_progress == expected


def test_shortcuts_are_hidden_until_asked_for(player):
    # when
    player.toggle_shortcuts()
    shown = player.show_shortcuts
    player.toggle_shortcuts()

    # then
    assert (shown, player.show_shortcuts) == (True, False)


def test_shortcuts_unfold_a_folded_side_panel(player):
    # given
    panel = player.ids.side_panel
    panel.toggle()

    # when
    player.toggle_shortcuts()

    # then
    assert panel.is_folded is False


def test_hiding_shortcuts_leaves_the_side_panel_open(player):
    # given
    player.toggle_shortcuts()

    # when
    player.toggle_shortcuts()

    # then
    assert player.ids.side_panel.is_folded is False


def test_board_keeps_the_keyboard_while_answers_are_checked(
    player, confirm_prompts
):
    # when
    player.submit()

    # then
    assert player.ids.board.focus is True


@pytest.mark.parametrize(
    ("submitted", "expected"),
    [
        pytest.param(False, ("submit", 0), id="before-the-result-submits"),
        pytest.param(True, ("close", 1), id="after-the-result-closes"),
    ],
)
def test_enter_submits_then_closes(player, prompts, submitted, expected):
    # given
    player.submitted = submitted
    closed = Mock()
    player.bind(on_close=closed)

    # when
    player.finish()

    # then
    assert ("submit" if prompts else "close", closed.call_count) == expected


def test_tab_enters_the_first_word_without_a_click(player):
    # when
    player.take_keyboard()

    # then
    assert (player.active, player.direction, player.ids.board.focus) == (
        (0, 0),
        Direction.horizontal,
        True,
    )


def test_tab_keeps_the_cursor_where_it_was(player):
    # given
    player.press_cell((0, 1))

    # when
    player.take_keyboard()

    # then
    assert player.active == (0, 1)
