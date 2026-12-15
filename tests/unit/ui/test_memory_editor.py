from pathlib import Path
from unittest.mock import Mock

import pytest
from pytest_mock import MockerFixture

from word_games.assignment.controller import LARGE_GAME_BYTES
from word_games.constants import MEGABYTE
from word_games.game.memory import CardOrder, MemoryVariant
from word_games.media import Media
from word_games.picture import Picture, PixelData
from word_games.ui import saving as _saving
from word_games.ui.memory import arranger as _arranger
from word_games.ui.memory import editor as _editor


pytestmark = pytest.mark.atomic

PIXELS = PixelData(1, 1, bytes(4))


@pytest.fixture
def run_in_background(mocker: MockerFixture) -> Mock:
    mock = mocker.patch.object(_saving, "run_in_background")
    return mocker.patch.object(_editor, "run_in_background", mock)


@pytest.fixture
def editor(run_in_background) -> _editor.MemoryEditor:
    return _editor.MemoryEditor()


def list_rows(editor: _editor.MemoryEditor) -> list[_editor.PairRow]:
    return list(reversed(editor.ids.pairs.children))


def write_pairs(editor: _editor.MemoryEditor, *pairs: tuple[str, str]) -> None:
    for row, (word, match) in zip(list_rows(editor), pairs, strict=False):
        row.ids.word.text = word
        row.ids.match.text = match


def add_pictures(editor: _editor.MemoryEditor, *sizes: int) -> None:
    editor.choose_variant(MemoryVariant.word_and_picture)
    for pair, size in zip(editor.draft.pairs, sizes, strict=False):
        picture = Mock(spec=Picture)
        picture.name = f"{pair.key:064}.jpg"
        picture.data = Mock(__len__=Mock(return_value=size))
        editor._keep_picture(pair.key, (picture, PIXELS))


def test_typed_words_appear_on_the_cards(editor):
    # given
    editor.choose_variant(MemoryVariant.two_words)

    # when
    write_pairs(editor, ("go", "went"), ("be", "was"))

    # then
    assert [(card.text, card.face_up) for card in editor.ids.cards.cards] == [
        ("go", True),
        ("went", True),
        ("be", True),
        ("was", True),
    ]


def test_chosen_options_are_shown(editor):
    # when
    editor.choose_variant(MemoryVariant.word_and_picture)
    editor.choose_order(CardOrder.manual)

    # then
    assert (
        {row.variant for row in list_rows(editor)},
        editor.variant,
        editor.ids.cards.movable,
    ) == ({MemoryVariant.word_and_picture}, "word_and_picture", True)


def test_hidden_field_gives_its_width_back(editor):
    # given
    editor.choose_variant(MemoryVariant.two_words)
    field = list_rows(editor)[0].ids.match
    field.width = 150

    # when
    editor.choose_variant(MemoryVariant.same_word)

    # then
    assert field.width == 0


def test_typing_keeps_the_rows(editor):
    # given
    rows = list_rows(editor)

    # when
    write_pairs(editor, ("go", ""))

    # then
    assert list_rows(editor) == rows


def test_removed_pair_renumbers_the_rest(editor):
    # given
    write_pairs(editor, ("a", ""), ("b", ""), ("c", ""), ("d", ""))

    # when
    list_rows(editor)[1].dispatch("on_remove")

    # then
    assert [(row.number, row.word) for row in list_rows(editor)] == [
        ("1", "a"),
        ("2", "c"),
        ("3", "d"),
    ]


def test_enter_in_the_last_pair_adds_another(editor):
    # when
    list_rows(editor)[-1].dispatch("on_next")

    # then
    assert len(list_rows(editor)) == 5


def test_unfinished_game_is_not_saved(editor, run_in_background):
    # given
    editor.assignment_title = "Verbs"

    # when
    editor.save()

    # then
    assert (editor.hint, run_in_background.called) == (
        "Write at least 2 pairs before saving.",
        False,
    )


@pytest.mark.parametrize(
    ("sizes", "expected"),
    [
        pytest.param((10, 10), [], id="small"),
        pytest.param((75 * MEGABYTE, 0), [], id="exactly-100-mb-in-the-file"),
        pytest.param(
            (75 * MEGABYTE, 15 * MEGABYTE),
            [
                "This game takes 120 MB because of its pictures or sounds,"
                " which makes it hard to send. Smaller ones are better. Save"
                " it anyway?"
            ],
            id="above",
        ),
    ],
)
def test_large_game_warns_before_saving(editor, prompts, sizes, expected):
    # given
    write_pairs(editor, ("cat", ""), ("dog", ""))
    add_pictures(editor, *sizes)
    editor.assignment_title = "Pets"

    # when
    editor.save()

    # then
    assert ([prompt.message for prompt in prompts], editor.saving) == (
        expected,
        not expected,
    )


def test_large_game_is_saved_when_confirmed(
    editor, run_in_background, confirm_prompts
):
    # given
    write_pairs(editor, ("cat", ""), ("dog", ""))
    add_pictures(editor, LARGE_GAME_BYTES, 1)
    editor.assignment_title = "Pets"

    # when
    editor.save()

    # then
    assert run_in_background.call_args.args[0].args == ("Pets", None)


def test_existing_file_asks_before_replacing(
    editor, run_in_background, prompts
):
    # when
    editor._confirm_and_export(
        "Pets", {}, Media(), Path("/g/Pets.json"), replaces_another=True
    )

    # then
    assert (len(prompts), run_in_background.called) == (1, False)


def test_saving_clears_unsaved_changes(editor):
    # given
    write_pairs(editor, ("cat", ""), ("dog", ""))
    editor.assignment_title = "Pets"
    before = editor.has_unsaved_changes()
    editor.save()

    # when
    editor._report_saved(Path("/g/Pets.json"))

    # then
    assert (before, editor.has_unsaved_changes()) == (True, False)


def test_refused_picture_is_explained(editor):
    # when
    editor._report_failure(ValueError("notes.txt is not a picture."))

    # then
    assert editor.hint == "notes.txt is not a picture."


@pytest.mark.parametrize(
    ("drops", "expected"),
    [
        pytest.param([(0, 2)], [(0, 2)], id="dragged-onto-another"),
        pytest.param([(0, 0), (2, 2)], [(0, 2)], id="clicked-one-by-one"),
        pytest.param([(0, 0), (0, 0)], [], id="clicked-twice"),
        pytest.param([(0, None)], [], id="dropped-beside-the-cards"),
    ],
)
def test_cards_are_swapped_by_dragging_or_clicking(drops, expected):
    # given
    arranger = _arranger.CardArranger(movable=True)
    swaps: list[tuple[int, int]] = []
    arranger.bind(on_swap=lambda _cards, *places: swaps.append(places))

    # when
    for dragged, target in drops:
        arranger._drop(dragged, target)

    # then
    assert swaps == expected
