"""Pictures of barcodes that look a bit like phone photos: tilted, blurred, saved as JPEG."""

import io

import zxingcpp
from PIL import Image, ImageFilter, ImageOps


def barcode_photo(code, size=(3000, 2200), kind="JPEG"):
    barcode = zxingcpp.create_barcode(code, zxingcpp.BarcodeFormat.EAN13).to_image(scale=4)
    view = memoryview(barcode)
    label = Image.frombytes("L", (view.shape[1], view.shape[0]), view.tobytes())
    label = ImageOps.expand(label, 40, "white").rotate(12, expand=True, fillcolor=255)
    photo = Image.new("L", size, 190)
    photo.paste(label.resize((label.width * 2, label.height * 2)), (size[0] // 4, size[1] // 4))
    photo = photo.filter(ImageFilter.GaussianBlur(2)).convert("RGB")
    data = io.BytesIO()
    photo.save(data, kind, quality=70)
    return data.getvalue()


def plain_photo():
    data = io.BytesIO()
    Image.new("RGB", (800, 600), "teal").save(data, "JPEG")
    return data.getvalue()
