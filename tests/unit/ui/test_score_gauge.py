import pytest

from word_games.ui import score_gauge as _score_gauge


pytestmark = pytest.mark.atomic


@pytest.mark.parametrize(
    ("share", "expected"),
    [
        pytest.param(0, (0.0, 0.2, 1.0), id="empty"),
        pytest.param(0.5, (0.5, 0.6, 1.0), id="half"),
        pytest.param(1, (1.0, 1.0, 1.0), id="full"),
    ],
)
def test_blend_colors_moves_from_start_to_end(share, expected):
    # when
    colour = _score_gauge.blend_colors((0, 0.2, 1), (1, 1, 1), share)

    # then
    assert colour == pytest.approx(expected)


@pytest.mark.parametrize(
    ("level", "expected"),
    [
        pytest.param(0.0, [0.0] * 5, id="empty"),
        pytest.param(0.4, [0.4] * 5, id="part"),
        pytest.param(1.0, [1.0] * 5, id="full"),
    ],
)
def test_surface_is_flat_once_settled(level, expected):
    # when
    surface = _score_gauge.trace_surface(
        level, _score_gauge.FILL_SECONDS, samples=5
    )

    # then
    assert surface == pytest.approx(expected)


@pytest.mark.parametrize("level", [0.0, 0.02, 0.5, 0.98, 1.0])
@pytest.mark.parametrize("elapsed", [0.0, 0.3, 1.0])
def test_waving_surface_stays_inside_the_flask(level, elapsed):
    # when
    surface = _score_gauge.trace_surface(level, elapsed, samples=48)

    # then
    assert (min(surface) >= 0, max(surface) <= 1) == (True, True)


def test_surface_waves_while_pouring():
    # when
    surface = _score_gauge.trace_surface(0.5, 0.2, samples=48)

    # then
    assert max(surface) - min(surface) > 0.01
