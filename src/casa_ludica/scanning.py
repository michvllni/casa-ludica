"""Reads the barcode in a photo of a game box, on the server, so it works in every phone browser."""

import threading
from typing import BinaryIO

import zxingcpp
from PIL import Image

from casa_ludica.bgdb import valid_ean
from casa_ludica.covers import DAMAGED, MAX_PIXELS

# Large enough for a barcode that fills a tenth of a phone photo, small enough to read quickly
READ_SIDE = 2400
FORMATS = (zxingcpp.BarcodeFormat.EAN13, zxingcpp.BarcodeFormat.UPCA)
# PNG and WebP can't be decoded in a smaller size like JPEG; a tiny file can unpack to a huge
# picture, so they get a lower limit. Camera photos are JPEG.
MAX_LOSSLESS_PIXELS = 25_000_000
# One photo at a time, so a few large ones at once can't use up the container's memory
_ONE_AT_A_TIME = threading.Semaphore(1)


class ScanError(Exception):
    """The upload isn't a photo that can be opened."""


def read_barcode(upload: BinaryIO) -> str | None:
    """The first EAN-13 or UPC-A with a correct check digit, as 13 digits; None if there is none."""
    with _ONE_AT_A_TIME:
        return _read(upload)


def _read(upload: BinaryIO) -> str | None:
    try:
        with Image.open(upload, formats=("JPEG", "PNG", "WEBP")) as image:
            limit = MAX_PIXELS if image.format == "JPEG" else MAX_LOSSLESS_PIXELS
            if image.width * image.height > limit:
                raise ScanError("Image is too large")
            image.draft("L", (READ_SIDE, READ_SIDE))  # lets JPEG decode in a smaller size
            gray = image.convert("L")
    except DAMAGED as error:
        raise ScanError("Not a usable image") from error
    gray.thumbnail((READ_SIDE, READ_SIDE))
    # The reader also turns the picture and tries smaller sizes by itself
    for found in zxingcpp.read_barcodes(gray, formats=FORMATS):
        if code := valid_ean(found.text):
            return code
    return None
