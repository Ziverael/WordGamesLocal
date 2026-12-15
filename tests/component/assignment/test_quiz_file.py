import math
import struct
import wave
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from word_games.assignment import authoring as _authoring
from word_games.assignment import controller as _controller
from word_games.assignment.protection import seal_answer_key
from word_games.assignment.storage import load_assignment
from word_games.clip_import import import_clip
from word_games.game.model import GameType
from word_games.game.quiz_play import Mark
from word_games.media import Media


pytestmark = pytest.mark.controller

OPTIONS = ["Kraków", "Warsaw", "Gdańsk"]


@pytest.fixture
def game_file(tmp_path, mocker: MockerFixture, fast_scrypt_params) -> Path:
    mocker.patch.object(
        _controller,
        "seal_answer_key",
        side_effect=lambda key, **options: seal_answer_key(
            key, fast_scrypt_params, **options
        ),
    )
    sound_path = tmp_path / "bell.wav"
    with wave.open(str(sound_path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(8000)
        output.writeframes(
            b"".join(
                struct.pack("<h", int(9000 * math.sin(n))) for n in range(800)
            )
        )
    clip = import_clip(sound_path)
    content = {
        "questions": [
            {
                "item_id": "q1",
                "text": "Capital of Poland?",
                "sound": clip.name,
                "options": OPTIONS,
                "correct_option": 1,
            }
        ]
    }
    return _authoring.export_assignment(
        "Cities",
        GameType.quiz,
        content,
        tmp_path / "Cities.json",
        Media(sounds=(clip,)),
    )


@pytest.mark.parametrize(
    ("chosen", "expected"),
    [
        pytest.param(1, Mark(correct=True, right=1), id="right"),
        pytest.param(0, Mark(correct=False, right=1), id="wrong-shows-right"),
    ],
)
def test_choice_is_checked_and_the_right_option_found(
    game_file, chosen, expected
):
    # when
    mark = _controller.check_choice(
        load_assignment(game_file), "q1", OPTIONS, chosen
    )

    # then
    assert mark == expected


def test_grading_reveals_the_right_option_of_a_wrong_answer(game_file):
    # when
    grading = _controller.grade_quiz(
        load_assignment(game_file), {"q1": "Gdańsk"}, {"q1": OPTIONS}
    )

    # then
    assert (grading.score, dict(grading.revealed)) == ((0, 1), {"q1": "Warsaw"})


def test_sound_travels_in_the_file_and_plays_from_a_new_file(
    game_file, tmp_path
):
    # given
    assignment = load_assignment(game_file)
    name = next(iter(assignment.sounds))

    # when
    media = _controller.unpack_media(
        assignment, [], [name], 100, tmp_path / "clips"
    )

    # then
    played = media.sounds[name]
    assert (played.parent, played.read_bytes()[:4]) == (
        tmp_path / "clips",
        b"RIFF",
    )


def test_answers_cannot_be_read_in_the_file(game_file):
    # when
    text = game_file.read_text()

    # then
    assert ("Warsaw" in text, '"correct_option"' in text) == (True, False)


def test_quiz_opens_for_editing_with_its_sound(game_file):
    # when
    saved = _authoring.open_for_editing(game_file, preview_side=10)

    # then
    assert (saved.game.questions[0].correct_option, len(saved.sounds)) == (1, 1)
