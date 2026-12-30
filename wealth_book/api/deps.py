"""The login check of a route, and what a request may hold."""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Query
from pydantic import StringConstraints

from wealth_book import reporting
from wealth_book.platform.auth import current_user
from wealth_book.platform.errors import Invalid

CurrentUser = Annotated[UUID, Depends(current_user)]
# The database holds no zero byte in a text, and its offsets are 64 bits.
Text = Annotated[str, StringConstraints(pattern=r"^[^\x00]*$")]
# What a person calls a thing of theirs.
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\x00]*$")]
Offset = Annotated[int, Query(ge=0, le=2**63 - 1)]


def period(start_date: date | None, end_date: date | None) -> tuple[date, date]:
    """The days that a report of a period is of. A period that starts after it ends is none."""
    start, end = reporting.period_of(start_date, end_date)
    if start > end:
        raise Invalid("The period starts after it ends")
    return start, end
