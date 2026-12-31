"""The reading of a statement, looked at again where its printed balances do not prove it. Three passes at most:

1. The pages are read (`statement`).
2. When the ends do not prove the rows, a call that reads no row reads the printed balances apart. Then the pages that
   a failed check points at are shown again, drawn larger, with what was found wrong.
3. What still does not add up is shown all of its pages once more, where that is another question than before.

No number is changed to make a check pass: a reading is replaced only by another reading of the file that checks
better (`checks`), and what still does not add up is kept as it was read, and shows.
"""

import asyncio
import logging
from collections.abc import Sequence
from contextlib import suppress
from decimal import Decimal

from wealth_book import llm
from wealth_book.extraction import checks, statement
from wealth_book.extraction.cells import amount_of, last4, side_of
from wealth_book.extraction.pages import CLOSER, pictures_of
from wealth_book.extraction.table import Account, Row, name_key
from wealth_book.platform.config import config
from wealth_book.platform.errors import Invalid

logger = logging.getLogger(__name__)

# Of the time that the reading of a file has: a second look is given up before it can cost the first reading.
_SHARE_OF_TIME = 0.8


def _printed(accounts: list[Account]) -> set[tuple[str, Decimal]]:
    """Which balances a reading says that the pages print, without their signs: those are of the kind of account."""
    return {(of.kind, abs(of.amount)) for account in accounts for of in account.balances}


class _Kept:
    """The best reading so far: the reply of each call over the pages, and what the balances read apart add before and
    after them. `seen` are the balances that the first reading and the reading of the balances alone gave: a later one
    may choose among them or add to them, and may not put another in the place of one."""

    def __init__(self, parts: list[statement.Reply]) -> None:
        self.parts, self.before, self.after = parts, [], []
        self.accounts = statement.accounts_of(parts)
        self.seen = _printed(self.accounts)

    def offer(self, parts=None, before=None, after=None, *, fills: bool = False) -> bool:
        """Keep this reading if it checks better. `fills`: instead, if it only adds balances that the kept one lacks."""
        parts = self.parts if parts is None else parts
        before = self.before if before is None else before
        after = self.after if after is None else after
        try:
            accounts = statement.accounts_of([*before, *parts, *after])
        except Invalid:
            return False
        if fills:  # each account keeps its rows: else the balances did not go where they were meant to
            keep = [len(of.rows) for of in accounts] == [len(of.rows) for of in self.accounts]
            keep = keep and sum(len(of.balances) for of in accounts) > sum(len(of.balances) for of in self.accounts)
        else:  # a sum that a rewritten balance closes proves nothing
            rewritten = _printed(self.accounts) - _printed(accounts) and _printed(accounts) - self.seen
            keep = not rewritten and checks.better(accounts, self.accounts)
        if keep:
            self.parts, self.before, self.after, self.accounts = parts, before, after, accounts
        return keep


def _of_known_accounts(reply: statement.Reply, accounts: list[Account]) -> statement.Reply:
    """What a reading of the balances alone says of the balances of the accounts that the rows were read of. Whose
    statement it is, of which days and whether of a card, the pages of the rows say."""
    of_number: dict[str | None, list[Account]] = {}
    for account in accounts:
        of_number.setdefault(account.number, []).append(account)
    entries = []
    for entry in reply.accounts:
        number = last4(str(entry.account_number or ""))
        if len(accounts) == 1 and (number is None or len(reply.accounts) == 1):
            number = accounts[0].number
        elif number is None or number not in of_number:
            continue
        named = [of for of in of_number[number] if name_key(of.name) == name_key(entry.name)]
        rows = (named or of_number[number])[0].rows
        said = {
            "account_number": number,
            "card": None,
            "currency": next((row.currency for row in rows if row.currency), entry.currency),
            "transactions": [],
            "holdings": None,
        }
        entries.append(entry.model_copy(update=said))
    nothing = dict.fromkeys(("institution", "period_start", "period_end", "receipt"))
    return reply.model_copy(update={"accounts": entries, **nothing})


def _only(reply: statement.Reply, end: str) -> statement.Reply:
    """The reply with its opening balances only, or its closing balances only."""
    other = "closing" if end == "opening" else "opening"
    entries = [
        entry.model_copy(
            update={
                f"{other}_balance": None,
                "balances": [of.model_copy(update={other: None}) for of in entry.balances or []],
            }
        )
        for entry in reply.accounts
    ]
    return reply.model_copy(update={"accounts": entries})


def _hear(kept: _Kept, reply: statement.Reply) -> None:
    """Take from a reading of the balances alone what the rows were read without, and then what checks better where the
    two readings differ."""
    heard = _of_known_accounts(reply, kept.accounts)
    with suppress(Invalid):  # it may give no balance at all
        kept.seen |= _printed(statement.accounts_of([heard]))
    # The pages' own opening comes before `after`, and their own closing comes after `before`: both only fill.
    kept.offer(before=[_only(heard, "closing")], after=[_only(heard, "opening")], fills=True)
    filled = kept.before, kept.after
    for before, after in (([heard], []), ([], [heard]), ([heard], [heard])):
        kept.offer(before=[*before, *filled[0]], after=[*filled[1], *after])


def _prints(reply: statement.Reply, rows: Sequence[Row]) -> bool:
    """Whether one of these rows was read from this reply."""

    def size(said: object) -> Decimal | None:
        amount = None if said is None else amount_of(side_of(str(said))[0])
        return None if amount is None else abs(amount)

    lines = [
        (size(line.amount), size(line.balance_after), (line.description or "").strip())
        for entry in reply.accounts
        for line in entry.transactions
    ]
    return any(
        row.amount == amount and size(row.balance_after) == balance and row.text.startswith(text)
        for row in rows
        for amount, balance, text in lines
    )


def _pointed_at(parts: list[statement.Reply], wrong: list[checks.Finding]) -> list[int]:
    """The calls whose pages show what is wrong; all pages of the account where the check names no row."""
    found: set[int] = set()
    for finding in wrong:
        of = {place for place, part in enumerate(parts) if _prints(part, finding.rows)}
        of = of or {place for place, part in enumerate(parts) if _prints(part, finding.account.rows)}
        found |= of or set(range(len(parts)))
    return sorted(found)


async def _read_again(kept: _Kept, calls: list, places: list[int], wrong: list[checks.Finding]) -> bool:
    """Show these pages again with what is wrong. Whether something of it was kept."""
    said = checks.feedback(wrong, kept.accounts)
    again, better = {}, False
    for place in places:
        prompt, *pictures = calls[place]
        again[place] = await statement.ask([prompt + said, *pictures])
        better |= kept.offer([again[place] if at == place else part for at, part in enumerate(kept.parts)])
    # Two pages may only add up together.
    return kept.offer([again.get(at, part) for at, part in enumerate(kept.parts)]) or better


async def _look_again(
    kept: _Kept, content: bytes, content_type: str, pictures: list, note: str | None, known: str
) -> None:
    if checks.unproven(kept.accounts):
        _hear(kept, await statement.ask(statement.balances_prompt(pictures, note)))
    if not (wrong := checks.findings(kept.accounts)):
        return
    picture = content_type.startswith("image/")  # an uploaded picture has no larger one
    closer = pictures if picture else await pictures_of(content, CLOSER)
    calls = statement.prompts(closer, note, picture, known)
    places = _pointed_at(kept.parts, wrong)
    better = await _read_again(kept, calls, places, wrong)
    if wrong := checks.findings(kept.accounts):
        every_page = _pointed_at(kept.parts, [checks.Finding(of.account, of.currency, of.says) for of in wrong])
        if better or every_page != places:  # else the model would be asked the very same again
            await _read_again(kept, calls, every_page, wrong)


async def read_statement(
    content: bytes, content_type: str, note: str | None, closer: Sequence[int] = (), known: str = ""
) -> list[Account]:
    """The accounts of a PDF or a picture, each with a row for each transaction. What could not be read is `None`.
    `closer`: the pages of a PDF that a person asked to have looked at closely, drawn larger from the first read on."""
    started = asyncio.get_running_loop().time()
    pictures = await pictures_of(content, content_type, closer)
    calls = statement.prompts(pictures, note, content_type.startswith("image/"), known)
    kept = _Kept([await statement.ask(call) for call in calls])
    if not (checks.unproven(kept.accounts) or checks.findings(kept.accounts)):
        return kept.accounts
    try:
        async with asyncio.timeout_at(started + config().read_time_limit_seconds * _SHARE_OF_TIME):
            await _look_again(kept, content, content_type, pictures, note, known)
    except (TimeoutError, llm.ModelCallFailed) as error:  # the first reading is complete, and it stands
        logger.info("statement not read again: %s", type(error).__name__)
    return kept.accounts
