"""Render every statement of the invented household, and check what was rendered.

``load_ledger`` refuses books that no household could have. Each PDF is then rasterised, and every
page must carry the marker of its statement and page number.
"""

from __future__ import annotations

import sys
from io import BytesIO
from pathlib import Path

import pypdfium2

from common.testing.household_ledger import PDF, load_ledger, render_statement
from common.testing.household_pdf import document, read_marker, render


def _markers(data: bytes) -> list[tuple[int, int] | None]:
    found = []
    for page in pypdfium2.PdfDocument(data):
        image = BytesIO()
        page.render().to_pil().save(image, "PNG")
        found.append(read_marker(image.getvalue()))
    return found


def main(out: Path) -> None:
    ledger = load_ledger()
    if not ledger.statements:
        raise SystemExit("the ledger has no statement: nothing was rendered")
    out.mkdir(parents=True, exist_ok=True)
    pages = 0
    for statement in ledger.statements:
        if statement.format == PDF:
            printed = document(ledger, statement)
            data = render(printed)
            expected = [(printed.index, page.number) for page in printed.pages]
            if (read := _markers(data)) != expected:
                raise SystemExit(f"{statement.filename}: page markers are {read}, not {expected}")
            pages += len(read)
        else:
            data = render_statement(ledger, statement)
        (out / statement.filename).write_bytes(data)
    print(f"{len(ledger.statements)} statements in {out}; {pages} PDF pages, every marker read back")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
