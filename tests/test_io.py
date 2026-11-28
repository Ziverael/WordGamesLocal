import pytest

from word_games import io_ as _io


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        pytest.param("Unit 3: food", "Unit 3 food", id="punctuation"),
        pytest.param("Żywność i napoje", "Żywność i napoje", id="polish"),
        pytest.param("../../etc/passwd", "etcpasswd", id="path-traversal"),
        pytest.param("???", "assignment", id="nothing-left"),
        pytest.param("Con", "Con assignment", id="windows-device-name"),
    ],
)
def test_titles_become_safe_file_names(title, expected):
    # when
    name = _io.to_file_name(title)

    # then
    assert name == expected
