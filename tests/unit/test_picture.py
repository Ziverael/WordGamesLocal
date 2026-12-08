from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from word_games import picture as _picture
from word_games.error import InvalidPictureError


pytestmark = pytest.mark.atomic


def encode(image: Image.Image, image_format: str, **options: object) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format=image_format, **options)
    return buffer.getvalue()


def read_size(data: bytes) -> tuple[int, int]:
    with Image.open(BytesIO(data)) as image:
        return image.size


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        pytest.param((4000, 3000), (1024, 768), id="lying-photo"),
        pytest.param((3000, 4000), (768, 1024), id="standing-photo"),
        pytest.param((300, 200), (300, 200), id="small-kept"),
    ],
)
def test_large_pictures_are_shrunk(tmp_path, size, expected):
    # given
    path = tmp_path / "photo.jpg"
    path.write_bytes(encode(Image.new("RGB", size, "red"), "JPEG"))

    # when
    picture = _picture.compress_picture(path)

    # then
    assert read_size(picture.data) == expected


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        pytest.param("RGB", ".jpg", id="opaque"),
        pytest.param("RGBA", ".png", id="transparent"),
    ],
)
def test_only_transparency_keeps_a_png(tmp_path, mode, expected):
    # given
    path = tmp_path / "drawing.png"
    path.write_bytes(encode(Image.new(mode, (40, 30)), "PNG"))

    # when
    picture = _picture.compress_picture(path)

    # then
    assert Path(picture.name).suffix == expected


def test_camera_data_is_applied_and_dropped(tmp_path):
    # given
    exif = Image.Exif()
    exif[0x0112] = 6
    exif[0x010F] = "Secret camera"
    path = tmp_path / "photo.jpg"
    path.write_bytes(encode(Image.new("RGB", (40, 30)), "JPEG", exif=exif))

    # when
    picture = _picture.compress_picture(path)

    # then
    assert (read_size(picture.data), b"Secret camera" in picture.data) == (
        (30, 40),
        False,
    )


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(b"not a picture", id="text"),
        pytest.param(
            encode(Image.new("RGB", (9, 9)), "GIF"), id="other-format"
        ),
        pytest.param(encode(Image.new("RGB", (99, 99)), "PNG")[:60], id="cut"),
    ],
)
def test_other_files_are_refused(tmp_path, data):
    # given
    path = tmp_path / "photo.png"
    path.write_bytes(data)

    # when
    with pytest.raises(InvalidPictureError) as error:
        _picture.compress_picture(path)

    # then
    assert error.match("not a PNG or JPG")


def test_decoded_picture_fits_its_card():
    # given
    data = encode(Image.new("RGB", (800, 400), "red"), "JPEG")

    # when
    pixels = _picture.decode_picture(data, max_side=100)

    # then
    assert (pixels.width, pixels.height, len(pixels.rgba)) == (100, 50, 20_000)


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(encode(Image.new("L", (9000, 9000)), "PNG"), id="huge"),
        pytest.param(b"junk", id="junk"),
    ],
)
def test_imported_picture_is_checked_before_it_is_unpacked(data):
    # when / then
    with pytest.raises(InvalidPictureError):
        _picture.decode_picture(data, max_side=100)


@pytest.mark.parametrize("size", range(5))
def test_measured_size_is_what_the_game_file_holds(size):
    # given
    picture = _picture.Picture("a" * 64 + ".jpg", bytes(size))

    # when
    measured = _picture.measure_pictures([picture])

    # then
    assert measured == len(_picture.encode_picture(picture))


@pytest.mark.parametrize(
    "encoded",
    [
        pytest.param("", id="missing"),
        pytest.param("not base64!", id="not-base64"),
        pytest.param("TVqQAAMAAAAEAAAA", id="windows-program"),
    ],
)
def test_text_that_is_not_a_picture_is_refused(encoded):
    # when
    with pytest.raises(InvalidPictureError) as error:
        _picture.unpack_picture(encoded, max_side=100)

    # then
    assert error.match("cannot be read")
