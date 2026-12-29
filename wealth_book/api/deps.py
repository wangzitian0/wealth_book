"""The login check of a route, and what a request may hold."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Query
from pydantic import StringConstraints

from wealth_book.platform.auth import current_user

CurrentUser = Annotated[UUID, Depends(current_user)]
# The database holds no zero byte in a text, and its offsets are 64 bits.
Text = Annotated[str, StringConstraints(pattern=r"^[^\x00]*$")]
# What a person calls a thing of theirs.
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\x00]*$")]
Offset = Annotated[int, Query(ge=0, le=2**63 - 1)]
