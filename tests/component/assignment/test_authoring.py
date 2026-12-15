import shutil
from pathlib import Path

import pytest
from PIL import Image
from pytest_mock import MockerFixture

from word_games.assignment import authoring as _authoring
from word_games.assignment import controller as _controller
from word_games.assignment.protection import seal_answer_key
from word_games.error import NotEditableError
from word_games.game.crossword import Crossword
from word_games.game.memory import Memory
from word_games.game.model import GameType
from word_games.media import Media
from word_games.picture import compress_picture


pytestmark = pytest.mark.controller

CROSSWORD = {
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
    ]
}


@pytest.fixture(autouse=True)
def fast_sealing(mocker: MockerFixture, fast_scrypt_params) -> None:
    mocker.patch.object(
        _controller,
        "seal_answer_key",
        side_effect=lambda key, **options: seal_answer_key(
            key, fast_scrypt_params, **options
        ),
    )


@pytest.fixture
def game_file(tmp_path) -> Path:
    return _authoring.export_assignment(
        "Animals", GameType.crossword, CROSSWORD, tmp_path / "Animals.json"
    )


def test_saved_game_opens_with_its_answers(game_file):
    # when
    saved = _authoring.open_for_editing(game_file, preview_side=100)

    # then
    assert (saved.source, saved.game) == (
        (game_file, "Animals"),
        Crossword.model_validate(CROSSWORD),
    )


def test_answers_stay_out_of_the_game_file(game_file, authored_folder):
    # when
    kept = "".join(path.read_text() for path in authored_folder.iterdir())

    # then
    assert ("CAT" in game_file.read_text(), "CAT" in kept) == (False, True)


def test_game_opens_with_its_pictures(tmp_path):
    # given
    source = tmp_path / "sun.png"
    pictures = []
    for colour in ("gold", "navy"):
        Image.new("RGB", (40, 20), colour).save(source)
        pictures.append(compress_picture(source))
    content = {
        "variant": "word_and_picture",
        "pairs": [
            {"first": {"text": word}, "second": {"picture": picture.name}}
            for word, picture in zip(("sun", "sea"), pictures, strict=True)
        ],
    }
    path = _authoring.export_assignment(
        "Nature",
        GameType.memory,
        content,
        tmp_path / "Nature.json",
        Media(pictures=tuple(pictures)),
    )

    # when
    saved = _authoring.open_for_editing(path, preview_side=10)

    # then
    assert (
        saved.game,
        sorted(saved.pictures.values()),
        {(view.width, view.height) for view in saved.previews.values()},
    ) == (Memory.model_validate(content), sorted(pictures), {(10, 5)})


def test_renamed_copy_can_still_be_edited(tmp_path, game_file):
    # given
    copy = tmp_path / "Animals (1).json"
    shutil.move(game_file, copy)

    # when
    saved = _authoring.open_for_editing(copy, preview_side=100)

    # then
    assert saved.source.path == copy


def remove_all(folder: Path) -> None:
    for path in folder.iterdir():
        path.unlink()


def damage_all(folder: Path) -> None:
    for path in folder.iterdir():
        path.write_text("{")


@pytest.mark.parametrize(
    ("spoil", "expected"),
    [
        pytest.param(remove_all, "another computer", id="made-elsewhere"),
        pytest.param(damage_all, "damaged", id="damaged"),
    ],
)
def test_game_without_its_answers_cannot_be_edited(
    game_file, authored_folder, spoil, expected
):
    # given
    spoil(authored_folder)

    # when
    with pytest.raises(NotEditableError) as error:
        _authoring.open_for_editing(game_file, preview_side=100)

    # then
    assert error.match(expected)


@pytest.mark.parametrize(
    ("title", "opened_title", "expected"),
    [
        pytest.param(
            "Animals", "Animals", ("Animals (1).json", False), id="same-title"
        ),
        pytest.param("Zoo", "Animals", ("Zoo.json", False), id="new-title"),
        pytest.param("Farm", "Animals", ("Farm.json", True), id="title-taken"),
        pytest.param("Farm", None, ("Farm.json", True), id="new-game"),
    ],
)
def test_edited_game_goes_back_to_its_own_file(
    tmp_path, mocker: MockerFixture, title, opened_title, expected
):
    # given
    (tmp_path / "Farm.json").write_text("{}")
    mocker.patch.object(
        _authoring,
        "locate_export_file",
        side_effect=lambda title: tmp_path / f"{title}.json",
    )
    opened = opened_title and _authoring.OpenedGame(
        tmp_path / "Animals (1).json", opened_title
    )

    # when
    path, replaces_another = _authoring.find_export_target(title, opened)

    # then
    assert (path.name, replaces_another) == expected
