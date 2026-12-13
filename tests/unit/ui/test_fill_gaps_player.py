from collections.abc import Iterator
from unittest.mock import Mock

import pytest
from kivy.uix.scrollview import ScrollView
from pytest_mock import MockerFixture

from word_games.assignment.model import Assignment, Grading, Score
from word_games.game.fill_gaps_play import GapMark, load_exercise
from word_games.ui import widgets
from word_games.ui.fill_gaps_play import player as _player


pytestmark = pytest.mark.atomic


@pytest.fixture
def celebrate(mocker: MockerFixture) -> Mock:
    return mocker.patch.object(_player, "celebrate")


@pytest.fixture
def player(celebrate) -> Iterator[_player.FillGapsPlayer]:
    """I (go) home and (eat), then (sleep). It lets go of the keyboard,
    which every test shares."""
    player = _player.FillGapsPlayer(
        exercise=load_exercise(
            {
                "sentences": [
                    {"item_id": "s1", "segments": ["I ", " home and ", "."]},
                    {"item_id": "s2", "segments": ["Then I ", "."]},
                ]
            }
        )
    )
    yield player
    player.ids.sheet.focus = False
    for field in player._fields.values():
        field.focus = False


def fill(player: _player.FillGapsPlayer, *texts: str) -> None:
    for field, text in zip(player._fields.values(), texts, strict=True):
        field.text = text


def grade(*correct: str, **revealed: str) -> Grading:
    return Grading(
        correct=frozenset(correct),
        score=Score(correct=len(correct), total=3),
        assignment=Mock(spec=Assignment),
        revealed={
            gap.replace("_", "-"): text for gap, text in revealed.items()
        },
    )


def list_answers(player: _player.FillGapsPlayer) -> list[tuple[str, str, str]]:
    return [
        (answer.text, answer.mark, answer.correction)
        for answer in player.ids.sheet.walk()
        if isinstance(answer, _player.CheckedAnswer)
    ]


def test_every_gap_is_an_empty_box_of_the_same_width(player):
    # when
    boxes = {(field.text, field.width) for field in player._fields.values()}

    # then
    assert (len(player._fields), len(boxes)) == (3, 1)


def test_submit_sends_what_was_typed(player, confirm_prompts):
    # given
    fill(player, "go", "", "sleep")
    submitted = Mock()
    player.bind(on_submit=submitted)

    # when
    player.submit()

    # then
    assert (submitted.call_args.args[1], player.checking) == (
        {"s1-0": "go", "s1-1": "", "s2-0": "sleep"},
        True,
    )


def test_submit_counts_empty_gaps(player, prompts):
    # given
    fill(player, "go", "  ", "")

    # when
    player.submit()

    # then
    assert prompts[0].message.startswith("2 gaps are empty.")


def test_checked_gaps_show_their_marks(player, celebrate):
    # given
    fill(player, " go ", "ate", "  ")

    # when
    player.show_result(grade("s1-0", s1_1="eat"))

    # then
    assert (list_answers(player), player.verdict, celebrate.call_count) == (
        [
            ("go", GapMark.correct, ""),
            ("ate", GapMark.wrong, "eat"),
            ("", GapMark.empty, ""),
        ],
        "1 of 3 gaps correct",
        0,
    )


def test_only_a_wrong_answer_is_struck_through(player):
    # given
    fill(player, "go", "ate", "")

    # when
    player.show_result(grade("s1-0"))

    # then
    assert [
        answer.ids.typed.strikethrough
        for answer in player.ids.sheet.walk()
        if isinstance(answer, _player.CheckedAnswer)
    ] == [False, True, False]


def test_full_score_is_celebrated(player, celebrate):
    # when
    player.show_result(grade("s1-0", "s1-1", "s2-0"))

    # then
    assert (player.verdict, celebrate.call_count) == ("Full score!", 1)


def test_retake_empties_the_gaps(player):
    # given
    fill(player, "go", "ate", "")
    player.show_result(grade("s1-0"))

    # when
    player.retake()

    # then
    assert (
        [field.text for field in player._fields.values()],
        list_answers(player),
        player.submitted,
    ) == (["", "", ""], [], False)


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        pytest.param(("", "", ""), 0, id="nothing-written"),
        pytest.param(("go", "", ""), 1, id="first-empty-gap"),
        pytest.param(("go", "eat", "sleep"), 0, id="all-filled"),
    ],
)
def test_tab_enters_the_first_empty_gap(player, texts, expected):
    # given
    fill(player, *texts)

    # when
    player.take_keyboard()

    # then
    focused = [field.focus for field in player._fields.values()]
    assert focused.index(True) == expected


def test_enter_in_the_last_gap_submits(player, prompts):
    # when
    player.go_to_next_gap("s2-0")

    # then
    assert len(prompts) == 1


def test_enter_closes_after_the_result(player):
    # given
    closed = Mock()
    player.bind(on_close=closed)
    player.show_result(grade())

    # when
    player.ids.sheet.keyboard_on_key_down(None, (13, "enter"), "", [])

    # then
    assert (player.ids.sheet.focus, closed.call_count) == (True, 1)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("go", True, id="written"),
        pytest.param("  ", False, id="only-spaces"),
    ],
)
def test_written_answers_are_in_progress(player, text, expected):
    # when
    fill(player, text, "", "")

    # then
    assert player.is_in_progress() is expected


@pytest.mark.parametrize(
    ("height", "expected"),
    [
        pytest.param(50, 0, id="fits"),
        pytest.param(500, 1, id="longer-than-the-view"),
    ],
)
def test_content_that_fits_is_not_scrolled(
    mocker: MockerFixture, typist, height, expected
):
    # given
    scroll = ScrollView(size=(100, 100))
    typist.size_hint_y = None
    typist.height = height
    scroll.add_widget(typist)
    scroll_to = mocker.patch.object(scroll, "scroll_to")

    # when
    widgets.scroll_into_view(scroll, typist)

    # then
    assert scroll_to.call_count == expected
