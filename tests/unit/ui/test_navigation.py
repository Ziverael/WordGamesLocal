from unittest.mock import Mock

import pytest
from kivy.uix.screenmanager import NoTransition, Screen
from pytest_mock import MockerFixture

from word_games.ui import navigation as _navigation


pytestmark = pytest.mark.atomic


@pytest.fixture
def navigator() -> _navigation.Navigator:
    navigator = _navigation.Navigator(
        main_menu_screen="home", transition=NoTransition()
    )
    for name in ("home", "types", "editor"):
        navigator.add_widget(Screen(name=name))
    navigator.add_widget(UnsavedScreen(name="unsaved"))
    return navigator


class UnsavedScreen(Screen):
    unsaved: str | None = "Changes are not saved."

    def describe_unsaved_work(self) -> str | None:
        return self.unsaved


@pytest.fixture
def stop_app(mocker: MockerFixture) -> Mock:
    app = mocker.patch.object(_navigation.App, "get_running_app")
    return app.return_value.stop


def test_first_screen_is_shown_initially(navigator):
    # then
    assert navigator.current == "home"


def test_go_back_returns_through_every_visited_screen(navigator):
    # given
    navigator.show("types")
    navigator.show("editor")

    # when
    navigator.go_back()
    first_step = navigator.current
    navigator.go_back()
    second_step = navigator.current

    # then
    assert (first_step, second_step) == ("types", "home")


def test_go_back_on_first_screen_stays_there(navigator):
    # when
    navigator.go_back()

    # then
    assert navigator.current == "home"


def test_leaving_unsaved_work_asks_first(navigator, prompts):
    # given
    navigator.show("unsaved")

    # when
    navigator.go_back()

    # then
    assert (navigator.current, prompts[0].message) == (
        "unsaved",
        "Changes are not saved. Leave anyway?",
    )


def test_confirmed_leave_goes_back(navigator, prompts):
    # given
    navigator.show("unsaved")
    navigator.go_back()

    # when
    prompts[0].dispatch("on_confirm")

    # then
    assert navigator.current == "home"


def test_screen_without_unsaved_work_leaves_at_once(navigator, prompts):
    # given
    navigator.show("unsaved")
    navigator.current_screen.unsaved = None

    # when
    navigator.go_back()

    # then
    assert (navigator.current, prompts) == ("home", [])


@pytest.mark.parametrize(
    ("screen", "expected"),
    [
        pytest.param("home", "Quit Word Games?", id="nothing-unsaved"),
        pytest.param(
            "unsaved",
            "Changes are not saved. Quit Word Games anyway?",
            id="unsaved-work",
        ),
    ],
)
def test_quitting_always_asks(navigator, prompts, stop_app, screen, expected):
    # given
    navigator.current = screen

    # when
    navigator.request_quit()

    # then
    assert (prompts[0].message, stop_app.called) == (expected, False)


def test_confirmed_quit_stops_the_app(navigator, prompts, stop_app):
    # given
    navigator.request_quit()

    # when
    prompts[0].dispatch("on_confirm")

    # then
    assert stop_app.call_count == 1


def test_quit_asks_once_at_a_time(navigator, prompts, stop_app):
    # given
    navigator.request_quit()

    # when
    navigator.request_quit()

    # then
    assert len(prompts) == 1


def go_back(navigator: _navigation.Navigator) -> None:
    navigator.go_back()


def go_forward(navigator: _navigation.Navigator) -> None:
    navigator.show("editor")


@pytest.mark.parametrize(
    "leave",
    [
        pytest.param(go_back, id="back"),
        pytest.param(go_forward, id="forward"),
    ],
)
def test_screen_left_behind_gives_up_the_keyboard(navigator, typist, leave):
    # given
    navigator.show("types")
    navigator.get_screen("types").add_widget(typist)
    typist.focus = True

    # when
    leave(navigator)

    # then
    assert typist.focus is False
