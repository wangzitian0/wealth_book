"""The pictures of a statement that a model is shown: the pages of a PDF, or the picture that was uploaded.

They are drawn in a process of their own, which runs this file. Drawing can take any time, and only a process can be
stopped in the middle of it. So the file imports nothing else of the app at its top: that process starts at once.
"""

import asyncio
import io
import json
import sys

import pypdfium2
import pypdfium2.raw
from PIL import Image, ImageOps

MAX_PAGES = 30
_SCALE = 1.6
# A scan is a picture of paper: drawn too small, its small print loses digits.
_SCAN_SCALE = 2.5
_SCAN_SHARE = 0.5  # of the page is covered by pictures
_LONG_SIDE_OF_A3 = 1191  # points; a larger page is a photo at one point a pixel, with pixels enough
_MAX_SIDE = 3000  # pixels
_MAX_PNG_BYTES = 1_500_000
_REFUSED = 3  # the exit status of a file that cannot be drawn; what it says is then why


class _Refused(Exception):
    pass


def _is_scan(page: pypdfium2.PdfPage) -> bool:
    width, height = page.get_size()
    if max(width, height) > _LONG_SIDE_OF_A3:
        return False
    boxes = (image.get_bounds() for image in page.get_objects(filter=[pypdfium2.raw.FPDF_PAGEOBJ_IMAGE]))
    covered = sum(max(0, right - left) * max(0, top - bottom) for left, bottom, right, top in boxes)
    return covered >= _SCAN_SHARE * width * height


def _saved(image: Image.Image, kind: str, **options) -> tuple[str, bytes]:
    out = io.BytesIO()
    image.save(out, kind, **options)
    return f"image/{kind.lower()}", out.getvalue()


def _page(page: pypdfium2.PdfPage) -> tuple[str, bytes]:
    scale = min(_SCAN_SCALE if _is_scan(page) else _SCALE, _MAX_SIDE / max(page.get_size()))
    image = page.render(scale=scale).to_pil().convert("RGB")
    media_type, data = _saved(image, "PNG")
    return (media_type, data) if len(data) <= _MAX_PNG_BYTES else _saved(image, "JPEG", quality=85)


def _photo(content: bytes) -> tuple[str, bytes]:
    """The picture as it is seen, without what the camera wrote beside it: a photo says where it was taken."""
    try:
        opened = Image.open(io.BytesIO(content), formats=["PNG", "JPEG"])
        image = ImageOps.exif_transpose(opened)  # turned as the camera says, before that is taken away
        image.info = {key: value for key, value in image.info.items() if key == "transparency"}
        return _saved(image, "PNG") if opened.format == "PNG" else _saved(image, "JPEG", quality=90)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise _Refused("This picture cannot be opened. It may be damaged.") from error


def _draw(content: bytes, content_type: str) -> list[tuple[str, bytes]]:
    if content_type != "application/pdf":
        return [_photo(content)]
    try:
        with pypdfium2.PdfDocument(content) as document:
            if len(document) > MAX_PAGES:  # said, never cut
                raise _Refused(
                    f"This PDF has {len(document)} pages. At most {MAX_PAGES} are read: split it and upload the parts."
                )
            return [_page(page) for page in document]
    except pypdfium2.PdfiumError as error:
        raise _Refused("This file cannot be opened as a PDF. It may be damaged or locked with a password.") from error


async def pictures_of(content: bytes, content_type: str) -> list:
    """One picture for each page, as parts of a call to a model."""
    from wealth_book import llm
    from wealth_book.platform.errors import Invalid

    pipe = asyncio.subprocess.PIPE
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-I", __file__, content_type, stdin=pipe, stdout=pipe
    )
    try:
        drawn, _ = await process.communicate(content)
    finally:
        if process.returncode is None:  # the time of the read is up, or the worker is told to stop
            process.kill()
            await process.wait()
    if process.returncode == _REFUSED:
        raise Invalid(drawn.decode())
    if process.returncode:
        raise RuntimeError(f"drawing the pages ended with status {process.returncode}")
    # One line that says the type and the length of each picture, then the pictures.
    head, _, data = drawn.partition(b"\n")
    pictures, at = [], 0
    for media_type, length in json.loads(head):
        pictures.append(llm.image_part(data[at : at + length], media_type))
        at += length
    return pictures


if __name__ == "__main__":
    try:
        pictures = _draw(sys.stdin.buffer.read(), sys.argv[1])
    except _Refused as refused:
        sys.stdout.buffer.write(str(refused).encode())
        sys.exit(_REFUSED)
    head = json.dumps([(media_type, len(data)) for media_type, data in pictures])
    sys.stdout.buffer.write(b"\n".join([head.encode(), b"".join(data for _, data in pictures)]))
