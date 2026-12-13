import pytest
from pytest_mock import MockerFixture

from word_games.assignment import authoring as _authoring
from word_games.assignment import controller as _controller
from word_games.assignment import storage as _storage
from word_games.assignment.protection import seal_answer_key
from word_games.error import MissingTitleError
from word_games.game.model import GameType


pytestmark = pytest.mark.atomic


@pytest.fixture
def crossword_content() -> dict[str, object]:
    return {
        "rows": 5,
        "columns": 5,
        "entries": [
            {
                "item_id": "w1",
                "number": 1,
                "clue": "Pet",
                "answer": "CAT",
                "row": 0,
                "column": 0,
                "direction": "horizontal",
            }
        ],
    }


@pytest.mark.controller
def test_exported_file_loads_back_without_plain_answers(
    tmp_path, crossword_content, fast_scrypt_params, mocker: MockerFixture
):
    # given
    mocker.patch.object(
        _controller,
        "seal_answer_key",
        side_effect=lambda key, **options: seal_answer_key(
            key, fast_scrypt_params, **options
        ),
    )
    path = tmp_path / "Word Games" / "Animals.json"

    # when
    _authoring.export_assignment(
        "  Animals ", GameType.crossword, crossword_content, path
    )
    loaded = _storage.load_assignment(path)

    # then
    assert (loaded.title, "CAT" in path.read_text()) == ("Animals", False)


@pytest.mark.controller
def test_export_without_a_title_is_refused(tmp_path, crossword_content):
    # when
    with pytest.raises(MissingTitleError) as error:
        _authoring.export_assignment(
            "   ", GameType.crossword, crossword_content, tmp_path / "x.json"
        )

    # then
    assert error.match("title")
