"""Pictures on cards: compressed when a teacher adds one, checked again
when a student opens a game.

A teacher may pick any PNG or JPG. It is turned upright, shrunk to
`MAX_SIDE`, twice what a card ever shows, and compressed again, which also drops what a camera stores beside
the picture, such as the place it was taken. A picture with transparency
stays a PNG; any other becomes a JPG, which is far smaller for photos.

A student's picture comes from an imported file. Only PNG and JPG are
decoded, and its size is read from the header before any pixel is, so a
small file that unpacks to gigabytes is refused.

In a game file a picture is Base64 text, a third longer than the picture.
"""

import hashlib
from base64 import b64decode, b64encode
from collections.abc import Iterable
from io import BytesIO
from math import ceil
from pathlib import Path
from typing import Annotated, Final, NamedTuple

from PIL import Image, ImageOps
from pydantic import Field

from word_games.error import InvalidPictureError
from word_games.i18n import gettext as _


MAX_SIDE: Final[int] = 1024
PICTURE_SUFFIXES: Final[tuple[str, ...]] = (".png", ".jpg", ".jpeg")
_FORMATS: Final[tuple[str, ...]] = ("PNG", "JPEG")
_JPG_QUALITY: Final[int] = 85
_MAX_SOURCE_BYTES: Final[int] = 100 * 1024 * 1024
_MAX_SOURCE_PIXELS: Final[int] = 100_000_000
# More than a picture of MAX_SIDE takes even when nothing compresses.
_MAX_ENCODED_LENGTH: Final[int] = 8 * 1024 * 1024
_PICTURE_NAME_PATTERN: Final[str] = r"^[0-9a-f]{64}\.(png|jpg)$"

type PictureName = Annotated[str, Field(pattern=_PICTURE_NAME_PATTERN)]
type EncodedPicture = Annotated[str, Field(max_length=_MAX_ENCODED_LENGTH)]


class Picture(NamedTuple):
    """Named after its content, so the same picture has the same name."""

    name: PictureName
    data: bytes


class PixelData(NamedTuple):
    width: int
    height: int
    rgba: bytes


def encode_picture(picture: Picture) -> EncodedPicture:
    return b64encode(picture.data).decode()


def measure_pictures(pictures: Iterable[Picture]) -> int:
    """The bytes they take in a game file: nearly all of a large one."""
    bytes_group_size = 3
    characters_per_group = 4
    return sum(
        characters_per_group * ceil(len(picture.data) / bytes_group_size)
        for picture in pictures
    )


def restore_picture(name: PictureName, encoded: EncodedPicture) -> Picture:
    try:
        return Picture(name, b64decode(encoded, validate=True))
    except ValueError as error:
        raise InvalidPictureError(_describe_unreadable()) from error


def unpack_picture(encoded: EncodedPicture, max_side: int) -> PixelData:
    return decode_picture(restore_picture("", encoded).data, max_side)


def compress_picture(path: Path) -> Picture:
    if path.stat().st_size > _MAX_SOURCE_BYTES:
        raise InvalidPictureError(_describe_too_large(path.name))
    data = path.read_bytes()
    try:
        with Image.open(BytesIO(data), formats=_FORMATS) as source:
            if source.width * source.height > _MAX_SOURCE_PIXELS:
                raise InvalidPictureError(_describe_too_large(path.name))
            upright = ImageOps.exif_transpose(source)
            upright.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
            return _encode(upright)
    except (
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
    ) as error:
        msg = _("{file} is not a PNG or JPG picture.").format(file=path.name)
        raise InvalidPictureError(msg) from error


def decode_picture(data: bytes, max_side: int) -> PixelData:
    """Shrunk to `max_side`: a card is small, and fifty large pictures
    would fill a graphics card's memory."""
    try:
        with Image.open(BytesIO(data), formats=_FORMATS) as source:
            if max(source.size) > MAX_SIDE:
                msg = _("A picture in this game is too large.")
                raise InvalidPictureError(msg)
            source.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            pixels = source.convert("RGBA")
    except (
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
    ) as error:
        raise InvalidPictureError(_describe_unreadable()) from error
    return PixelData(pixels.width, pixels.height, pixels.tobytes())


def _describe_too_large(file_name: str) -> str:
    return _("{file} is too large for a card.").format(file=file_name)


def _describe_unreadable() -> str:
    return _("A picture in this game cannot be read.")


def _encode(image: Image.Image) -> Picture:
    buffer = BytesIO()
    if image.has_transparency_data:
        suffix = "png"
        _drop_metadata(image.convert("RGBA")).save(
            buffer, format="PNG", optimize=True
        )
    else:
        suffix = "jpg"
        _drop_metadata(image.convert("RGB")).save(
            buffer, format="JPEG", quality=_JPG_QUALITY, optimize=True
        )
    data = buffer.getvalue()
    return Picture(f"{hashlib.sha256(data).hexdigest()}.{suffix}", data)


def _drop_metadata(image: Image.Image) -> Image.Image:
    bare = Image.new(image.mode, image.size)
    bare.paste(image)
    return bare
