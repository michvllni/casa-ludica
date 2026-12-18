"""Reads the barcode in a photo of a game box, on the server, so it works in every phone browser."""

from typing import BinaryIO

import zxingcpp
from PIL import Image

from casa_ludica.bgdb import valid_ean
from casa_ludica.covers import DAMAGED, MAX_PIXELS

# Large enough for a barcode that fills a tenth of a phone photo, small enough to read quickly
READ_SIDE = 2400
FORMATS = (zxingcpp.BarcodeFormat.EAN13, zxingcpp.BarcodeFormat.UPCA)


class ScanError(Exception):
    """The upload isn't a photo that can be opened."""


def read_barcode(upload: BinaryIO) -> str | None:
    """The first EAN-13 or UPC-A with a correct check digit, as 13 digits; None if there is none."""
    try:
        with Image.open(upload, formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > MAX_PIXELS:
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
