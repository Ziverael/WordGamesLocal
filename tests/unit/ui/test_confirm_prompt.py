from collections.abc import Iterator
from unittest.mock import Mock

import pytest
from kivy.core.window import Window
from kivy.uix.behaviors import FocusBehavior
from pytest_mock import MockerFixture

from word_games.ui import widgets as _widgets


pytestmark = pytest.mark.atomic


@pytest.fixture
def prompt() -> Iterator[_widgets.ConfirmPrompt]:
    prompt = _widgets.ConfirmPrompt(message="Leave?", confirm_text="Leave")
    yield prompt
    prompt.dismiss(animation=False)


@pytest.fixture
def focused_typist(typist):
    Window.add_widget(typist)
    typist.focus = True
    return typist


def test_open_prompt_takes_the_keyboard(prompt, focused_typist):
    # when
    prompt.open(animation=False)

    # then
    assert (prompt.focus, focused_typist.focus) == (True, False)


@pytest.mark.parametrize("key", ["enter", "numpadenter"])
def test_enter_confirms(prompt, key):
    # given
    confirmed = Mock()
    prompt.bind(on_confirm=confirmed)
    prompt.open(animation=False)

    # when
    prompt.keyboard_on_key_down(None, (13, key), "", [])

    # then
    assert (confirmed.call_count, prompt.focus) == (1, False)


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        pytest.param("escape", False, id="esc-left-to-modal-view-to-cancel"),
        pytest.param("tab", True, id="tab"),
        pytest.param("a", True, id="letter"),
    ],
)
def test_keys_do_not_reach_the_screen_beneath(prompt, key, expected):
    # given
    prompt.open(animation=False)

    # when
    handled = prompt.keyboard_on_key_down(None, (0, key), "", [])

    # then
    assert handled == expected


def test_cancel_gives_the_keyboard_back(prompt, focused_typist):
    # given
    prompt.open(animation=False)

    # when
    prompt.dismiss(animation=False)

    # then
    assert (prompt.focus, focused_typist.focus) == (False, True)


def test_confirm_does_not_give_the_keyboard_back(prompt, focused_typist):
    # given
    prompt.open(animation=False)

    # when
    prompt.confirm()

    # then
    assert (prompt.focus, focused_typist.focus) == (False, False)


def test_releasing_esc_that_opened_the_prompt_keeps_its_keyboard(prompt):
    # given
    prompt.open(animation=False)

    # when
    prompt.keyboard_on_key_up(None, (27, "escape"))

    # then
    assert prompt.focus is True


def test_click_on_the_prompt_does_not_unfocus_the_screen(
    prompt, mocker: MockerFixture
):
    # given
    ignored = mocker.patch.object(FocusBehavior, "ignored_touch", [])
    touch = Mock(pos=prompt.center)

    # when
    prompt.on_touch_down(touch)

    # then
    assert ignored == [touch]
