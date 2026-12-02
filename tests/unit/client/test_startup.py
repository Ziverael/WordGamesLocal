import subprocess
import sys
from unittest.mock import Mock

import pytest
from pytest_mock import MockerFixture

from word_games.ui import sound as _sound


pytestmark = pytest.mark.atomic


@pytest.mark.parametrize(
    "module",
    [
        "word_games.ui.sound",
        "word_games.student.main",
        "word_games.teacher.main",
    ],
)
def test_opening_the_sound_device_comes_before_the_window(module):
    # given
    probe = f"import sys, {module}; print('kivy.core.window' in sys.modules)"

    # when
    result = subprocess.run(  # noqa: S603  fixed interpreter and code
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        check=True,
        env={"KIVY_NO_ARGS": "1", "KIVY_NO_CONSOLELOG": "1"},
    )

    # then
    assert result.stdout.strip() == "False"


@pytest.fixture
def load_sound(mocker: MockerFixture) -> Mock:
    mocker.patch.dict(_sound._prepared, clear=True)
    return mocker.patch.object(_sound.SoundLoader, "load")


def test_fanfare_is_not_loaded_when_it_is_played(load_sound):
    # when
    _sound.play_fanfare()

    # then
    assert load_sound.call_count == 0


def test_prepared_fanfare_plays(load_sound):
    # given
    _sound.prepare_sound()

    # when
    _sound.play_fanfare()

    # then
    assert load_sound.return_value.play.call_count == 1
