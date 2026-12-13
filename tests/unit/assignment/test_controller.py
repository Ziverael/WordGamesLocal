from unittest.mock import Mock

import pytest
from pytest_mock import MockFixture

from word_games.assignment import controller as _controller
from word_games.assignment import protection as _protection
from word_games.assignment.model import Effort, Progress, SavedGame
from word_games.game.model import GameType


pytestmark = pytest.mark.controller


@pytest.fixture
def fast_sealing(mocker: MockFixture, fast_scrypt_params):
    real_seal = _protection.seal_answer_key
    mocker.patch.object(
        _controller,
        "seal_answer_key",
        side_effect=lambda key, **options: real_seal(
            key, fast_scrypt_params, **options
        ),
    )


@pytest.fixture
def assignment(fast_sealing, quiz_content):
    return _controller.create_assignment("Geo", GameType.quiz, quiz_content)


def test_create_assignment_keeps_answers_out_of_content(assignment):
    # then
    assert assignment.game_type == GameType.quiz
    assert "correct_option" not in str(assignment.content)
    assert set(assignment.answer_key.digests) == {"q1", "q2"}


@pytest.mark.parametrize(
    ("answers", "expected"),
    [
        pytest.param({"q1": "Paris", "q2": "4"}, (2, 2), id="all-correct"),
        pytest.param({"q1": "Paris", "q2": "5"}, (1, 2), id="one-wrong"),
        pytest.param({}, (0, 2), id="unanswered"),
        pytest.param({"q1": "Paris", "x": "4"}, (1, 2), id="unknown-item"),
    ],
)
def test_grade_attempt_scores_the_answers(assignment, answers, expected):
    # when
    grading = _controller.grade_attempt(assignment, answers)

    # then
    assert grading.score == expected


def test_grade_attempt_names_the_correct_items(assignment):
    # when
    grading = _controller.grade_attempt(assignment, {"q1": "Paris", "q2": "5"})

    # then
    assert (grading.correct, grading.score, grading.assignment) == (
        frozenset({"q1"}),
        (1, 2),
        assignment,
    )


@pytest.mark.parametrize(
    ("progress", "correct", "expected"),
    [
        pytest.param(None, 0, True, id="first-attempt-counts-even-at-zero"),
        pytest.param(Progress(best=1), 2, True, id="better"),
        pytest.param(Progress(best=1), 1, False, id="equal"),
        pytest.param(Progress(best=2), 1, False, id="worse"),
    ],
)
def test_improves_best(progress, correct, expected):
    # when
    improves = _controller.improves_best(progress, Progress(best=correct))

    # then
    assert improves == expected


def finish(best: int, tries: int, seconds: int) -> Progress:
    return Progress(best=best, effort=Effort(tries=tries, seconds=seconds))


@pytest.mark.parametrize(
    ("attempt", "expected"),
    [
        pytest.param(finish(6, 11, 50), True, id="faster-though-more-tries"),
        pytest.param(finish(6, 9, 60), True, id="same-time-but-fewer-tries"),
        pytest.param(finish(6, 10, 60), False, id="the-same"),
        pytest.param(finish(6, 6, 61), False, id="slower-though-fewer-tries"),
        pytest.param(finish(5, 5, 5), False, id="fewer-pairs-never-win"),
        pytest.param(Progress(best=6), False, id="not-measured"),
    ],
)
def test_less_time_improves_an_equal_score(attempt, expected):
    # when
    improves = _controller.improves_best(finish(6, 10, 60), attempt)

    # then
    assert improves == expected


@pytest.mark.parametrize(
    ("progress", "expected"),
    [
        pytest.param(None, None, id="never-played"),
        pytest.param(finish(2, 5, 40), 40, id="every-point"),
        pytest.param(finish(1, 1, 2), None, id="given-up-early"),
        pytest.param(Progress(best=2), None, id="time-not-measured"),
    ],
)
def test_record_is_the_time_of_a_full_score(assignment, progress, expected):
    # given
    played = assignment.model_copy(update={"progress": progress})

    # when
    record = _controller.find_record(played)

    # then
    assert record == expected


@pytest.mark.parametrize(
    ("phrase", "expected"),
    [
        pytest.param("", ["Big cats", "Żywność", "The Cat"], id="nothing"),
        pytest.param("cat", ["Big cats", "The Cat"], id="any-part"),
        pytest.param("BIG C", ["Big cats"], id="phrase-in-any-case"),
        pytest.param("cats big", [], id="words-in-another-order"),
        pytest.param("  the ", ["The Cat"], id="spaces-around"),
        pytest.param("żYWN", ["Żywność"], id="polish"),
        pytest.param("z\u0307yw", ["Żywność"], id="letter-in-two-characters"),
        pytest.param(".*", [], id="not-a-pattern"),
    ],
)
def test_games_are_filtered_by_a_phrase_in_the_title(phrase, expected):
    # given
    games = [
        Mock(spec=SavedGame, title=title)
        for title in ("Big cats", "Żywność", "The Cat")
    ]

    # when
    matching = _controller.filter_by_title(games, phrase)

    # then
    assert [game.title for game in matching] == expected
