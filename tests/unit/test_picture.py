from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageCms
from PIL.PngImagePlugin import PngInfo

from word_games import picture as _picture
from word_games.error import InvalidPictureError


pytestmark = pytest.mark.atomic

CAMERA_MAKER_TAG = 0x010F
GPS_TAG = 0x8825
JPG_HEADER_FIELDS = {"jfif", "jfif_version", "jfif_unit", "jfif_density"}


def encode(image: Image.Image, image_format: str, **options: object) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format=image_format, **options)
    return buffer.getvalue()


def build_camera_data() -> Image.Exif:
    exif = Image.Exif()
    exif[CAMERA_MAKER_TAG] = "Secret camera"
    exif[GPS_TAG] = {
        1: "N",
        2: (52.0, 13.0, 47.0),
        3: "E",
        4: (21.0, 0.0, 42.0),
    }
    return exif


def build_text_notes() -> PngInfo:
    notes = PngInfo()
    notes.add_text("Author", "Secret author")
    notes.add_itxt("XML:com.adobe.xmp", "<x>Secret place</x>")
    return notes


def build_colour_profile() -> bytes:
    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def list_metadata(data: bytes) -> set[str]:
    """What a reader of the file finds beside the picture itself."""
    with Image.open(BytesIO(data)) as image:
        image.load()
        found = {str(key) for key in image.info} - JPG_HEADER_FIELDS
        return found | ({"exif"} if image.getexif() else set())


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


METADATA_CASES = [
    pytest.param(
        "RGB", "JPEG", {"exif": build_camera_data()}, "exif", id="jpg-camera"
    ),
    pytest.param(
        "RGB", "JPEG", {"comment": b"Secret"}, "comment", id="jpg-comment"
    ),
    pytest.param("RGB", "JPEG", {"xmp": b"<x>Secret</x>"}, "xmp", id="jpg-xmp"),
    pytest.param(
        "RGB",
        "JPEG",
        {"icc_profile": build_colour_profile()},
        "icc_profile",
        id="jpg-colour-profile",
    ),
    pytest.param(
        "RGBA", "PNG", {"exif": build_camera_data()}, "exif", id="png-camera"
    ),
    pytest.param(
        "RGBA", "PNG", {"pnginfo": build_text_notes()}, "Author", id="png-text"
    ),
    pytest.param(
        "RGBA", "PNG", {"pnginfo": build_text_notes()}, "xmp", id="png-xmp"
    ),
    pytest.param(
        "RGBA",
        "PNG",
        {"icc_profile": build_colour_profile()},
        "icc_profile",
        id="png-colour-profile",
    ),
]


@pytest.mark.parametrize(
    ("mode", "image_format", "options", "kind"), METADATA_CASES
)
def test_bare_picture_carries_no_metadata(mode, image_format, options, kind):
    # given
    data = encode(Image.new(mode, (40, 30)), image_format, **options)
    source = Image.open(BytesIO(data))
    source.load()

    # when
    bare = _picture._drop_metadata(source)

    # then
    assert (kind in list_metadata(data), bare.info, dict(bare.getexif())) == (
        True,
        {},
        {},
    )


@pytest.mark.parametrize(
    ("mode", "image_format", "options", "kind"), METADATA_CASES
)
def test_compressed_file_holds_no_metadata(
    tmp_path, mode, image_format, options, kind
):
    # given
    data = encode(Image.new(mode, (40, 30)), image_format, **options)
    path = tmp_path / "photo.png"
    path.write_bytes(data)

    # when
    picture = _picture.compress_picture(path)

    # then
    assert (kind in list_metadata(data), list_metadata(picture.data)) == (
        True,
        set(),
    )


@pytest.mark.parametrize(
    ("mode", "colours"),
    [
        pytest.param("RGB", [(255, 0, 0), (0, 0, 255)], id="opaque"),
        pytest.param(
            "RGBA", [(255, 0, 0, 0), (0, 0, 255, 128)], id="see-through"
        ),
    ],
)
def test_bare_picture_keeps_every_pixel(mode, colours):
    # given
    source = Image.new(mode, (2, 1))
    source.putdata(colours)

    # when
    bare = _picture._drop_metadata(source)

    # then
    assert (bare.mode, bare.size, bare.tobytes()) == (
        mode,
        (2, 1),
        source.tobytes(),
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
