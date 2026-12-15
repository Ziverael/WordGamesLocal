import pytest

from word_games.ui import widgets as _widgets


pytestmark = pytest.mark.atomic


@pytest.mark.parametrize(
    ("marker", "expected"),
    [
        pytest.param("", (False, False), id="no-marker-no-room"),
        pytest.param("A.", (True, True), id="marker-makes-room"),
    ],
)
def test_marker_makes_room_inside_the_field(marker, expected):
    # given
    field = _widgets.TextField(multiline=False)

    # when
    field.marker = marker

    # then
    room = field.padding[0] - _widgets.dp(10)
    assert (field.marker_texture is not None, room > 0) == expected


def test_search_field_keeps_room_for_its_glass_when_resized():
    # given
    field = _widgets.SearchField()

    # when
    field.height = 44

    # then
    assert field.padding[0] == _widgets.dp(40)
