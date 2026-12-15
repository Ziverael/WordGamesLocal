import pytest

from word_games.ui import colour as _colour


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
    colour = _colour.blend_colors((0, 0.2, 1), (1, 1, 1), share)

    # then
    assert colour == pytest.approx(expected)
