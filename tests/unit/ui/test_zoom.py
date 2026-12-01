from unittest.mock import Mock

import pytest
from pytest_mock import MockerFixture

from word_games.ui import cell_grid as _cell_grid
from word_games.ui import widgets as _widgets
from word_games.ui.crossword_play.board import CrosswordBoard


pytestmark = pytest.mark.atomic


@pytest.fixture
def board(freeform_puzzle) -> CrosswordBoard:
    return CrosswordBoard(puzzle=freeform_puzzle)


@pytest.mark.parametrize(
    ("steps", "expected"),
    [
        pytest.param(2, 1.2, id="in"),
        pytest.param(-3, 0.7, id="out"),
        pytest.param(50, _cell_grid.MAX_ZOOM, id="capped-in"),
        pytest.param(-50, _cell_grid.MIN_ZOOM, id="capped-out"),
    ],
)
def test_zoom_by_stays_within_limits(board, steps, expected):
    # when
    board.zoom_by(steps)

    # then
    assert board.zoom == pytest.approx(expected)


def test_zooming_resizes_the_grid(board):
    # given
    unzoomed = tuple(board.size)

    # when
    board.zoom = 1.5

    # then
    assert tuple(board.size) == pytest.approx(
        (unzoomed[0] * 1.5, unzoomed[1] * 1.5)
    )


@pytest.mark.parametrize(
    ("key", "modifiers", "expected"),
    [
        pytest.param("=", ["ctrl"], 1.1, id="ctrl-plus"),
        pytest.param("-", ["ctrl"], 0.9, id="ctrl-minus"),
        pytest.param("-", [], 1.0, id="minus-without-ctrl"),
    ],
)
def test_ctrl_plus_and_minus_zoom(board, key, modifiers, expected):
    # when
    board.keyboard_on_key_down(None, (0, key), key, modifiers)

    # then
    assert board.zoom == pytest.approx(expected)


def test_ctrl_zero_resets_the_zoom(board):
    # given
    board.zoom = 1.7

    # when
    board.keyboard_on_key_down(None, (48, "0"), "0", ["ctrl"])

    # then
    assert board.zoom == 1.0


@pytest.mark.parametrize(
    ("ctrl", "button", "expected"),
    [
        pytest.param(True, "scrolldown", [1], id="ctrl-wheel-away-zooms-in"),
        pytest.param(True, "scrollup", [-1], id="ctrl-wheel-back-zooms-out"),
        pytest.param(False, "scrolldown", [], id="plain-wheel-scrolls"),
    ],
)
def test_ctrl_wheel_asks_to_zoom(mocker: MockerFixture, ctrl, button, expected):
    # given
    mocker.patch.object(_widgets, "is_ctrl_held", return_value=ctrl)
    view = _widgets.FramedScrollView(size=(100, 100))
    zoomed: list[int] = []
    view.bind(on_zoom=lambda _view, steps: zoomed.append(steps))
    touch = Mock(button=button, pos=(50, 50), profile=["button"])

    # when
    view.on_scroll_start(touch, check_children=False)

    # then
    assert zoomed == expected
