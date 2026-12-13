from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from word_games.assignment import controller as _controller
from word_games.assignment.model import (
    PlayStatus,
    Progress,
    SavedGameWithChecksum,
)
from word_games.assignment.protection import seal_answer_key
from word_games.assignment.storage import (
    load_assignment,
    read_file_date,
    save_assignment,
)
from word_games.error import SavedGameRemovalError
from word_games.game.model import GameType


pytestmark = pytest.mark.controller


@pytest.fixture
def empty_cache() -> dict[Path, SavedGameWithChecksum]:
    return {}


@pytest.fixture
def save_game(tmp_path, fast_scrypt_params, mocker: MockerFixture):
    mocker.patch.object(
        _controller,
        "seal_answer_key",
        side_effect=lambda key, **options: seal_answer_key(
            key, fast_scrypt_params, **options
        ),
    )

    def save(title: str, best: int | None = None, layout: str = "freeform"):
        content = {
            "layout": layout,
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
        assignment = _controller.create_assignment(
            title, GameType.crossword, content
        )
        if best is not None:
            assignment = assignment.model_copy(
                update={"progress": Progress(best=best)}
            )
        path = tmp_path / f"{title}.json"
        save_assignment(assignment, path)
        return path

    return save


def test_saved_games_are_listed_by_title_with_their_progress(
    tmp_path,
    save_game,
    empty_cache,
):
    # given
    save_game("Zoo", best=1)
    save_game("animals", layout="blocked_grid")

    # when
    saved = _controller.list_saved_games(tmp_path, empty_cache)

    # then
    assert [
        (game.title, game.subtype, game.best, game.total, game.status)
        for game in saved.games
    ] == [
        ("animals", "blocked_grid", None, 1, PlayStatus.not_played),
        ("Zoo", "freeform", 1, 1, PlayStatus.perfect),
    ]


def test_files_that_are_not_games_are_listed_apart(
    tmp_path, save_game, empty_cache
):
    # given
    save_game("Animals")
    (tmp_path / "notes.json").write_text("{not json")

    # when
    saved = _controller.list_saved_games(tmp_path, empty_cache)

    # then
    assert (
        [game.title for game in saved.games],
        [path.name for path in saved.unreadable],
    ) == (["Animals"], ["notes.json"])


def test_missing_folder_has_no_saved_games(tmp_path, empty_cache):
    # when
    saved = _controller.list_saved_games(tmp_path / "missing", empty_cache)

    # then
    assert saved == ([], [])


def test_removing_a_saved_game_deletes_its_file(tmp_path, save_game):
    # given
    path = save_game("Animals")

    # when
    _controller.remove_saved_game(path, tmp_path)

    # then
    assert list(tmp_path.iterdir()) == []


@pytest.fixture
def warm_cache(tmp_path, save_game) -> dict[Path, SavedGameWithChecksum]:
    """Animals and Farm, both listed once, so both are in the cache."""
    save_game("Animals")
    save_game("Farm")
    cache: dict[Path, SavedGameWithChecksum] = {}
    _controller.list_saved_games(tmp_path, cache)
    return cache


@pytest.fixture
def load_spy(mocker: MockerFixture):
    return mocker.spy(_controller, "load_assignment")


def change_nothing(_folder: Path, _save_game) -> None:
    pass


def rename_farm(_folder: Path, save_game) -> None:
    path = save_game("Farm")
    path.write_text(path.read_text().replace('"Farm"', '"Big farm"'))


def remove_animals(folder: Path, _save_game) -> None:
    (folder / "Animals.json").unlink()


def add_zoo(_folder: Path, save_game) -> None:
    save_game("Zoo")


def break_farm(folder: Path, _save_game) -> None:
    (folder / "Farm.json").write_text("{not json")


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        pytest.param(
            change_nothing,
            (["Animals", "Farm"], [], ["Animals.json", "Farm.json"], []),
            id="unchanged-files-are-not-loaded",
        ),
        pytest.param(
            rename_farm,
            (
                ["Animals", "Big farm"],
                ["Farm.json"],
                ["Animals.json", "Farm.json"],
                [],
            ),
            id="changed-file-is-loaded-again",
        ),
        pytest.param(
            remove_animals,
            (["Farm"], [], ["Farm.json"], []),
            id="removed-file-leaves-the-cache",
        ),
        pytest.param(
            add_zoo,
            (
                ["Animals", "Farm", "Zoo"],
                ["Zoo.json"],
                ["Animals.json", "Farm.json", "Zoo.json"],
                [],
            ),
            id="new-file-is-loaded-and-cached",
        ),
        pytest.param(
            break_farm,
            (
                ["Animals"],
                ["Farm.json"],
                ["Animals.json", "Farm.json"],
                ["Farm.json"],
            ),
            id="broken-file-is-not-served-from-the-cache",
        ),
    ],
)
def test_second_visit_loads_only_what_changed(
    tmp_path, save_game, warm_cache, load_spy, change, expected
):
    # given
    change(tmp_path, save_game)
    load_spy.reset_mock()

    # when
    saved = _controller.list_saved_games(tmp_path, warm_cache)

    # then
    assert (
        [game.title for game in saved.games],
        sorted(call.args[0].name for call in load_spy.call_args_list),
        sorted(path.name for path in warm_cache),
        [path.name for path in saved.unreadable],
    ) == expected


def test_cache_entry_with_matching_checksum_is_trusted(
    tmp_path, save_game, empty_cache, load_spy
):
    # given
    path = save_game("Animals")
    cached = _controller.summarize_saved_game(
        path, _controller.load_assignment(path)
    )._replace(title="From the cache")
    empty_cache[path] = SavedGameWithChecksum(
        game=cached, checksum=_controller.get_file_checksum(path)
    )
    load_spy.reset_mock()

    # when
    saved = _controller.list_saved_games(tmp_path, empty_cache)

    # then
    assert ([game.title for game in saved.games], load_spy.call_count) == (
        ["From the cache"],
        0,
    )


def test_reloaded_file_replaces_its_cache_entry(
    tmp_path, save_game, warm_cache
):
    # given
    old_entry = warm_cache[tmp_path / "Farm.json"]
    rename_farm(tmp_path, save_game)

    # when
    _controller.list_saved_games(tmp_path, warm_cache)

    # then
    new_entry = warm_cache[tmp_path / "Farm.json"]
    assert (new_entry.game.title, new_entry.checksum != old_entry.checksum) == (
        "Big farm",
        True,
    )


@pytest.mark.parametrize(
    "relative_path",
    [
        pytest.param("inner/Animals.json", id="json-outside-the-folder"),
        pytest.param("Animals.txt", id="not-a-json-file"),
        pytest.param("../Animals.json", id="json-above-the-folder"),
    ],
)
def test_only_saved_games_can_be_removed(tmp_path, relative_path: str):
    # given
    folder = tmp_path / "games"
    path = folder / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}")

    # when
    with pytest.raises(SavedGameRemovalError):
        _controller.remove_saved_game(path, folder)

    # then
    assert path.exists()


def test_removing_an_already_deleted_game_succeeds(tmp_path):
    # given
    folder = tmp_path / "games"
    folder.mkdir()
    path = folder / "Animals.json"

    # when
    _controller.remove_saved_game(path, folder)

    # then
    assert not path.exists()


def test_saved_game_date_is_when_the_game_was_created(
    tmp_path, save_game, empty_cache
):
    # given
    path = save_game("Animals")
    created_at = load_assignment(path).created_at

    # when
    saved = _controller.list_saved_games(tmp_path, empty_cache)

    # then
    assert saved.games[0].saved_at == created_at


def test_saved_game_without_creation_date_uses_the_file_date(
    tmp_path, save_game, empty_cache
):
    # given
    path = save_game("Animals")
    save_assignment(
        load_assignment(path).model_copy(update={"created_at": None}), path
    )

    # when
    saved = _controller.list_saved_games(tmp_path, empty_cache)

    # then
    assert saved.games[0].saved_at == read_file_date(path)
