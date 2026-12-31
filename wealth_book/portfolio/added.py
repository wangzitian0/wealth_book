"""When each trade was typed."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select

from wealth_book.platform.database import session
from wealth_book.portfolio.trades import TradeRow


async def trade_times(user_id: UUID) -> dict[UUID, datetime]:
    query = select(TradeRow.id, TradeRow.created_at).where(TradeRow.user_id == user_id)
    async with session() as db:
        return dict((await db.execute(query)).tuples().all())
