from pathlib import Path

import pytest
from PIL import Image
from pytest_mock import MockerFixture

from word_games.assignment import authoring as _authoring
from word_games.assignment import controller as _controller
from word_games.assignment.model import Effort, Progress
from word_games.assignment.protection import seal_answer_key
from word_games.assignment.storage import load_assignment
from word_games.error import InvalidAssignmentFileError, InvalidPictureError
from word_games.game.model import GameType
from word_games.media import Media
from word_games.picture import Picture, compress_picture


pytestmark = pytest.mark.controller


@pytest.fixture
def pictures(tmp_path) -> list[Picture]:
    compressed = []
    for colour in ("gold", "navy"):
        source = tmp_path / f"{colour}.png"
        Image.new("RGB", (40, 20), colour).save(source)
        compressed.append(compress_picture(source))
        source.unlink()
    return compressed


@pytest.fixture
def game_file(
    tmp_path, pictures, mocker: MockerFixture, fast_scrypt_params
) -> Path:
    mocker.patch.object(
        _controller,
        "seal_answer_key",
        side_effect=lambda key, **options: seal_answer_key(
            key, fast_scrypt_params, **options
        ),
    )
    content = {
        "variant": "word_and_picture",
        "pairs": [
            {"first": {"text": word}, "second": {"picture": picture.name}}
            for word, picture in zip(("sun", "sea"), pictures, strict=True)
        ],
    }
    return _authoring.export_assignment(
        "Nature",
        GameType.memory,
        content,
        tmp_path / "Nature.json",
        Media(pictures=tuple(pictures)),
    )


def test_one_file_holds_the_game_and_its_pictures(
    tmp_path, game_file, pictures
):
    # given
    names = [picture.name for picture in pictures]

    # when
    unpacked = _controller.unpack_pictures(
        load_assignment(game_file), names, max_side=100
    )

    # then
    assert (
        list(tmp_path.iterdir()),
        [(pixels.width, pixels.height) for pixels in unpacked.values()],
    ) == ([game_file], [(40, 20), (40, 20)])


def test_exported_cards_pair_up_through_the_sealed_key(game_file, pictures):
    # given
    assignment = load_assignment(game_file)
    ids = {
        card.get("text") or card["picture"]: card["item_id"]
        for card in assignment.content["cards"]
    }
    sun, sea = (ids[picture.name] for picture in pictures)

    # when
    matches = [
        _controller.check_pair(assignment, *cards)
        for cards in ((ids["sun"], sun), (sun, ids["sun"]), (ids["sun"], sea))
    ]

    # then
    assert matches == [True, True, False]


def test_recording_a_score_keeps_the_pictures(game_file):
    # given
    before = load_assignment(game_file)
    effort = Effort(tries=3, seconds=20)

    # when
    _controller.grade_and_record_attempt(before, {}, game_file, effort)

    # then
    after = load_assignment(game_file)
    assert (after.pictures, after.progress) == (
        before.pictures,
        Progress(best=0, effort=effort),
    )


def test_missing_picture_is_refused(game_file):
    # when / then
    with pytest.raises(InvalidPictureError):
        _controller.unpack_pictures(
            load_assignment(game_file), ["b" * 64 + ".jpg"], max_side=100
        )


def test_picture_name_cannot_be_a_path(game_file, pictures):
    # given
    game_file.write_text(
        game_file.read_text().replace(pictures[0].name, "../../evil.png")
    )

    # when / then
    with pytest.raises(InvalidAssignmentFileError):
        load_assignment(game_file)
