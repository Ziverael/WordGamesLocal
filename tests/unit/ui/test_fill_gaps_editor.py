from unittest.mock import Mock

import pytest
from pytest_mock import MockerFixture

from word_games.game.fill_gaps_draft import DraftSentence, Gap
from word_games.ui import saving as _saving
from word_games.ui.fill_gaps import editor as _editor


pytestmark = pytest.mark.atomic


@pytest.fixture
def run_in_background(mocker: MockerFixture) -> Mock:
    return mocker.patch.object(_saving, "run_in_background")


@pytest.fixture
def editor(run_in_background) -> _editor.FillGapsEditor:
    editor = _editor.FillGapsEditor()
    list_rows(editor)[0].ids.field.text = "I go home"
    return editor


def list_rows(editor: _editor.FillGapsEditor) -> list[_editor.SentenceRow]:
    return list(reversed(editor.ids.sentences.children))


@pytest.mark.parametrize(
    ("selection", "expected"),
    [
        pytest.param((2, 4), ((Gap(2, 4),), ""), id="exact"),
        pytest.param(
            (1, 5),
            (
                (Gap(2, 4),),
                "The gap was shortened: spaces at its beginning or end were"
                " left out.",
            ),
            id="with-spaces",
        ),
        pytest.param(
            None,
            (
                (),
                "First select the part of the sentence to turn into a gap.",
            ),
            id="nothing-selected",
        ),
    ],
)
def test_selected_text_becomes_a_gap(editor, selection, expected):
    # given
    row = list_rows(editor)[0]
    if selection is not None:
        row.ids.field.select_text(*selection)

    # when
    row.make_gap()

    # then
    assert (editor.draft.sentences[0].gaps, editor.hint) == expected


def test_ctrl_g_makes_a_gap(editor):
    # given
    field = list_rows(editor)[0].ids.field
    field.select_text(2, 4)

    # when
    field.keyboard_on_key_down(None, (103, "g"), "g", ["ctrl"])

    # then
    assert editor.draft.sentences[0].gaps == (Gap(2, 4),)


def test_clicked_gap_becomes_text_again(editor):
    # given
    editor.make_gap(0, 2, 4)

    # when
    list_rows(editor)[0].dispatch("on_gap_removed", 0)

    # then
    assert (editor.draft.sentences[0].gaps, list_rows(editor)[0].preview) == (
        (),
        "",
    )


def test_brackets_in_a_sentence_are_not_markup():
    # when
    preview = _editor.describe_gaps(
        DraftSentence(0, "[b]x[/b] go", (Gap(9, 11),))
    )

    # then
    assert preview.startswith("&bl;b&br;x&bl;/b&br; [ref=0]")


def test_choices_are_shown_and_unsaved(editor):
    # given
    editor._mark_saved()

    # when
    editor.toggle_case_sensitive()
    editor.toggle_reveals_answers()

    # then
    assert (
        editor.case_sensitive,
        editor.reveals_answers,
        editor.has_unsaved_changes(),
    ) == (True, True, True)


def test_enter_in_the_last_sentence_adds_another(editor):
    # when
    list_rows(editor)[-1].dispatch("on_next")

    # then
    assert len(list_rows(editor)) == 2


@pytest.mark.parametrize(
    ("with_gap", "expected"),
    [
        pytest.param(True, ("", True), id="finished"),
        pytest.param(False, ("Sentence 1 has no gap.", False), id="no-gap"),
    ],
)
def test_only_a_finished_game_is_saved(
    editor, run_in_background, with_gap, expected
):
    # given
    editor.assignment_title = "Verbs"
    if with_gap:
        editor.make_gap(0, 2, 4)

    # when
    editor.save()

    # then
    assert (editor.hint, run_in_background.called) == expected
