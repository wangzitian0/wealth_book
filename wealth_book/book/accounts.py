"""Which own account each file is of. All files of the user are read together.

A file that prints the number of its account says it itself. For the others the history says it: a file that opens
with what another one closes with, or that lists the same rows on the days that both cover, goes on with that account,
and one that shows another balance on the same days is of another account. One more file can change what is known of
the earlier ones, so the answer is worked out again from all of them.

One number may keep several balances apart under names of their own, as a time deposit beside the demand money: each is
an account. The name says which of them a file shows. A new name that goes on from where a balance stops is taken to be
that balance, and is asked about.
"""

import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from uuid import UUID

from wealth_book.extraction.table import name_key

# What a bank may round away between a balance and the rows.
_TOLERANCE = Decimal("0.001")

# Words of a legal form in the name of an institution.
_LEGAL_WORDS = frozenset(
    "ltd limited inc incorporated plc llc llp pte pty pvt bhd berhad co corp corporation company na ag sa nv".split()
)


@dataclass(frozen=True)
class Printed:
    """The two balances of one file for one account and currency, printed or worked back from the running balances.

    An amount that is owed is below zero.
    """

    start: date
    end: date
    opening: Decimal
    closing: Decimal


@dataclass(frozen=True)
class Listing:
    """What one file shows of one account in one currency."""

    reading_account_id: UUID
    currency: str
    file_id: UUID
    order: int  # the place of the file in the order of upload
    number: str | None  # the last four of the account number
    institution: str | None
    card: bool
    rows: tuple[tuple[date, Decimal], ...]  # day and amount, above zero when money came in
    printed: Printed | None
    closes: bool = False  # made of a person's "closed": it ends the balance, and no file prints it
    currency_said: bool = True  # False: the file names no currency, so the base currency stands in
    holds: bool = False  # the file lists securities that the account holds
    beside: UUID | None = None  # a person said: this file is of the account that this other one is of
    receipt: bool = False  # a photo of one payment, which names no account
    said_account: UUID | None = None  # a person said: this file is of this account, which they made
    name: str = ""  # of the balance, where the file names it apart from others of the number
    total: Decimal | None = None  # that the file prints over the whole number, in `total_currency`
    total_currency: str | None = None
    export: bool = False  # a CSV export, which may list one balance of a number and leave the others out


# What a person said of the name that a file gives a balance: "same", it is the one that it goes on from, "apart", it is
# one of its own, or nothing.
Filed = Callable[[Listing], str | None]


def _nothing_said(listing: Listing) -> str | None:
    return None


def _only_lists(listings: Iterable["Listing"]) -> bool:
    """Whether these files only list what is held, and show no money."""
    return all(of.holds and not of.rows and not of.printed for of in listings)


@dataclass
class OwnAccount:
    key: str
    holder: str  # the account whatever its currency: a list names all that the account holds
    listings: list[Listing] = field(default_factory=list)
    how: str = "number"  # how its files are known to be of it: by the number, by history, or not for sure
    confirmed: bool = True
    guessed: set[UUID] = field(default_factory=set)  # files that name no bank and are here for want of another one
    said: UUID | None = None  # the account that a person made, where they said that its files are of it
    also: list[str] = field(default_factory=list)  # the numbers of the accounts that a person merged into it
    # By the reading of an account and its currency: how a file that names the balance is known to be of this one.
    basis: dict[tuple[UUID, str], str] = field(default_factory=dict)

    @property
    def number(self) -> str | None:
        return next((of.number for of in self.listings if of.number), None)

    @property
    def institution(self) -> str | None:
        return next((of.institution for of in self.listings if of.institution), None)

    @property
    def card(self) -> bool:
        return any(of.card for of in self.listings)

    @property
    def securities_only(self) -> bool:
        return _only_lists(self.listings)

    @property
    def currency(self) -> str:
        return self.listings[0].currency

    @property
    def receipts(self) -> bool:
        """Whether it holds nothing but receipts that no statement lists and of which nobody said which account paid."""
        return self.said is None and all(of.receipt for of in self.listings)


_Keys = Counter[tuple[date, Decimal]]


def _net(keys: _Keys) -> Decimal:
    return sum((amount * count for (_, amount), count in keys.items()), Decimal(0))


def _agree(one: Decimal, other: Decimal | int) -> bool:
    return abs(one - other) <= _TOLERANCE


def _is_whole(listing: Listing) -> bool:
    printed = listing.printed
    return (
        printed is not None
        and _agree(printed.opening + _net(Counter(listing.rows)), printed.closing)
        and all(printed.start <= on <= printed.end for on, _ in listing.rows)
    )


def _rows_on_days_of_both(one: Listing, other: Listing) -> tuple[_Keys, _Keys]:
    start = max(one.printed.start, other.printed.start)
    end = min(one.printed.end, other.printed.end)
    of_one, of_other = (Counter(row for row in of.rows if start <= row[0] <= end) for of in (one, other))
    return of_one, of_other


def _shared_events(first: Listing, second: Listing) -> _Keys | None:
    """How many events of each day and amount both files list. `None`: they do not show one history.

    The later file may go on in the middle of its first day, and either may have been saved in the middle of its
    last day. On every other day that both cover they list the same rows.
    """
    early, late = sorted((first, second), key=lambda of: (of.printed.start, of.printed.end, of.order))
    if late.printed.start > early.printed.end:
        return Counter()
    if not (_is_whole(early) and _is_whole(late)):
        return None
    of_early, of_late = _rows_on_days_of_both(early, late)
    both = of_early & of_late
    before = early.printed.opening + _net(Counter(row for row in early.rows if row[0] < late.printed.start))
    opening = late.printed.opening
    if _agree(opening, early.printed.closing) and not (both and _agree(opening, before)):
        # It goes on where the earlier one stops, so an equal row on that day is another event.
        return Counter() if all(on >= early.printed.end for on, _ in late.rows) else None
    # What only the earlier one lists came before the later one begins, or after that one was saved.
    only_early = of_early - both
    came_before = Counter({key: count for key, count in only_early.items() if key[0] == late.printed.start})
    if not _agree(opening, before + _net(came_before)):
        if not _agree(opening, before):
            return None
        came_before = Counter()
    ends_first = {day for day, _ in only_early - came_before}
    ends_last = {day for day, _ in of_late - both}
    if ends_first - {late.printed.end} or ends_last - {early.printed.end} or ends_first & ends_last:
        return None
    return both


def _goes_on(one: Listing, other: Listing) -> bool:
    """Whether both are certainly of one account. Two empty accounts prove nothing by both holding 0.00."""
    if one.printed is None or other.printed is None:
        return False
    early, late = sorted((one, other), key=lambda of: (of.printed.start, of.printed.end))
    if late.printed.start > early.printed.end:
        ends_where_it_begins = _agree(early.printed.closing, late.printed.opening)
        return _is_whole(early) and _is_whole(late) and ends_where_it_begins and not _agree(late.printed.opening, 0)
    shared = _shared_events(early, late)
    return shared is not None and (bool(shared) or not _agree(late.printed.opening, 0))


def _continues(group: Sequence[Listing], account: "OwnAccount") -> bool:
    """Whether the files go on where an earlier one of the account stops."""
    return any(
        _goes_on(one, other) and _place_in_time(other) < _place_in_time(one)
        for one in group
        for other in account.listings
    )


def _is_another(one: Listing, other: Listing) -> bool:
    """Whether they cannot be of one account: they cover the same days, and most of what they show there differs."""
    if one.printed is None or other.printed is None:
        return False
    apart = one.printed.start > other.printed.end or other.printed.start > one.printed.end
    if apart or not (_is_whole(one) and _is_whole(other)) or _shared_events(one, other) is not None:
        return False
    # One account whose files differ in a row, or in which date they print, still has most amounts on both.
    of_one, of_other = (Counter(amount for _, amount in rows.elements()) for rows in _rows_on_days_of_both(one, other))
    return (of_one & of_other).total() * 2 < max(1, min(of_one.total(), of_other.total()))


def bank_of(text: str | None) -> str:
    """A name without what one statement of a bank prints and another leaves out: punctuation and the legal form."""
    name = unicodedata.normalize("NFKC", text or "").casefold().replace(".", "")
    words = [word for word in re.split(r"[\W_]+", name) if word and word not in _LEGAL_WORDS]
    return " ".join(words).removesuffix("股份有限公司").removesuffix("有限公司").strip()


def names(text: str, institution: str) -> bool:
    """Whether a text names the institution of this `bank_of` name."""
    return re.search(rf"(?<![a-z0-9]){re.escape(institution)}(?![a-z0-9])", bank_of(text)) is not None


def _bank(listing: Listing) -> str:
    """The institution that the file names."""
    return bank_of(listing.institution)


def _same_bank(some: Sequence[Listing], account: OwnAccount) -> bool:
    """Whether the institutions that the files name allow them to be one account. A file may name none."""
    own = {_bank(of) for of in some} - {""}
    their = {_bank(of) for of in account.listings} - {""}
    return not own or not their or bool(own & their)


def _may_guess(some: Sequence[Listing], account: OwnAccount) -> bool:
    """Whether files that nothing shows to be of an account may still be put into it for want of another one.

    Where both name the bank, they may. Else no balance that they print may take the place of one that it prints: the
    two have to be of some of the same days, or one of them prints none.
    """
    if any(map(_bank, some)) and any(map(_bank, account.listings)):
        return True
    own = [of.printed for of in some if of.printed]
    their = [of.printed for of in account.listings if of.printed]
    return not own or not their or any(a.start <= b.end and b.start <= a.end for a in own for b in their)


def _any(test, some: Iterable[Listing], others: Iterable[Listing]) -> bool:
    return any(test(one, other) for one in some for other in others)


def _joined(listings: Sequence[Listing]) -> list[list[Listing]]:
    """The files that certainly are of one account, however many files lie between them."""
    groups: list[list[Listing]] = []
    for listing in listings:
        near = [
            group
            for group in groups
            if _any(_goes_on, [listing], group) and _same_bank([listing], OwnAccount("", "", list(group)))
        ]
        groups = [group for group in groups if group not in near] + [[listing, *(of for group in near for of in group)]]
    return groups


def _place_in_time(listing: Listing) -> tuple:
    printed = listing.printed
    if printed is None:
        return (1, listing.order)
    return (0, printed.start, printed.end, printed.opening, printed.closing, listing.order)


@dataclass
class _Balance:
    """One balance of a number, with the names that the files give it."""

    key: str  # the first name of it, which tells it from the other balances of the number; "" for none
    names: set[str]
    listings: list[Listing]
    how: dict[tuple[UUID, str], str]


def _by_name(files: Sequence[Listing], filed: Filed) -> list[_Balance]:
    """Which balance of one number each of these files shows, in the order of their days.

    "name": the name says it. "only": nothing else could be it. "continues": a new name, and it goes on from where a
    balance stops that the same file does not show. "new": a balance that no file showed before. "opens": the same, but
    it starts with money that no balance here ends with. "same" and "apart": what a person said of a new name.
    """
    listed: defaultdict[UUID, set[str]] = defaultdict(set)
    answers: dict[str, str] = {}  # said on any statement of the name, so an earlier one that comes later keeps it
    for of in files:
        listed[of.file_id].add(name_key(of.name))
        if answer := filed(of):
            answers[name_key(of.name)] = answer
    balances: list[_Balance] = []
    for listing in files:
        key = name_key(listing.name)
        said = answers.get(key) if key else None
        own = next((of for of in balances if key in of.names), None)
        how = "name"
        if own is None:
            elsewhere = [of for of in balances if not of.names & listed[listing.file_id]]
            before = [of for of in elsewhere if any(_goes_on(one, listing) for one in of.listings)]
            if said != "apart" and len(before) == 1:
                own = before[0]
                how = "continues" if key and own.names - {""} else "only"
            elif not key and len(balances) == 1:
                own, how = balances[0], "only"
            else:
                own = _Balance(key, set(), [], {})
                nothing = listing.printed is None or not listing.printed.opening
                first = all(one.file_id == listing.file_id for of in balances for one in of.listings)
                how = "new" if first or nothing or not key else "opens"  # no name: nothing to ask about
                balances.append(own)
        if said and how in ("continues", "opens", "new"):
            how = said
        own.names.add(key)
        own.listings.append(listing)
        own.how[(listing.reading_account_id, listing.currency)] = how
    return balances


def _numbered(listings: Sequence[Listing], filed: Filed) -> list[OwnAccount]:
    """One account for each number, currency and kind that files print, apart where two institutions use it.

    Two names are still of one institution when a file of the one goes on where a file of the other ends: a bank may
    be printed short on one statement and in full on the next.
    """
    of_number: dict[tuple, list[Listing]] = defaultdict(list)
    for listing in listings:
        of_number[(listing.number, listing.currency, listing.card)].append(listing)
    accounts = []
    for (number, currency, card), members in of_number.items():
        banks = {_bank(of) for of in members} - {""}
        of_bank: dict[str, list[Listing]] = defaultdict(list)
        for listing in members:  # a file that names no institution is of the only one that uses the number
            of_bank[_bank(listing) or (min(banks) if len(banks) == 1 else "")].append(listing)
        joined: list[tuple[str, list[Listing]]] = []
        for bank, of in sorted(of_bank.items()):
            near = [group for group in joined if _any(_goes_on, of, group[1])]
            names = min([bank, *(name for name, _ in near)])
            files = sorted([*of, *(one for _, group in near for one in group)], key=_place_in_time)
            joined = [group for group in joined if group not in near] + [(names, files)]
        for bank, files in joined:
            holder, key = f"{bank}:{number}", f"{bank}:{number}:{currency}:{card}"
            if not any(of.name for of in files):
                accounts.append(OwnAccount(key, holder, files))
                continue
            for balance in _by_name(files, filed):
                of_name = f"{key}:{balance.key}" if balance.key else key
                accounts.append(OwnAccount(of_name, holder, balance.listings, basis=balance.how))
    return accounts


def _new(group: list[Listing], sure: bool) -> OwnAccount:
    first = min(group, key=lambda of: of.order)
    named = any(_bank(of) for of in group)
    key = f"unnumbered:{first.file_id}:{first.reading_account_id}:{first.currency}"
    return OwnAccount(key, key, group, how="history" if sure else "unsure", confirmed=sure and named)


def _of_said(listings: Sequence[Listing]) -> list[OwnAccount]:
    """The files that a person said are of an account that they made, whatever their numbers and balances say."""
    found: dict[UUID, OwnAccount] = {}
    for listing in listings:
        key = f"said:{listing.said_account}"
        found.setdefault(listing.said_account, OwnAccount(key, key, how="said", said=listing.said_account))
        found[listing.said_account].listings.append(listing)
    return list(found.values())


def _as_told(accounts: list[OwnAccount]) -> list[OwnAccount]:
    """Put each file where a person said it belongs, whatever its own number or balances say."""
    beside = {of.file_id: of.beside for account in accounts for of in account.listings if of.beside}
    home = {
        (of.file_id, account.currency, name_key(of.name)): account for account in accounts for of in account.listings
    }
    any_of = {(file_id, currency): account for (file_id, currency, _), account in home.items()}
    for account in accounts:
        for listing in list(account.listings):
            end, seen = listing.file_id, set()
            while end in beside and end not in seen:  # the other file may have been told of a third one
                seen.add(end)
                end = beside[end]
            # None: that file is gone, or has no such currency.
            of_name = home.get((end, listing.currency, name_key(listing.name)))
            target = of_name or any_of.get((end, listing.currency))
            if target is not None and target is not account and listing not in target.listings:
                account.listings.remove(listing)
                target.listings.append(listing)
    return [account for account in accounts if account.listings]


def _of_receipts(receipts: Sequence[Listing]) -> list[OwnAccount]:
    """A receipt names no account: it is in `Receipts` of its currency, to confirm, unless a person says which account
    paid or a statement lists its payment (`resolution.events_of`)."""
    apart: dict[str, OwnAccount] = {}
    for receipt in receipts:
        key = f"receipts:{receipt.currency}"
        apart.setdefault(receipt.currency, OwnAccount(key, key, how="unsure", confirmed=False)).listings.append(receipt)
    return list(apart.values())


def own_accounts(listings: Iterable[Listing], filed: Filed = _nothing_said) -> list[OwnAccount]:
    """Sort the files by account. The order in which they came does not matter."""
    listings = sorted(listings, key=_place_in_time)
    said = _of_said([of for of in listings if of.said_account])
    listings = [of for of in listings if not of.said_account]
    receipts = [of for of in listings if of.receipt]
    listings = [of for of in listings if not of.receipt]
    # A later file can go on where one of an account that a person named stops. Receipts alone name no file's account.
    accounts = [of for of in said if not all(each.receipt for each in of.listings)]
    accounts += _numbered([of for of in listings if of.number], filed)
    kinds: dict[tuple[str, bool], list[Listing]] = defaultdict(list)
    for listing in listings:
        if not listing.number:
            kinds[(listing.currency, listing.card)].append(listing)
    for (currency, card), of_kind in kinds.items():
        known = [account for account in accounts if (account.currency, account.card) == (currency, card)]
        left = []
        for group in _joined(of_kind):
            going_on = [a for a in known if _same_bank(group, a) and _any(_goes_on, group, a.listings)]
            if going_on:
                # Where there are several, the money is still counted once: in the one that the files go on from, and
                # the person is asked.
                home = max(going_on, key=lambda a: _continues(group, a))
                home.listings += group
                if len(going_on) > 1:
                    home.guessed |= {of.file_id for of in group}
            else:
                left.append(group)
        for group in sorted(left, key=lambda group: min(map(_place_in_time, group))):
            # An account that no file shows money on is one of securities: it takes no file of money by guess.
            possible = [
                a
                for a in known
                if (_only_lists(group) or not a.securities_only)
                and _same_bank(group, a)
                and not _any(_is_another, group, a.listings)
            ]
            unnamed = {of.file_id for of in group if not _bank(of)}
            if len(possible) == 1 and _may_guess(group, possible[0]):
                possible[0].listings += group
                possible[0].guessed |= unnamed
                continue
            made = _new(group, sure=not possible)
            accounts.append(made)
            if not possible:  # an account that nothing says more of does not draw later files to itself
                made.guessed |= unnamed
                known.append(made)
    of_receipts_alone = [of for of in said if of not in accounts]
    # What a person said holds for a receipt too.
    accounts = _as_told([*accounts, *of_receipts_alone, *_of_receipts(receipts)])
    for account in accounts:
        # A receipt that names no currency leaves no doubt about the account that lists its payment.
        account.confirmed |= any(of.beside for of in account.listings)  # a person said which account it is
        account.confirmed &= all(of.currency_said or of.receipt for of in account.listings)
        account.confirmed &= not {"continues", "opens"} & set(account.basis.values())  # which balance it is, is asked
    return accounts
