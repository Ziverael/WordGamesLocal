from unittest.mock import Mock

import pytest
from pytest_mock import MockerFixture

from word_games.game.crossword import CrosswordLayout, Direction
from word_games.media import Media
from word_games.ui import saving as _saving
from word_games.ui.crossword import editor as _editor
from word_games.ui.widgets import ConfirmPrompt


pytestmark = pytest.mark.atomic


@pytest.fixture
def run_in_background(mocker: MockerFixture) -> Mock:
    return mocker.patch.object(_saving, "run_in_background")


@pytest.fixture
def editor(run_in_background) -> _editor.CrosswordEditor:
    return _editor.CrosswordEditor(layout=CrosswordLayout.freeform)


def write_word(editor, cell, text, direction=Direction.horizontal):
    editor.press_cell(cell, ctrl=False)
    if editor.direction != direction:
        editor.toggle_direction()
    for letter in text:
        editor.write(letter)
    editor.finish()


def listed_words(editor) -> list[tuple[str, str, str]]:
    return [
        (row.number, row.direction, row.answer)
        for row in reversed(editor.ids.words.children)
        if isinstance(row, _editor.WordRow)
    ]


def listed_lines(editor) -> list[str]:
    return [
        f"{widget.number} {widget.answer}"
        if isinstance(widget, _editor.WordRow)
        else widget.text
        for widget in reversed(editor.ids.words.children)
    ]


def test_typing_moves_the_cursor_in_the_writing_direction(editor):
    # given
    editor.press_cell((2, 2), ctrl=False)
    editor.toggle_direction()

    # when
    editor.write("o")
    editor.write("k")

    # then
    assert (editor.active, listed_words(editor)) == (
        (4, 2),
        [("1", "Down", "OK")],
    )


def test_refused_edit_shows_a_hint_and_keeps_the_draft(editor):
    # given
    write_word(editor, (0, 0), "cat")
    before = editor.draft
    editor.press_cell((0, 1), ctrl=False)

    # when
    editor.backspace()

    # then
    assert (editor.draft, "end of a word" in editor.hint) == (before, True)


def test_cannot_leave_a_single_letter_by_clicking_elsewhere(editor):
    # given
    editor.press_cell((3, 3), ctrl=False)
    editor.write("q")

    # when
    editor.press_cell((8, 8), ctrl=False)

    # then
    assert (editor.active, "two letters" in editor.hint) == ((3, 4), True)


def test_ctrl_click_selects_cells_that_backspace_deletes(editor):
    # given
    write_word(editor, (0, 0), "cat")
    for column in range(3):
        editor.press_cell((0, column), ctrl=True)

    # when
    editor.backspace()

    # then
    assert (dict(editor.draft.letters), editor.selection) == ({}, frozenset())


def test_word_list_edits_clues_and_numbers(editor):
    # given
    write_word(editor, (0, 0), "cat")
    write_word(editor, (2, 0), "dog")
    dog = list(reversed(editor.ids.words.children))[1]

    # when
    dog.dispatch("on_clue_edited", "Barks")
    dog.dispatch("on_number_entered", "1")

    # then
    assert [(item[0], item[2]) for item in listed_words(editor)] == [
        ("1", "DOG"),
        ("2", "CAT"),
    ]


def test_save_without_a_title_shows_a_hint(editor, run_in_background):
    # given
    write_word(editor, (0, 0), "cat")

    # when
    editor.save()

    # then
    assert (editor.hint, run_in_background.called) == (
        "Add a title before saving.",
        False,
    )


def test_save_with_title_and_clues_checks_the_target_in_the_background(
    editor, run_in_background
):
    # given
    write_word(editor, (0, 0), "cat")
    editor.change_clue(((0, 0), Direction.horizontal), "Pet")
    editor.assignment_title = "Animals"

    # when
    editor.save()
    task = run_in_background.call_args.args[0]

    # then
    assert (editor.saving, task.func, task.args) == (
        True,
        _saving.find_export_target,
        ("Animals", None),
    )


@pytest.fixture
def open_prompt(mocker: MockerFixture) -> Mock:
    return mocker.patch.object(ConfirmPrompt, "open", autospec=True)


def test_existing_file_asks_before_exporting(
    editor, run_in_background, open_prompt, tmp_path
):
    # when
    editor._confirm_and_export(
        "Animals", {}, Media(), tmp_path / "Animals.json", replaces_another=True
    )

    # then
    assert (open_prompt.call_count, run_in_background.call_count) == (1, 0)


def test_confirming_the_prompt_exports(
    editor, run_in_background, open_prompt, tmp_path
):
    # given
    editor._confirm_and_export(
        "Animals", {}, Media(), tmp_path / "Animals.json", replaces_another=True
    )
    prompt = open_prompt.call_args.args[0]

    # when
    prompt.dispatch("on_confirm")

    # then
    assert run_in_background.call_count == 1


@pytest.fixture
def blocked_editor(run_in_background) -> _editor.CrosswordEditor:
    return _editor.CrosswordEditor(layout=CrosswordLayout.blocked_grid)


def test_saved_blocked_grid_mentions_asymmetric_blocks(
    blocked_editor, tmp_path
):
    # given
    write_word(blocked_editor, (0, 0), "cat")
    path = tmp_path / "Animals.json"

    # when
    blocked_editor._report_saved(path)

    # then
    assert blocked_editor.hint == (
        f"Saved to {path}. The black blocks are not symmetric;"
        " printed crosswords usually are."
    )


@pytest.mark.parametrize(
    ("layout", "expected"),
    [
        pytest.param(
            CrosswordLayout.blocked_grid, [False, False], id="blocked"
        ),
        pytest.param(CrosswordLayout.freeform, [True, True], id="freeform"),
    ],
)
def test_word_numbers_are_locked_only_in_a_blocked_grid(
    run_in_background, layout, expected
):
    # given
    editor = _editor.CrosswordEditor(layout=layout)
    write_word(editor, (0, 0), "cat")
    write_word(editor, (0, 0), "cow", Direction.vertical)

    # when
    rows = [
        widget
        for widget in editor.ids.words.children
        if isinstance(widget, _editor.WordRow)
    ]

    # then
    assert [row.number_editable for row in rows] == expected


def test_blocked_grid_lists_words_under_across_and_down(blocked_editor):
    # given
    write_word(blocked_editor, (0, 0), "cat")
    write_word(blocked_editor, (0, 0), "cow", Direction.vertical)

    # when
    lines = listed_lines(blocked_editor)

    # then
    assert lines == ["Across", "1 CAT", "Down", "1 COW"]


@pytest.fixture
def codeword_editor(run_in_background) -> _editor.CrosswordEditor:
    editor = _editor.CrosswordEditor(layout=CrosswordLayout.codeword)
    write_word(editor, (0, 0), "cat")
    return editor


def listed_letter_key(editor) -> list[tuple[str, bool]]:
    return [
        (row.letter, row.given)
        for row in reversed(editor.ids.words.children)
        if isinstance(row, _editor.LetterRow)
    ]


def test_codeword_lists_its_letters_in_number_order(codeword_editor):
    # when
    codes = [
        row.code
        for row in reversed(codeword_editor.ids.words.children)
        if isinstance(row, _editor.LetterRow)
    ]

    # then
    assert codes == ["1", "2", "3"]


def test_giving_a_letter_marks_it_in_the_key(codeword_editor):
    # when
    codeword_editor.toggle_given("A")

    # then
    assert sorted(listed_letter_key(codeword_editor)) == [
        ("A", True),
        ("C", False),
        ("T", False),
    ]


def test_given_button_on_a_letter_row_gives_its_letter(codeword_editor):
    # given
    row = next(
        widget
        for widget in codeword_editor.ids.words.children
        if isinstance(widget, _editor.LetterRow) and widget.letter == "A"
    )

    # when
    row.dispatch("on_given_toggled")

    # then
    assert codeword_editor.draft.starters == {"A"}


def test_new_crossword_has_no_unsaved_changes(editor):
    # then
    assert editor.has_unsaved_changes() is False


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(
            lambda editor: write_word(editor, (0, 0), "cat"), id="grid"
        ),
        pytest.param(
            lambda editor: setattr(editor, "assignment_title", "Animals"),
            id="title",
        ),
    ],
)
def test_changes_are_unsaved_until_saved(editor, change):
    # when
    change(editor)

    # then
    assert editor.has_unsaved_changes() is True


def test_saved_crossword_has_no_unsaved_changes(
    editor, run_in_background, tmp_path
):
    # given
    write_word(editor, (0, 0), "cat")
    editor.change_clue(((0, 0), Direction.horizontal), "Pet")
    editor.assignment_title = "Animals"
    editor.save()
    path = tmp_path / "Animals.json"
    run_in_background.call_args.kwargs["on_done"]((path, False))

    # when
    run_in_background.call_args.kwargs["on_done"](path)

    # then
    assert editor.has_unsaved_changes() is False
