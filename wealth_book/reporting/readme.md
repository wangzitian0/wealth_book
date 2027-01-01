# reporting

Balance sheet, income statement, cash flow statement and holdings in the base currency. They add up the entries of
the books and what `portfolio` says is held, and search for nothing: what is a transfer or one event is `book`'s word.
They write nothing; only a package keeps what they said. The entries include those of the tax that a person says was
withheld from a dividend (`portfolio`).

## The reports

- **Balance sheet** of a day: a line for each account and currency. A line names with `parent_id` the account that a
  person put its account under, which is listed too, also with nothing on it. Assets and liabilities are taken at the rate of
  that day, equity and net income at the rates they were booked with. A line in another currency has its `rate` and the
  day that it closed on (`rate_day`). `unrealized_fx_gain_loss` and `cta_adjustment` are what those rates differ by. What is unrealized is of money that
  is held or owed on the day: what the rates made or lost on a balance that is now nothing, as of dollars that were all
  changed back, is in `cta_adjustment`. An account with holdings has a line
  of their value for each currency, and what its rows paid for securities up to the day of its list is taken out of
  Investments, so nothing is held twice. Of a broker whose files show no money, all that was sent to it up to that day
  is in the list and is taken out the same way; what was sent since stands at what was sent. What the holdings are worth
  above that is `investment_gain_loss`. A thing whose value a person typed (`pricing`) is a line of assets or of
  liabilities at the rate of that day, and what those lines add to net assets is `valuation_adjustment`. What is restricted or
  illiquid of them, and of the accounts of a property, of another thing (not gold or a
  deposit), of restricted stock and of a pension, is `restricted_assets`. A repayment of a loan that the books never saw borrowed, of the
  currency and no later than the day of a typed mortgage balance, is in that balance already: the loan's account has it
  no more, and `valuation_adjustment` is less by it, so the debt is lowered once. `net_assets_without_restricted` leaves it out, and what is owed on it: a debt
  whose name has the whole name of such a thing (`Harbour flat loan`), never a card, or a typed mortgage when no
  property can be had. A shared word is not enough, so a debt that is not clearly tied stays counted. So assets =
  liabilities + equity + net income + the four.
  With `include_restricted=false` the sheet, the overview, net worth over time and the sheet's CSV leave those lines
  out, debts and all, and every total is of what can be had; a debt of the books that is left out then stands in
  `valuation_adjustment`. `excluded_holdings` then names what is left out by class, on the sheet and the allocation:
  what it is worth, what is owed on it and what is left of the two, or the currency that has no rate; the sheet's CSV
  and a package's have it as rows. A package leaves them out unless it is asked for with `include_restricted=true`.
- **Unexplained** (`unexplained.py`) is what no record says: of a balance, what the books booked so; of securities,
  where a month between two lists of an account has none, the units of each security that the later list shows more or
  fewer of than the trades of it that the books have say, at its price; money that went into or out of securities
  without saying of which units hides them. It is income's and spending's third part: `unexplained` and
  `unexplained_of` of the income statement, which `net_income` includes; `unexplained_of` of the cash flow, of money
  accounts alone; and `unexplained` on each line of the balance sheet, where units count at their value and not as a
  gain. Of another currency it is worked out in that one and said at the rate of the last day of the report.
- **Balance not stated** (`unstated.py`): an asset or liability account of which no file prints a balance and no list
  of holdings names is never below zero, as an investment account that money comes back from, or a loan that is repaid
  and was never seen borrowed. While the books add it up to less than nothing it counts as nothing, its line says
  `balance_unknown`, and equity takes the other side (`Balances not stated`; `unstated` of the overview's change, its
  own step of the account). A balance typed for such an account is what it held, or what was owed on it, at the start
  of that day: what moved before the day no longer adds to it, and what moves after it can take it below zero again,
  which is not known either. From the first typed mortgage balance of a currency on, a loan of that currency below
  zero is taken off that balance instead.
- **Carried**: a line of the balance sheet of a balance that a later statement of its number leaves out, and that nobody
  has spoken of (`book`), says from when it is carried (`carried_from`), on the days from that statement on.
- **Income statement** of a period: a line for each category and currency, under a node of the category tree (`node`),
  each movement at the rate of its day, and `trends` month by month. `account_type` keeps one side and `tags` the lines of some categories; totals, months and CSV
  are then of those. What rounding leaves of an exchange, under half a cent, is in the totals and has no line. In another
  currency, money that came and went at the rates of two days is nothing in its own currency and keeps its line and its
  place in the totals. Below income and expense:
  - `net_income` is the operating profit: income less expense, unexplained included.
  - `fair_value_change` (`fair_value_lines`): what the securities are worth above what was paid for them, the stock
    that a person typed (ESOP, restricted units, options) and a let property changed by.
  - `exchange_gain`: what the rates did to money that is held and owed, typed debts and a tax refund to come among
    it, and the exchange differences that the books booked (`exchange_lines`), which are neither income nor spending.
    What they did to securities and to typed things is in the change of value of each.
  - `net_profit` is the three together. `other_comprehensive_income` (`comprehensive_lines`) is what the other typed
    things changed by, as a home of one's own or a car; it is no profit.
  What is recorded now for the first time changes neither. A filtered statement has none of these figures.
- **The category tree** (`tree.py`): the upper levels are those of the accounting standard that the person chose, Hong
  Kong or United States, which also names and orders them: of the income statement revenue, other income and costs, of
  the balance sheet the kinds of asset and liability, the same as in the category tree (`nodes` of each). Under an upper level
  stand the categories that have money, and under them, or under any level, the person's own nodes.
- **Cash flow** of a period: cash is the bank accounts and the money on its way between them. A movement is filed by
  its other side, under the label of one group (`group_id`; without one, the use of money; a group that takes several
  labels is refused), of a split under the label of each posting: a line for each label,
  currency and direction, and `by_label` sums them up the tree, `total` with what is under a label and `own` without.
  A line with no label says `No label`. All the money of a sale, what it gained or lost with it, is filed as the investment trade. Money that pays a card down is filed under what it paid: the debt of the card is
  paid oldest first, a refund pays off its own purchase first, that of the same seller, and what was owed before the first file, or was paid
  before it was owed, has no label. It is worked out when read, so a new label on a purchase moves the month that paid
  for it. A balance that a file states or that a person types as an opening balance is no movement; what such balances
  change the cash by inside the period is `opening_stock_adjustment` of `cash_bridge`.
  `fx_effect` is what the rates did: to the cash that was held, and between the two sides of an exchange. A card
  paid with money of another currency is filed with what was paid, shared out as the purchases that it paid off are.
  `late_accounts` names the accounts whose first balance is inside the period, so that the cash before it is not known.
  The bridge (`cash_bridge`) says why that cash moved by another amount than the operating profit: it takes each entry
  that is in one and not in the other by what its other side is, and what is unexplained outside the money accounts.

- **Allocation** of a day: the lines of the balance sheet by class (cash, public equity, restricted compensation,
  real estate, retirement and benefit assets, liability, other), liquidity and the currency they are in, each with its
  share of net worth. An account is of the class of its kind: investments and funds are public equity, shares from an
  employer restricted compensation, property of both kinds real estate, retirement savings their own class. What is owed is
  below zero. Each thing of a row is a line of the balance sheet, so its entries and files are asked for there.
  `include_restricted=false` leaves out what
  `net_assets_without_restricted` does.
- **Holdings** of a day: each security of each account with units, price and its day, value, value in the base
  currency, cost and the day of the list. One without a value is listed and in no total. The unrealized `gain` of one
  is its value at the rate of the day less its cost at the rate of the day of its list, or, where the typed trades say
  the cost, each open lot at the rate of its own day. One without a recorded cost has no gain, and then there is no
  total gain either.
  Each says where its price is from, and is `stale` where the price is of a day before that of the report.
  Asked to, it lists what was held before the day and is not: what an account held last, or what was bought and sold,
  with the day of the sale, else of the first list without it.
  `by_sector` and `by_geography` share the value out by what the lists say of each security; what none says is a share
  without a name.
- **Performance**: the money of the typed trades and of the dividends, gross, against what the holdings lists are
  worth. A dividend counts where the person's word of it or the movement itself names a security that was bought
  by its day; for the yield, one that is held at `end_date`. A note counts those that name neither. `xirr`, the money-weighted return, is the yearly rate of all of it up to `end_date`, the value then taken as money that came back.
  `realized_gain` and `dividend_income` are those of the calendar year of `end_date`, and `sources` names what each figure is from.
  `time_weighted_return` is that of `start_date` to `end_date`, cut at each day of a purchase or a sale: each part
  gains what is there at its end and its dividends over what was there and what was put in, and the growths of the
  parts are multiplied. So money that goes in or out changes no return. What is there on such a day takes the price of
  that day, stated, listed or of a trade; a security without one leaves the figure out. `dividend_yield` is the dividends of the
  365 days up to `end_date` as a share of the value then. A return needs the lists and the trades to have the same
  units of each security on the day, and a figure that cannot be told is left out with a note.

Where lines of one part of a report, in several currencies, bear one name, each says its currency: `Opening balances
(SGD)`, as the old app named its accounts of each currency.

## Another currency

The balance sheet, the income statement, the cash flow, the overview, the holdings and a package can be asked for in
another currency (`currency`); `view_currencies` names those that have a rate. It is a view: the closes of the days are
fetched, each is turned into the asked currency, and the report follows the same rules as in the base currency. What
is held in the asked currency is worth exactly that. An entry that balances in the books balances in the view: what
rounding leaves over is on one of its lines. Where no rate to the asked currency is known, what is in another one is in
no total.

## A sheet that is off

The books are worked out from the files and each entry balances, so the sheet adds up. Where it does not, `unbalanced`
names the entries whose debits and credits differ, each with its part of the difference and the rows and files that it
is from. The parts add up to `equation_delta`. Reading one of those files again works the books out anew.

## What is open

`open_points` is the one list that the pages, the count beside them, the chat and a package read: what
`book.to_confirm` lists, then each security that no list and no price gives a value, as it is in no total. The pages
ask for today, a package for its last day.

## The quality of the data

`quality` scores the books of a day from 0 to 100, in four parts:

| Part | Points | All of them when |
|---|---:|---|
| `equation` | 40 | the balance sheet adds up; else none |
| `balances` | 25 | no money is unexplained: each file's rows reach its balances, and each follows the one before. One month with such money leaves 15, two leave 5, more leave none |
| `categories` | 20 | every movement has a category; else the share of them that has one |
| `files` | 15 | every uploaded file is in the books; else 5 |

Books with nothing in them have 70. The grade is A from 95, B from 80, C from 60 and D below. The score is shown and
changes nothing: every report is there whatever it says.

## Packages

A package is the four reports of a period (the balance sheet and the holdings of its last day) with the quality of
the data, frozen: its document is written once and never worked out again, whatever happens to the books; only a
purge of a file that it names removes it. Each line
names the files that it is from, and the traceability appendix gives every line with its entries and, of each, the
rows and files that it is from, or that a person typed it; a holding and a security name the lists that have them,
and a security its typed trades too. In the CSV it is one row for each entry of each line. Its investment performance section is the
performance of the period with the gain realized on what was sold in it and the unrealized one of what is held at its
end, each security's value, cost, gains and dividends, and the holdings by sector and by country or region.
Beside them it holds the annualized income schedule: the income of the 365 days up to
its last day, each payment at the rate of its day, with what of it is salary, bonus and dividends by the name of the
account or, else, as a payment of an investment; and the ESOP, restricted stock and options of typed values, with their
total. It is exported as CSV, one table with the lines and totals of the reports and the schedule and their warnings, as JSON, the whole document, or as ZIP, the archive of a year or of any period: a CSV for each report
and a `manifest.json` with the period, the tax year (that of the last day), the currency, the quality of the data then,
the readiness, and the SHA-256 and size of each CSV.

The balance sheet, the income statement and the cash flow are also exported one by one, as they are now: the same
table with the rows of that report alone.

A package also says about itself, as of when it was made:

- `notes`: what it is prepared as, its period and currency, where its values are from, what restricted or illiquid
  holdings the sheet leaves out, each with its amount (or, in a package that includes them, what of the sheet they are)
  and how money got its categories, with a statement that it is no filing and no advice.
- `open_points`: the list of what is open, up to its last day, each in a sentence: a file that could not be read or has
  rows that could not be, money between two printed balances that no row holds, a payer whose purpose nobody knows, a receipt of which nobody
  has said which account paid, an account of which nobody has said the kind, and a holding without a value on that day.
- `readiness`: `blocked` where the sheet does not balance, the cash flow does not explain the cash, or a currency has
  no rate and so is in no total, each with its reason; else `ready`, or `draft` where there is nothing to report on.

None of this stops a package: it is made and keeps what was so. The CSV does not hold it; the JSON does, and the
`manifest.json` of the ZIP holds the readiness. The same is told before a package is made (`/reports/packages/status`),
and the whole document can be read before it is frozen (`/reports/packages/preview`).

## Home, and what a line is made of

`overview` puts the three statements of one period side by side, with what net assets changed by from the day before it.
Books that begin later are counted from the end of their first day: what they open with is no change. `change_parts`
splits the change into the profit (of which `unexplained` is a part), the change of value of what is held, the
exchange difference, what was owned before and is recorded now, which is no income (the opening balances, what the
first list of a broker shows over what the books had paid for it, and the first value that a person typed of a thing),
and the worth of the trades that no payment has matched (`reconcile`, see `portfolio`). The first day of
the books, which `first_day` says, is that of the first entry or list of holdings. `savings_rate` is the operating
profit in percent of income.

`net_worth` is the balance sheet at the end of each day of a period, or of each of its months where it is longer than
92 days, from the day the books begin: the same figures as the sheet of that day. With `by` it is of the end of each
day, week from Monday or month of the period.

`series` is what was earned and spent and what money came and went in each such day, week or month: `income` and
`expenses` with what no record says on the side that it falls on, and `money_in` and `money_out` as the movements of the
cash flow with what is unexplained. What the rates did to held cash is in `totals.net_cash`, the net cash flow of the
statement, and in no bucket. A bucket has `no_statement` where a statement is expected of it, of an account from its
first month until it ended, none is in and nothing was typed of its days; `typed_value` where a person typed what a
thing is worth on one of them; `begun` where the books have something by its end.

Every line keeps the entries that it adds up, so `behind` cannot show another figure than the report. Its amounts are in
the currency of the line, where they add up exactly. Each entry names the rows and files that it is from: a movement
that two files list names both, and a balance that a file prints names that file without a row. A typed entry is marked
`typed`, and names the rows and files that it stands for.

## What is not certain

A line has `confirmed: false` where the books do not know what it is. A currency without any rate keeps its lines,
with `amount` 0 and its own `native_amount`; it is in no total, and `fx_warnings` names it.

Import from `wealth_book.reporting`: `load`, `books_for` (the same after the rates of its days are fetched),
`view_currencies`, `exchange_rates` (what the page of the rates shows),
`period_of` (the days of a period that names none), `sums` (what the lines of each account add up to), `balance_sheet`,
`income_statement`, `cash_flow`, `series` (its buckets by `buckets`), `holdings`, `security_lines` (one security of a line of holdings), `allocation`, `performance`, `overview`, `behind`, `unbalanced`,
`quality`, `open_points`, `first_day`, `Books`, and for packages `current_reports`, `current_status`, `keep`, `packages`, `package`,
`as_csv`, `as_zip`, `report_csv`, `ReportPackage`. `disclosures` is read by `current_reports` alone, and
its `status` by `current_status` too.
