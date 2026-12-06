from collections.abc import Iterator

import pytest
from kivy.uix.behaviors import FocusBehavior
from kivy.uix.widget import Widget
from pytest_mock import MockerFixture

from word_games.i18n import SOURCE_LANGUAGE
from word_games.ui.translator import translator
from word_games.ui.widgets import ConfirmPrompt


@pytest.fixture(autouse=True)
def english_interface() -> Iterator[None]:
    yield
    translator.language = SOURCE_LANGUAGE


@pytest.fixture
def prompts(mocker: MockerFixture) -> list[ConfirmPrompt]:
    """Prompts are recorded instead of opened, for a test to answer."""
    opened: list[ConfirmPrompt] = []
    mocker.patch.object(
        ConfirmPrompt, "open", autospec=True, side_effect=opened.append
    )
    return opened


@pytest.fixture
def confirm_prompts(mocker: MockerFixture) -> None:
    """Every prompt is confirmed as soon as it opens."""
    mocker.patch.object(
        ConfirmPrompt,
        "open",
        autospec=True,
        side_effect=lambda prompt: prompt.dispatch("on_confirm"),
    )


class Typist(FocusBehavior, Widget):
    pass


@pytest.fixture
def typist() -> Iterator[Typist]:
    """A widget that can hold the keyboard. It lets go of it, and of its
    parent, afterwards: the keyboard is shared by every test."""
    widget = Typist()
    yield widget
    widget.focus = False
    if widget.parent is not None:
        widget.parent.remove_widget(widget)
