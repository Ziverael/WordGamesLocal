import pytest
from pytest_mock import MockerFixture

from word_games.assignment import controller as _controller
from word_games.assignment import storage as _storage
from word_games.assignment.model import (
    SCHEMA_VERSION,
    Assignment,
    PlayStatus,
    Progress,
)
from word_games.assignment.protection import seal_answer_key
from word_games.error import InvalidAssignmentFileError
from word_games.game.model import GameType


pytestmark = pytest.mark.atomic


@pytest.fixture
def assignment(fast_scrypt_params) -> Assignment:
    return Assignment(
        title="Geo",
        game_type=GameType.quiz,
        content={"questions": []},
        answer_key=seal_answer_key({"q1": "Paris"}, fast_scrypt_params),
    )


def test_saved_assignment_loads_back(tmp_path, assignment):
    # given
    path = tmp_path / "geo.json"
    _storage.save_assignment(assignment, path)

    # when
    loaded = _storage.load_assignment(path)

    # then
    assert loaded == assignment


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param(b"not json", id="garbage"),
        pytest.param(b'{"title": "x"}', id="missing-fields"),
    ],
)
def test_invalid_file_is_rejected(tmp_path, payload):
    # given
    path = tmp_path / "bad.json"
    path.write_bytes(payload)

    # when
    with pytest.raises(InvalidAssignmentFileError) as error:
        _storage.load_assignment(path)

    # then
    assert error.type is InvalidAssignmentFileError


def test_oversized_file_is_rejected(tmp_path, mocker: MockerFixture):
    # given
    mocker.patch.object(_storage, "_MAX_ASSIGNMENT_FILE_BYTES", 100)
    path = tmp_path / "big.json"
    path.write_bytes(b" " * 101)

    # when
    with pytest.raises(InvalidAssignmentFileError) as error:
        _storage.load_assignment(path)

    # then
    assert error.match("exceeds")


def test_version_1_file_loads_as_not_played(tmp_path, assignment):
    # given
    path = tmp_path / "geo.json"
    path.write_text(
        assignment.model_dump_json(exclude={"progress"}).replace(
            f'"schema_version":{SCHEMA_VERSION}', '"schema_version":1'
        )
    )

    # when
    loaded = _storage.load_assignment(path)

    # then
    assert (loaded.schema_version, loaded.progress) == (1, None)


def test_best_score_above_the_game_total_is_rejected(tmp_path, assignment):
    # given
    path = tmp_path / "geo.json"
    path.write_text(
        assignment.model_dump_json().replace(
            '"progress":null', '"progress":{"best":2}'
        )
    )

    # when
    with pytest.raises(InvalidAssignmentFileError) as error:
        _storage.load_assignment(path)

    # then
    assert error.match("not a valid assignment")


@pytest.mark.parametrize(
    ("best", "expected"),
    [
        pytest.param(None, PlayStatus.not_played, id="never-finished"),
        pytest.param(0, PlayStatus.completed, id="finished-with-zero"),
        pytest.param(1, PlayStatus.perfect, id="every-point"),
    ],
)
def test_play_status_follows_the_best_score(assignment, best, expected):
    # given
    played = assignment.model_copy(
        update={"progress": None if best is None else Progress(best=best)}
    )

    # when
    status = _controller.find_play_status(played)

    # then
    assert status == expected


def test_only_json_files_in_the_folder_are_listed(tmp_path):
    # given
    (tmp_path / "b.json").write_text("{}")
    (tmp_path / "a.json").write_text("{}")
    (tmp_path / "notes.txt").write_text("")
    (tmp_path / "folder.json").mkdir()

    # when
    files = _storage.list_assignment_files(tmp_path)

    # then
    assert [path.name for path in files] == ["a.json", "b.json"]


def test_file_that_would_fill_the_memory_is_not_parsed(
    tmp_path, mocker: MockerFixture
):
    # given
    parse = mocker.spy(_storage.Assignment, "model_validate_json")
    path = tmp_path / "bomb.json"
    path.write_bytes(b"[" + b"[]," * _storage._MAX_VALUES + b"[]]")

    # when
    with pytest.raises(InvalidAssignmentFileError):
        _storage.load_assignment(path)

    # then
    assert parse.call_count == 0


def test_game_too_large_to_open_again_is_not_saved(
    tmp_path, assignment, mocker: MockerFixture
):
    # given
    mocker.patch.object(_storage, "_MAX_ASSIGNMENT_FILE_BYTES", 100)
    path = tmp_path / "geo.json"

    # when
    with pytest.raises(InvalidAssignmentFileError) as error:
        _storage.save_assignment(assignment, path)

    # then
    assert (error.match("fewer or smaller pictures"), path.exists()) == (
        True,
        False,
    )
