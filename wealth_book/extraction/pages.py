"""The pictures of a statement that a model is shown: the pages of a PDF, or the picture that was uploaded."""

import io

import pypdfium2
import pypdfium2.raw

from wealth_book import llm
from wealth_book.platform.errors import Invalid

MAX_PAGES = 30
_SCALE = 1.6
# A scan is a picture of paper: drawn too small, its small print loses digits.
_SCAN_SCALE = 2.5
_SCAN_SHARE = 0.5  # of the page is covered by pictures
_LONG_SIDE_OF_A3 = 1191  # points; a larger page is a photo at one point a pixel, with pixels enough
_MAX_SIDE = 3000  # pixels
_MAX_PNG_BYTES = 1_500_000


def _is_scan(page: pypdfium2.PdfPage) -> bool:
    width, height = page.get_size()
    if max(width, height) > _LONG_SIDE_OF_A3:
        return False
    boxes = (image.get_bounds() for image in page.get_objects(filter=[pypdfium2.raw.FPDF_PAGEOBJ_IMAGE]))
    covered = sum(max(0, right - left) * max(0, top - bottom) for left, bottom, right, top in boxes)
    return covered >= _SCAN_SHARE * width * height


def _picture(page: pypdfium2.PdfPage) -> llm.Part:
    scale = min(_SCAN_SCALE if _is_scan(page) else _SCALE, _MAX_SIDE / max(page.get_size()))
    image = page.render(scale=scale).to_pil().convert("RGB")
    out = io.BytesIO()
    image.save(out, "PNG")
    if out.tell() <= _MAX_PNG_BYTES:
        return llm.image_part(out.getvalue(), "image/png")
    out = io.BytesIO()
    image.save(out, "JPEG", quality=85)
    return llm.image_part(out.getvalue(), "image/jpeg")


def _draw(content: bytes) -> list[llm.Part]:
    with pypdfium2.PdfDocument(content) as document:
        if len(document) > MAX_PAGES:  # said, never cut
            raise Invalid(
                f"This PDF has {len(document)} pages. At most {MAX_PAGES} are read: split it and upload the parts."
            )
        return [_picture(page) for page in document]


def pictures_of(content: bytes, content_type: str) -> list[llm.Part]:
    """One picture for each page. PDFium takes one thread at a time: a worker reads one file in each process."""
    if content_type != "application/pdf":
        return [llm.image_part(content, content_type)]
    try:
        return _draw(content)
    except pypdfium2.PdfiumError as error:
        raise Invalid("This file cannot be opened as a PDF. It may be damaged or locked with a password.") from error
