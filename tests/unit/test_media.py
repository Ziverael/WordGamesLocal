import pytest

from word_games import media as _media
from word_games.clip import Clip
from word_games.picture import Picture, encode_picture


pytestmark = pytest.mark.atomic


@pytest.mark.parametrize("size", range(5))
def test_measured_size_is_what_the_game_file_holds(size):
    # given
    picture = Picture("a" * 64 + ".jpg", bytes(size))

    # when
    measured = _media.measure_media(_media.Media(pictures=(picture,)))

    # then
    assert measured == len(encode_picture(picture))


def test_pictures_and_sounds_are_both_measured():
    # given
    media = _media.Media(
        pictures=(Picture("a" * 64 + ".jpg", bytes(3)),),
        sounds=(Clip("b" * 64 + ".wav", bytes(6)),),
    )

    # when
    measured = _media.measure_media(media)

    # then
    assert measured == 12
