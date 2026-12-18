"""Box photos: checked, turned upright, scaled down and stored without metadata."""

import secrets
import struct
from pathlib import Path
from typing import BinaryIO

from PIL import Image, UnidentifiedImageError

MAX_SIDE = 1000
MAX_PIXELS = 60_000_000  # phones take up to 50 megapixels; more would need too much memory

ORIENTATION = 0x0112  # EXIF tag: how the camera was held
TURNS = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}
# What Pillow raises for damaged files, depending on the format
DAMAGED = (
    UnidentifiedImageError,
    Image.DecompressionBombError,
    OSError,
    ValueError,
    SyntaxError,
    struct.error,
)


class CoverError(Exception):
    pass


def save_cover(upload: BinaryIO, directory: Path) -> str:
    """Store an uploaded photo and return its new file name."""
    try:
        with Image.open(upload, formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > MAX_PIXELS:
                raise CoverError("Image is too large")
            image.draft("RGB", (MAX_SIDE * 2, MAX_SIDE * 2))  # lets JPEG decode in a smaller size
            turn = TURNS.get(_orientation(image))
            upright = image.convert("RGBA")
            upright.thumbnail((MAX_SIDE, MAX_SIDE))
            if turn is not None:
                upright = upright.transpose(turn)
            # A new image has no metadata, such as the place where the photo was taken
            clean = Image.new("RGB", upright.size, "white")
            clean.paste(upright, mask=upright.getchannel("A"))
    except DAMAGED as error:
        raise CoverError("Not a usable image") from error
    name = f"{secrets.token_hex(16)}.jpg"
    clean.save(directory / name, "JPEG", quality=85, optimize=True)
    return name


def _orientation(image: Image.Image) -> int | None:
    try:
        return image.getexif().get(ORIENTATION)
    except DAMAGED:  # broken metadata doesn't make the picture unusable
        return None


def delete_cover(name: str | None, directory: Path) -> None:
    if name:
        (directory / name).unlink(missing_ok=True)
