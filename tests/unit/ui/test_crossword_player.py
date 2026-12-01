from unittest.mock import Mock

import pytest
from pytest_mock import MockerFixture

from word_games.assignment.model import Assignment, Grading, Score
from word_games.ui.crossword_play import player as _player


pytestmark = pytest.mark.atomic


@pytest.fixture
def celebrate(mocker: MockerFixture) -> Mock:
    return mocker.patch.object(_player, "celebrate")


@pytest.fixture
def player(freeform_puzzle, celebrate) -> _player.CrosswordPlayer:
    return _player.CrosswordPlayer(puzzle=freeform_puzzle)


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


def test_submit_sends_the_words_and_locks_the_board(player):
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
    player, celebrate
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


def test_full_score_is_celebrated(player, celebrate):
    # given
    player.submit()

    # when
    player.show_result(grade("cat", "cow"))

    # then
    assert (player.verdict, celebrate.call_count) == ("Full score!", 1)


def test_retake_clears_the_board(player):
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
