"""
Reads the text of the barcodes in a PDF or an image.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from paperless_qr_code_parser.config import get_dpi
from paperless_qr_code_parser.config import get_max_pages

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from PIL import Image

logger = logging.getLogger("paperless.barcode_fields")


def _read(image: Image.Image) -> list[str]:
    import zxingcpp

    return [x.text for x in zxingcpp.read_barcodes(image) if x.text]


def _pdf_pages(path: Path, max_pages: int) -> Iterator[list[str]]:
    from pdf2image import convert_from_path
    from pikepdf import Pdf

    with Pdf.open(path) as pdf:
        pages = len(pdf.pages)
    for number in range(1, (min(pages, max_pages) if max_pages else pages) + 1):
        images = convert_from_path(
            path,
            dpi=get_dpi(),
            first_page=number,
            last_page=number,
        )
        yield _read(images[0])


def _image_frames(path: Path, max_pages: int) -> Iterator[list[str]]:
    from PIL import Image
    from PIL import ImageSequence

    with Image.open(path) as image:
        for index, frame in enumerate(ImageSequence.Iterator(image)):
            if max_pages and index >= max_pages:
                break
            # Other modes such as palette or CMYK are not read reliably
            yield _read(frame.convert("RGB"))


def iter_barcode_texts(path: Path, mime_type: str) -> Iterator[str]:
    """
    The text of each barcode in the file, page by page, so callers can stop
    reading once they have what they need
    """
    from documents.utils import maybe_override_pixel_limit

    maybe_override_pixel_limit()
    pages = (
        _pdf_pages(path, get_max_pages())
        if mime_type == "application/pdf"
        else _image_frames(path, get_max_pages())
    )
    for texts in pages:
        yield from texts
