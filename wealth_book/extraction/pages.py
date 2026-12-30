"""The pictures of a statement that a model is shown: the pages of a PDF, or the picture that was uploaded; single
pages of a PDF, which a person is shown too; parts of pages, and which pages hold a picture; and the copy of a locked
PDF without its password.

All are made in a process of their own, which runs this file. They can take any time, and only a process can be
stopped in the middle of it. So the file imports nothing else of the app at its top: that process starts at once.
"""

import asyncio
import io
import json
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager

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
_REFUSED = 3  # the exit status of a file that cannot be drawn or opened; what it says is then why
_UNLOCK = "unlock"  # the argument that asks for the copy without the password, not for pictures
_SHOWN = "shown"  # which pages hold a picture
_PARTS = "parts"  # parts of pages, drawn
# A picture of a cheque covers some percent of a page; logos and rules cover less than this.
_PICTURE_SHARE = 0.01
CLOSER = "application/pdf;closer"  # the content type that asks for the pages of a PDF drawn larger, to look again
_CLOSER_BY = 1.5  # how much larger such a page is drawn, and one that a person pointed at
_COUNT = "count"  # how many pages a PDF has
_SOME = "some"  # the pages of a PDF that are named, not all of them
LOCKED = "This PDF is locked with a password."


class _Refused(Exception):
    pass


def _image_areas(page: pypdfium2.PdfPage) -> list[float]:
    boxes = (image.get_bounds() for image in page.get_objects(filter=[pypdfium2.raw.FPDF_PAGEOBJ_IMAGE]))
    return [max(0, right - left) * max(0, top - bottom) for left, bottom, right, top in boxes]


def _is_scan(page: pypdfium2.PdfPage) -> bool:
    width, height = page.get_size()
    if max(width, height) > _LONG_SIDE_OF_A3:
        return False
    return sum(_image_areas(page)) >= _SCAN_SHARE * width * height


def _saved(image: Image.Image, kind: str, **options) -> tuple[str, bytes]:
    out = io.BytesIO()
    image.save(out, kind, **options)
    return f"image/{kind.lower()}", out.getvalue()


def _encoded(image: Image.Image) -> tuple[str, bytes]:
    media_type, data = _saved(image, "PNG")
    return (media_type, data) if len(data) <= _MAX_PNG_BYTES else _saved(image, "JPEG", quality=85)


def _page(page: pypdfium2.PdfPage, closer: float = 1.0) -> tuple[str, bytes]:
    scale = min((_SCAN_SCALE if _is_scan(page) else _SCALE) * closer, _MAX_SIDE / max(page.get_size()))
    return _encoded(page.render(scale=scale).to_pil().convert("RGB"))


def _part(page: pypdfium2.PdfPage, box: list[int], scale: float) -> tuple[str, bytes]:
    """A box of a page: left, top, right and bottom, in thousandths of the page."""
    width, height = page.get_size()
    left, top, right, bottom = (side / 1000 for side in box)
    scale = min(scale, _MAX_SIDE / max((right - left) * width, (bottom - top) * height))
    cut = (left * width, (1 - bottom) * height, (1 - right) * width, top * height)  # off the left, bottom, right, top
    return _encoded(page.render(scale=scale, crop=cut).to_pil().convert("RGB"))


def _shown(content: bytes) -> list[int]:
    """The pages, from 0, that hold a picture that is large enough to be one of a cheque or a slip."""
    with pypdfium2.PdfDocument(content) as document:
        return [
            index
            for index, page in enumerate(document)
            if any(area >= _PICTURE_SHARE * page.get_width() * page.get_height() for area in _image_areas(page))
        ]


def _parts(content: bytes, scale: float, parts: list) -> list[tuple[str, bytes]]:
    with pypdfium2.PdfDocument(content) as document:
        return [_part(document[number], box, scale) for number, box in parts]


def _photo(content: bytes) -> tuple[str, bytes]:
    """The picture as it is seen, without what the camera wrote beside it: a photo says where it was taken."""
    try:
        opened = Image.open(io.BytesIO(content), formats=["PNG", "JPEG"])
        image = ImageOps.exif_transpose(opened)  # turned as the camera says, before that is taken away
        image.info = {key: value for key, value in image.info.items() if key == "transparency"}
        return _saved(image, "PNG") if opened.format == "PNG" else _saved(image, "JPEG", quality=90)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise _Refused("This picture cannot be opened. It may be damaged.") from error


@contextmanager
def _pdf(content: bytes) -> Iterator[pypdfium2.PdfDocument]:
    try:
        with pypdfium2.PdfDocument(content) as document:
            yield document
    except pypdfium2.PdfiumError as error:
        locked = error.err_code == pypdfium2.raw.FPDF_ERR_PASSWORD
        raise _Refused(LOCKED if locked else "This file cannot be opened as a PDF. It may be damaged.") from error


def _draw(content: bytes, content_type: str) -> list[tuple[str, bytes]]:
    if content_type not in ("application/pdf", CLOSER):
        return [_photo(content)]
    with _pdf(content) as document:
        if len(document) > MAX_PAGES:  # said, never cut
            raise _Refused(
                f"This PDF has {len(document)} pages. At most {MAX_PAGES} are read: split it and upload the parts."
            )
        closer = _CLOSER_BY if content_type == CLOSER else 1.0
        return [_page(page, closer) for page in document]


def _some(content: bytes, closer: float, numbers: list[int]) -> list[tuple[str, bytes]]:
    """The pages with these numbers, from 1, as far as the PDF has them."""
    with _pdf(content) as document:
        return [_page(document[number - 1], closer) for number in numbers if number <= len(document)]


def _unlock(content: bytes, password: str) -> bytes:
    try:
        with pypdfium2.PdfDocument(content, password=password) as document:
            out = io.BytesIO()
            document.save(out, flags=pypdfium2.raw.FPDF_REMOVE_SECURITY)
            return out.getvalue()
    except pypdfium2.PdfiumError as error:
        wrong = error.err_code == pypdfium2.raw.FPDF_ERR_PASSWORD
        raise _Refused("That password does not open this file." if wrong else "This PDF cannot be opened.") from error


async def _apart(argument: str, content: bytes) -> bytes:
    """What a process of its own answers about the content."""
    from wealth_book.platform.errors import Invalid

    pipe = asyncio.subprocess.PIPE
    process = await asyncio.create_subprocess_exec(sys.executable, "-I", __file__, argument, stdin=pipe, stdout=pipe)
    try:
        answer, _ = await process.communicate(content)
    finally:
        if process.returncode is None:  # the time of the read is up, or the worker is told to stop
            process.kill()
            await process.wait()
    if process.returncode == _REFUSED:
        raise Invalid(answer.decode())
    if process.returncode:
        raise RuntimeError(f"reading the file apart ended with status {process.returncode}")
    return answer


async def unlocked(content: bytes, password: str) -> bytes:
    """The PDF without its password. The password goes in with the bytes, so that no list of processes shows it."""
    return await _apart(_UNLOCK, json.dumps(password).encode() + b"\n" + content)


def _unpacked(drawn: bytes) -> list[tuple[str, bytes]]:
    """The pictures that the other process wrote, each with its type."""
    # One line that says the type and the length of each picture, then the pictures.
    head, _, data = drawn.partition(b"\n")
    pictures, at = [], 0
    for media_type, length in json.loads(head):
        pictures.append((media_type, data[at : at + length]))
        at += length
    return pictures


def _for_model(pictures: list[tuple[str, bytes]]) -> list:
    """What the other process drew, as parts of a call to a model."""
    from wealth_book import llm

    return [llm.image_part(data, kind) for kind, data in pictures]


async def pictures_of(content: bytes, content_type: str, closer: Sequence[int] = ()) -> list:
    """One picture for each page, as parts of a call to a model. `closer`: the pages of a PDF to draw larger."""
    drawn = _unpacked(await _apart(content_type, content))
    if content_type == "application/pdf" and (numbers := sorted({of for of in closer if of <= len(drawn)})):
        for number, picture in zip(numbers, await page_pictures(content, numbers, _CLOSER_BY), strict=True):
            drawn[number - 1] = picture
    return _for_model(drawn)


async def pages_with_a_picture(content: bytes) -> list[int]:
    """The pages of a PDF, from 0, that hold a picture. It costs no call to a model."""
    return json.loads(await _apart(_SHOWN, content))


async def parts_of(content: bytes, scale: float, parts: list[tuple[int, tuple[int, int, int, int]]]) -> list:
    """Each (page, box) of a PDF, drawn at this many pixels for one point, as parts of a call to a model."""
    return _for_model(_unpacked(await _apart(_PARTS, json.dumps([scale, parts]).encode() + b"\n" + content)))


async def page_count(content: bytes) -> int:
    return int(await _apart(_COUNT, content))


async def page_pictures(content: bytes, numbers: Sequence[int], closer: float = 1.0) -> list[tuple[str, bytes]]:
    """These pages of a PDF, from 1, each as its type and its bytes. `closer`: drawn so much larger than to read."""
    asked = json.dumps([closer, list(numbers)]).encode()
    return _unpacked(await _apart(_SOME, asked + b"\n" + content))


async def photo_picture(content: bytes, content_type: str) -> tuple[str, bytes]:
    """An uploaded picture as it is seen."""
    return _unpacked(await _apart(content_type, content))[0]


def _packed(pictures: list[tuple[str, bytes]]) -> bytes:
    head = json.dumps([(media_type, len(data)) for media_type, data in pictures])
    return b"\n".join([head.encode(), b"".join(data for _, data in pictures)])


def _main(argument: str, content: bytes) -> bytes:
    if argument == _UNLOCK:
        password, _, content = content.partition(b"\n")
        return _unlock(content, json.loads(password))
    if argument == _SHOWN:
        return json.dumps(_shown(content)).encode()
    if argument == _PARTS:
        asked, _, content = content.partition(b"\n")
        return _packed(_parts(content, *json.loads(asked)))
    if argument == _COUNT:
        with _pdf(content) as document:
            return str(len(document)).encode()
    if argument == _SOME:
        asked, _, content = content.partition(b"\n")
        return _packed(_some(content, *json.loads(asked)))
    return _packed(_draw(content, argument))


if __name__ == "__main__":
    try:
        answer = _main(sys.argv[1], sys.stdin.buffer.read())
    except _Refused as refused:
        sys.stdout.buffer.write(str(refused).encode())
        sys.exit(_REFUSED)
    sys.stdout.buffer.write(answer)
