"""What a person types a thing is worth on a day: property, a loan, a pension, restricted stock.

A typed value is its own record. It holds from its day until a newer one of the same thing: its kind and its name.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import Numeric, String, UniqueConstraint, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.money import Currency
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, owned, session


class Liquidity(StrEnum):
    LIQUID = "liquid"
    RESTRICTED = "restricted"  # it is the person's and cannot be had yet
    ILLIQUID = "illiquid"
    LIABILITY = "liability"  # what is owed


class Basis(StrEnum):
    """What the person worked the value out from."""

    MARKET_APPRAISAL = "market_appraisal"
    BROKER_STATEMENT = "broker_statement"
    EMPLOYER_GRANT_DOCUMENT = "employer_grant_document"
    BANK_STATEMENT = "bank_statement"
    GOVERNMENT_STATEMENT = "government_statement"
    INSURER_STATEMENT = "insurer_statement"
    SELF_ESTIMATE = "self_estimate"


class Kind(StrEnum):
    PROPERTY_VALUE = "property_value"  # a home of one's own
    LET_PROPERTY_VALUE = "let_property_value"
    MORTGAGE_BALANCE = "mortgage_balance"
    CPF_BALANCE = "cpf_balance"
    RETIREMENT_ACCOUNT = "retirement_account"
    SOCIAL_SECURITY_PERSONAL_ACCOUNT = "social_security_personal_account"
    LONG_TERM_BENEFIT_ASSET = "long_term_benefit_asset"
    LONG_TERM_SAVINGS = "long_term_savings"
    INSURANCE_CASH_VALUE = "insurance_cash_value"
    ESOP = "esop"
    RSU = "rsu"
    STOCK_OPTIONS = "stock_options"
    TAX_REFUND = "tax_refund"
    TAX_PAYABLE = "tax_payable"
    OTHER_ASSET = "other_asset"
    OTHER_LIABILITY = "other_liability"


@dataclass(frozen=True)
class KindOf:
    label: str
    liquidity: Liquidity
    asset_class: str  # where the allocation counts it


def _restricted(label: str, asset_class: str = "retirement_and_benefit_assets") -> KindOf:
    return KindOf(label, Liquidity.RESTRICTED, asset_class)


def _owed(label: str, asset_class: str = "liability") -> KindOf:
    return KindOf(label, Liquidity.LIABILITY, asset_class)


KINDS: dict[Kind, KindOf] = {
    Kind.PROPERTY_VALUE: KindOf("Property", Liquidity.ILLIQUID, "real_estate"),
    Kind.LET_PROPERTY_VALUE: KindOf("Let property", Liquidity.ILLIQUID, "real_estate"),
    Kind.MORTGAGE_BALANCE: _owed("Mortgage balance", "real_estate"),
    Kind.CPF_BALANCE: _restricted("CPF balance"),
    Kind.RETIREMENT_ACCOUNT: _restricted("Retirement account"),
    Kind.SOCIAL_SECURITY_PERSONAL_ACCOUNT: _restricted("Social security personal account"),
    Kind.LONG_TERM_BENEFIT_ASSET: _restricted("Long-term benefit"),
    Kind.LONG_TERM_SAVINGS: _restricted("Long-term savings"),
    Kind.INSURANCE_CASH_VALUE: _restricted("Insurance cash value"),
    Kind.ESOP: _restricted("ESOP", "restricted_comp"),
    Kind.RSU: _restricted("Restricted stock units", "restricted_comp"),
    Kind.STOCK_OPTIONS: _restricted("Stock options", "restricted_comp"),
    Kind.TAX_REFUND: KindOf("Tax refund", Liquidity.LIQUID, "cash"),
    Kind.TAX_PAYABLE: _owed("Tax payable"),
    Kind.OTHER_ASSET: KindOf("Other asset", Liquidity.ILLIQUID, "other"),  # a thing, as a car
    Kind.OTHER_LIABILITY: _owed("Other liability"),
}


class ValuationRow(IdMixin, OwnedMixin, Base):
    __tablename__ = "valuations"
    __table_args__ = (UniqueConstraint("user_id", "kind", "name", "day"),)

    kind: Mapped[str]
    name: Mapped[str]
    day: Mapped[date]
    currency: Mapped[str] = mapped_column(String(3))
    value: Mapped[Decimal] = mapped_column(Numeric(19, 4))  # zero: the thing is gone
    basis: Mapped[str | None]
    note: Mapped[str | None]
    source: Mapped[str | None] = mapped_column(String(120))  # what says the value, and where in it
    evidence_sha256: Mapped[str | None] = mapped_column(String(64))  # of the document that says it


@dataclass(frozen=True)
class Valuation:
    id: UUID
    kind: Kind
    name: str
    day: date
    currency: str
    value: Decimal
    basis: Basis | None
    note: str | None
    source: str | None
    evidence_sha256: str | None


async def put_valuation(
    user_id: UUID,
    kind: Kind,
    name: str,
    day: date,
    currency: str,
    value: Decimal,
    basis: Basis | None,
    note: str | None,
    source: str | None = None,
    evidence_sha256: str | None = None,
) -> None:
    """Keep what a person types. The same thing on the same day is corrected by typing it again. A name is the same
    in capitals or not, and the last spelling names the thing."""
    currency = Currency(currency).code
    said = {"currency": currency, "value": value, "basis": basis, "note": note, "source": source or None}
    said["evidence_sha256"] = None if evidence_sha256 is None else evidence_sha256.lower()
    thing = (ValuationRow.user_id == user_id, ValuationRow.kind == kind)
    async with session() as db:
        await db.execute(
            update(ValuationRow).where(*thing, func.lower(ValuationRow.name) == func.lower(name)).values(name=name)
        )
        await db.execute(
            insert(ValuationRow)
            .values(id=uuid4(), user_id=user_id, kind=kind, name=name, day=day, **said)
            .on_conflict_do_update(index_elements=["user_id", "kind", "name", "day"], set_=said)
        )


async def set_let(user_id: UUID, name: str, let: bool) -> int:
    """Say that a property is let, or lived in: its typed values are of that kind then. How many were not yet."""
    into, other = Kind.LET_PROPERTY_VALUE, Kind.PROPERTY_VALUE
    if not let:
        into, other = other, into
    query = select(ValuationRow).where(
        ValuationRow.user_id == user_id, ValuationRow.kind == other, func.lower(ValuationRow.name) == func.lower(name)
    )
    async with session() as db:
        found = list(await db.scalars(query.order_by(ValuationRow.day)))
    for row in found:
        said = (row.currency, row.value, None if row.basis is None else Basis(row.basis), row.note)
        await put_valuation(user_id, into, row.name, row.day, *said, row.source, row.evidence_sha256)
        await delete_valuation(user_id, row.id)
    return len(found)


async def delete_valuation(user_id: UUID, valuation_id: UUID) -> None:
    async with session() as db:
        await db.delete(await owned(db, ValuationRow, valuation_id, user_id))


async def stated_valuations(db: AsyncSession, user_id: UUID) -> list[Valuation]:
    """Every value that the user typed, day by day."""
    query = select(ValuationRow).where(ValuationRow.user_id == user_id)
    return [
        Valuation(
            row.id,
            Kind(row.kind),
            row.name,
            row.day,
            row.currency,
            row.value,
            None if row.basis is None else Basis(row.basis),
            row.note,
            row.source,
            row.evidence_sha256,
        )
        for row in await db.scalars(query.order_by(ValuationRow.day, ValuationRow.kind, ValuationRow.name))
    ]


def latest_valuations(stated: Sequence[Valuation], day: date) -> list[Valuation]:
    """The newest value of each thing up to the end of a day."""
    of_thing = {(of.kind, of.name): of for of in sorted(stated, key=lambda of: of.day) if of.day <= day}
    return list(of_thing.values())
