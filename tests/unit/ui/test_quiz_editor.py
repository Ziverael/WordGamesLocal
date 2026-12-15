from unittest.mock import Mock

import pytest
from kivy.graphics.texture import Texture
from pytest_mock import MockerFixture

from word_games.clip import SAMPLE_RATE, make_clip
from word_games.game.quiz import RevealMode, TimerMode
from word_games.game.quiz_draft import find_question, set_picture
from word_games.ui import question_strip as _strip
from word_games.ui import saving as _saving
from word_games.ui.game_settings import ChoiceSegment, SettingSwitch
from word_games.ui.quiz import editor as _editor
from word_games.ui.widgets import RemoveMark


pytestmark = pytest.mark.atomic


@pytest.fixture
def run_in_background(mocker: MockerFixture) -> Mock:
    mock = mocker.patch.object(_saving, "run_in_background")
    return mocker.patch.object(_editor, "run_in_background", mock)


@pytest.fixture
def editor(run_in_background) -> _editor.QuizEditor:
    return _editor.QuizEditor()


def write(
    editor: _editor.QuizEditor, text: str, *options: str, right: int = 0
) -> None:
    editor.edit_text(text)
    editor.choose_option_count(len(options))
    for index, option in enumerate(options):
        editor.edit_option(index, option)
    editor.mark_right(right)


def test_new_quiz_has_one_question_marked_as_unfinished(editor):
    # then
    assert [(box.number, box.problem) for box in editor.ids.strip.boxes] == [
        ("1", True)
    ]


def test_finished_question_loses_its_mark(editor):
    # when
    write(editor, "2 + 2?", "3", "4", right=1)

    # then
    assert (editor.ids.strip.boxes[0].problem, editor.problem) == (False, "")


def test_option_rows_follow_the_count(editor):
    # when
    editor.choose_option_count(5)

    # then
    assert [row.letter for row in editor._options] == [
        "A.",
        "B.",
        "C.",
        "D.",
        "E.",
    ]


def test_added_question_takes_the_strongest_colour(editor):
    # given
    first = editor.ids.strip.boxes[0].shade

    # when
    editor.add_question()

    # then
    boxes = editor.ids.strip.boxes
    assert (
        [box.current for box in boxes],
        tuple(boxes[1].shade) == tuple(first),
        tuple(boxes[0].shade) == tuple(first),
        editor.question_text,
    ) == ([False, True], True, False, "")


def test_moved_question_keeps_its_colour(editor):
    # given
    editor.add_question()
    colours = [tuple(box.shade) for box in editor.ids.strip.boxes]

    # when
    editor.move_question(1, 0)

    # then
    assert [tuple(box.shade) for box in editor.ids.strip.boxes] == colours[::-1]


def test_removing_the_only_question_is_refused(editor):
    # when
    editor.remove_question(0)

    # then
    assert (len(editor.draft.questions), editor.hint) == (
        1,
        "A quiz has at least one question.",
    )


def test_choices_about_the_quiz_are_kept(editor):
    # when
    editor.choose_reveal(RevealMode.after_each)
    editor.toggle_going_back()
    editor.choose_timer(TimerMode.per_question, "45")

    # then
    assert (
        editor.reveal,
        editor.allows_going_back,
        editor.timer_mode,
        editor.timer_seconds,
    ) == (RevealMode.after_each, False, TimerMode.per_question, 45)


def test_unusable_sound_is_explained(editor):
    # when
    editor._report_failure(ValueError("song.m4a cannot be used as a sound."))

    # then
    assert editor.hint == "song.m4a cannot be used as a sound."


@pytest.mark.parametrize(
    ("finished", "expected"),
    [
        pytest.param(True, ("", True), id="finished"),
        pytest.param(
            False,
            ("Question 1: mark which option is right.", False),
            id="unfinished",
        ),
    ],
)
def test_only_a_finished_quiz_is_saved(
    editor, run_in_background, finished, expected
):
    # given
    editor.assignment_title = "Maths"
    write(editor, "2 + 2?", "3", "4", right=1)
    if not finished:
        editor.draft = editor.draft.__class__(
            questions=(
                editor.draft.questions[0].__class__(
                    0, "2 + 2?", options=("3", "4")
                ),
            )
        )

    # when
    editor.save()

    # then
    assert (editor.hint, run_in_background.called) == expected


def test_removing_the_open_question_opens_its_neighbour(editor):
    # given
    editor.add_question()
    editor.add_question()
    editor.pick_question(2)

    # when
    editor.remove_question(2)

    # then
    assert (
        len(editor.draft.questions),
        [box.current for box in editor.ids.strip.boxes],
    ) == (2, [False, True])


def test_removing_another_question_keeps_the_open_one(editor):
    # given
    editor.add_question()
    editor.edit_text("Second")
    editor.pick_question(0)
    editor.add_question()
    editor.pick_question(1)

    # when
    editor.remove_question(0)

    # then
    assert editor.question_text == "Second"


def test_question_with_content_is_removed_only_when_confirmed(editor, prompts):
    # given
    editor.add_question()
    editor.edit_text("Keep me?")

    # when
    editor.remove_question(1)

    # then
    assert (len(editor.draft.questions), [p.message for p in prompts]) == (
        2,
        ["Remove question 2? It cannot be brought back."],
    )


def test_confirmed_removal_removes_it(editor, confirm_prompts):
    # given
    editor.add_question()
    editor.edit_text("Remove me")

    # when
    editor.remove_question(1)

    # then
    assert (len(editor.draft.questions), editor.question_text) == (1, "")


@pytest.mark.parametrize(
    ("corner", "expected"),
    [
        pytest.param((0.5, 0.5), ("on_select", 0), id="middle-opens"),
        pytest.param(
            (0.65, 0.65), ("on_select", 0), id="near-the-corner-opens"
        ),
        pytest.param((0.97, 0.97), ("on_remove", 0), id="the-x-removes"),
    ],
)
def test_only_the_x_removes_a_question(corner, expected):
    # given
    strip = _strip.QuestionStrip(editable=True)
    strip.show_boxes([_strip.BoxLook()])
    box = strip.boxes[0]
    box.pos, box.size = (100, 100), (48, 48)
    heard: list[tuple[str, int]] = []
    strip.bind(
        on_select=lambda _s, place: heard.append(("on_select", place)),
        on_remove=lambda _s, place: heard.append(("on_remove", place)),
    )
    touch = Mock(
        pos=(100 + 48 * corner[0], 100 + 48 * corner[1]),
        ud={},
    )
    touch.grab_current = strip
    box.to_widget = lambda *point: point
    box.parent.to_widget = lambda *point: point
    strip.collide_point = lambda *_point: True

    # when
    strip.on_touch_down(touch)
    if not heard:
        strip.on_touch_up(touch)

    # then
    assert heard == [expected]


def find_remove_mark(editor: _editor.QuizEditor, tooltip: str) -> RemoveMark:
    return next(
        widget
        for widget in editor.walk()
        if isinstance(widget, RemoveMark) and widget.tooltip == tooltip
    )


def test_corner_cross_removes_the_picture(editor):
    # given
    editor._textures["a" * 64 + ".jpg"] = Texture.create(size=(4, 2))
    editor.draft = set_picture(editor.draft, editor.current, "a" * 64 + ".jpg")

    # when
    find_remove_mark(editor, "Remove picture").dispatch("on_release")

    # then
    assert (editor.picture, find_question(editor.draft, 0).picture) == (
        None,
        None,
    )


def test_sound_card_shows_its_length_and_its_cross_removes_it(editor):
    # given
    clip = make_clip(bytes(2 * SAMPLE_RATE * 3))
    editor._keep_sound(editor.current, clip)
    shown = editor.sound_length

    # when
    find_remove_mark(editor, "Remove sound").dispatch("on_release")

    # then
    assert (shown, editor.has_sound) == ("0:03", False)


def test_last_added_question_has_the_strongest_colour(editor):
    # given
    editor.add_question()
    editor.add_question()

    # when
    editor.move_question(2, 0)

    # then
    shades = [tuple(box.shade) for box in editor.ids.strip.boxes]
    assert shades == [
        tuple(shade) for shade in _editor.shade_questions([2, 0, 1])
    ]


@pytest.mark.parametrize(
    ("keys", "expected"),
    [
        pytest.param([0], [1.0], id="a-lone-question-is-strongest"),
        pytest.param([0, 1, 2], [0.0, 0.5, 1.0], id="evenly-spread"),
        pytest.param([5, 0, 9], [0.5, 0.0, 1.0], id="by-age-not-place"),
    ],
)
def test_shades_spread_from_oldest_to_newest(keys, expected):
    # when
    shades = _editor.shade_questions(keys)

    # then
    palest = _editor.shade_questions([0, 1])[0]
    strongest = _editor.shade_questions([0])[0]
    assert [
        round((shade[0] - palest[0]) / (strongest[0] - palest[0]), 6)
        for shade in shades
    ] == expected


@pytest.mark.parametrize(
    ("point", "expected"),
    [
        pytest.param((10, 130), 0, id="row-above-goes-first"),
        pytest.param((70, 70), 2, id="left-of-the-second-box-on-its-row"),
        pytest.param((10, 70), 1, id="start-of-second-row"),
        pytest.param((500, 10), 3, id="below-everything-goes-last"),
    ],
)
def test_box_drop_follows_the_rows(point, expected):
    # given
    strip = _strip.QuestionStrip(editable=True)
    strip.show_boxes([_strip.BoxLook()] * 3)
    places = [(0, 100), (0, 50), (60, 50)]
    for box, pos in zip(strip.boxes, places, strict=True):
        box.pos, box.size = pos, (48, 48)
        box.to_window = lambda *p: p

    # when
    place = strip.find_place(*point)

    # then
    assert place == expected


def test_settings_panel_drives_the_quiz_settings(editor):
    # given
    widgets = list(editor.walk())
    switch = next(w for w in widgets if isinstance(w, SettingSwitch))
    at_end = next(
        w
        for w in widgets
        if isinstance(w, ChoiceSegment) and w.text == "At the end"
    )
    allowed = editor.draft.settings.allows_going_back

    # when
    switch.dispatch("on_release")
    at_end.dispatch("on_release")

    # then
    assert (
        editor.draft.settings.allows_going_back,
        editor.draft.settings.reveal,
        switch.active,
        at_end.selected,
    ) == (not allowed, RevealMode.at_end, not allowed, True)


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        pytest.param(TimerMode.off, (0, True), id="off-hides-the-seconds"),
        pytest.param(
            TimerMode.per_question, (1, False), id="a-timer-shows-them"
        ),
    ],
)
def test_seconds_are_shown_only_with_a_timer(editor, mode, expected):
    # when
    editor.choose_timer(mode, "30")

    # then
    seconds_box = editor.ids.seconds.parent
    assert (seconds_box.opacity, seconds_box.disabled) == expected


def test_dropped_option_moves_with_its_right_answer(editor):
    # given
    for index, text in enumerate(("a", "b", "c", "d")):
        editor.edit_option(index, text)
    editor.mark_right(0)
    rows = editor._options
    for place, row in enumerate(rows):
        row.y = 300 - 50 * place
    rows[0].y = 120

    # when
    rows[0].dispatch("on_dropped")

    # then
    question = find_question(editor.draft, editor.current)
    assert (
        question.options,
        question.correct,
        [row.letter for row in rows if row.right],
    ) == (("b", "c", "d", "a"), 3, ["D."])
