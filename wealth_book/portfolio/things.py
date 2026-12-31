"""The things that are no security but are had by the unit: the kinds of them that a person added, and how many units
each movement of one bought or sold.

The books hold the money of a thing on its account. The units of a movement are kept beside them, by the entry that it
is, so no row and no entry is changed. A sale takes out of the account what the units that it sold had cost, at the
mean cost of all that were held, and the rest of its money is a realized gain (`with_thing_gains`).
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from uuid import UUID, uuid5

from sqlalchemy import Numeric, String, UniqueConstraint, select
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book import book, ledger
from wealth_book.money import to_money
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, TimeMixin, owned, session
from wealth_book.platform.errors import Conflict, Invalid


class AssetKindRow(IdMixin, OwnedMixin, TimeMixin, Base):
    __tablename__ = "asset_kinds"
    __table_args__ = (UniqueConstraint("user_id", "name"),)

    name: Mapped[str]
    unit: Mapped[str]  # what one of them is called
    price_source: Mapped[str] = mapped_column(String(12))  # where the person looks for what one is worth


class ThingUnitsRow(IdMixin, OwnedMixin, Base):
    __tablename__ = "thing_units"
    __table_args__ = (UniqueConstraint("user_id", "entry_id"),)

    entry_id: Mapped[UUID]  # of the typed entry that bought or sold them
    units: Mapped[Decimal] = mapped_column(Numeric(23, 6))


@dataclass(frozen=True)
class AssetKind:
    """A kind of thing of the person's own."""

    id: UUID
    name: str
    unit: str
    price_source: str


def _kind(of: AssetKindRow) -> AssetKind:
    return AssetKind(of.id, of.name, of.unit, of.price_source)


async def own_kinds(user_id: UUID) -> list[AssetKind]:
    """In the order that they were added."""
    query = select(AssetKindRow).where(AssetKindRow.user_id == user_id)
    async with session() as db:
        return [_kind(of) for of in await db.scalars(query.order_by(AssetKindRow.created_at, AssetKindRow.id))]


async def add_kind(user_id: UUID, name: str, unit: str, price_source: str) -> AssetKind:
    name, unit = " ".join(name.split()), " ".join(unit.split())
    if not name or not unit:
        raise Invalid("A kind has a name, and one of it is called something")
    if name.casefold() in {of.name.casefold() for of in await own_kinds(user_id)}:
        raise Conflict(f"There is a kind {name} already")
    row = AssetKindRow(user_id=user_id, name=name, unit=unit, price_source=price_source)
    async with session() as db:
        db.add(row)
        await db.flush()
        return _kind(row)


async def remove_kind(user_id: UUID, kind_id: UUID) -> None:
    """One that no thing is of. A thing names its kind by the id, as what the person said it is."""
    in_use = str(kind_id) in (await book.asset_kinds(user_id)).values()
    async with session() as db:
        row = await owned(db, AssetKindRow, kind_id, user_id)
        if in_use:
            raise Conflict(f"Things of the kind {row.name} are kept: they go first")
        await db.delete(row)


async def keep_units(user_id: UUID, entry_id: UUID, units: Decimal) -> None:
    async with session() as db:
        db.add(ThingUnitsRow(user_id=user_id, entry_id=entry_id, units=units))


async def thing_units(user_id: UUID) -> dict[UUID, Decimal]:
    """By entry: the units that it bought or sold."""
    query = select(ThingUnitsRow.entry_id, ThingUnitsRow.units).where(ThingUnitsRow.user_id == user_id)
    async with session() as db:
        return dict((await db.execute(query)).tuples().all())


@dataclass(frozen=True)
class ThingSale:
    """What the sale of units of a thing gained: its gain account, and above zero what it brought over its cost."""

    account_id: UUID
    gain: Decimal


def with_thing_gains(
    user_id: UUID,
    accounts: Mapping[UUID, ledger.Account],
    entries: Sequence[ledger.Entry],
    units: Mapping[UUID, Decimal],
) -> tuple[dict[UUID, ledger.Account], list[ledger.Entry], dict[UUID, ThingSale]]:
    """The accounts and entries with each sale of units split into the cost of what was sold and its gain.

    `entries` in the order of their days. Of a day the purchases come before the sales. A thing of which a movement
    keeps no units has no cost by the unit: its sales take their money out of the account as they are."""
    accounts, entries = dict(accounts), list(entries)
    moves: defaultdict[tuple[UUID, str], list[tuple[int, ledger.Line]]] = defaultdict(list)
    things = {line.account_id for entry in entries if entry.id in units for line in entry.lines}
    things = {
        key for key in things if accounts[key].type is ledger.AccountType.ASSET and accounts[key].nature in _THINGS
    }
    for at, entry in enumerate(entries):
        for line in entry.lines:
            if line.account_id in things:
                moves[line.account_id, line.currency].append((at, line))
    sold: dict[UUID, ThingSale] = {}
    for of_one in moves.values():
        if any(entries[at].id not in units for at, _ in of_one):
            continue
        held = cost = Decimal(0)
        of_one.sort(key=lambda of: (entries[of[0]].day, of[1].direction is ledger.Direction.CREDIT))
        for at, line in of_one:
            entry = entries[at]
            count = units[entry.id]
            if line.direction is ledger.Direction.DEBIT:
                held, cost = held + count, cost + line.amount
                continue
            taken = cost if count >= held else to_money(cost * count / held)
            held, cost = max(Decimal(0), held - count), cost - taken
            gain = line.amount - taken
            if not gain:
                continue
            key = uuid5(user_id, f"realized {line.currency}")
            name = "Income - Realized Capital Gains"
            accounts[key] = ledger.Account(key, ledger.AccountType.INCOME, None, name, line.currency, True)
            way = ledger.Direction.CREDIT if gain > 0 else ledger.Direction.DEBIT
            income = ledger.Line(key, way, abs(gain), line.currency, line.rate, book.Category.INVESTMENT_INCOME.value)
            lines = [replace(line, amount=taken) if each is line else each for each in entry.lines]
            entries[at] = replace(entry, lines=(*lines, income))
            sold[entry.id] = ThingSale(key, gain)
    return accounts, entries, sold


_THINGS = (
    ledger.Nature.PROPERTY,
    ledger.Nature.INVESTMENT_PROPERTY,
    ledger.Nature.RECEIVABLE,
    ledger.Nature.OTHER_ASSET,
)
