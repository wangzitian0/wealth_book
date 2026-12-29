"""The login check of a route."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends

from wealth_book.platform.auth import current_user

CurrentUser = Annotated[UUID, Depends(current_user)]
