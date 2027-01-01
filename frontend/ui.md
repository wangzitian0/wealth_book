# UI and interaction design

Bookkeeping answers four questions: how much money there is now, how it changed, what one movement was, and what I still have to do. Each entry point answers one. Where this page and the prototype disagree, this page wins.

| Entry | Answers |
| --- | --- |
| Home | Results: three statements, each opening a trend and a category tree |
| Audit | What each transaction was |
| Add | Hands data to the app |
| Chat | Anything asked |
| More | My data, outside data, settings |
| Bell | Only what needs my action |

## Look and time choice
- The bottom bar is a floating frosted-glass capsule (Apple Music feel): translucent, blurred, a thin light edge. Top bar and bottom sheets use the same material. With reduced transparency the surfaces are solid.
- Time choice has three steps: month / quarter / year, then which year, then which quarter or month. The year can be changed at every grain.
- The arrows of the top bar move one period of the current grain. Future periods cannot be chosen; periods with data are marked.

## Card types
| Type | Expectation | Tap |
| --- | --- | --- |
| Metric (`card-metric`) | one result number | opens the statement |
| Chart (`card-chart`) | how it changed over the period | a time bucket shows that bucket |
| List (`card-list`) | one row per object | opens the object |
| Action (`card-action`, warm) | asks for one thing, one primary button | does it |
| Note (`card-note`, grey) | why a number is incomplete | nothing forced |

## The three statements
Opened from Home. Top: numbers and chart (wide: numbers left, chart right; phone: the three numbers in one row above). Below: the tree by category or use.

| Statement | Numbers | Chart |
| --- | --- | --- |
| Balance sheet | net worth, total liabilities, total assets | large: asset and liability bars, net-worth line |
| Income statement | income, spending, operating profit | income and spending bars, a dot of operating profit in each |
| Cash flow | in, out, net cash flow | in and out bars, a dot of net cash flow in each |

Buckets get finer with the grain: month by day, quarter by week, year by month. A bucket with no statement is drawn hollow, never as zero; before the books begin there is no figure. The axis says round amounts with their currency and names periods.

One figure has one name on every page. Net worth is checked against the profit on the balance sheet only. Home leads with the change of net worth without assets recorded late, and says those apart. A tree folds only lines that are small beside their neighbours and no larger than a line that stands by itself.

## Missing statements
The coverage page is redone and answers only "which statements are missing". Top: how many are missing and one upload button. Below: one row per account with 12 month cells of the chosen year and the count missing. The months after the latest statement of an account are no missing months: the account is "not uploaded since" that month, once, and its balance is carried forward. Home, To do, coverage and the chat brief count alike. Tapping an account shows per-month detail and the balance difference. The other lists of the page move into that detail.

## Audit and transaction
Audit lists transactions only. A transaction page shows without unfolding anything: (1) amount, date, counterparty, one plain sentence; (2) category, use and project tags, each editable by tapping; (3) original records: every source line, each opening the statement with that line highlighted. Settlement, reconciliation and history sit below. Every change to a line is made inside its transaction. There is no separate entry for lines (rows).

## Chat
Answers are cards, not walls of text: number card (one figure and where it comes from), chart card (trend or comparison), transaction card (one transaction and its lines), confirm card (lists the change; written only after a tap), missing-data card (what is missing, one button).

## Bell: only actions
A new period whose statements are due, a month with no statement, a file that failed to read, a balance that does not add up, a counterparty with no category, a stale price. One action card each; it disappears when done.

## More: three groups
| Group | Holds |
| --- | --- |
| My data | uploaded files, accounts, other assets and investments |
| Outside data | exchange rates, prices |
| Settings | categories, preferences, export and reports, account |

Uploaded files sort by statement period, upload time, account, institution, or status. What was typed by hand is a list
of its own below them, and the notices of the app are folded.

Accounts lists the accounts that hold or owe money. Things, income and expense categories, equity and the accounts that
the books keep for themselves are folded below. The double-entry journal is an advanced entry of "Record one". The
holdings are on Portfolio; Reports holds the frozen packages and data quality.

## Add: ask little, land somewhere clear
| Action | Required | Filled in | After success |
| --- | --- | --- | --- |
| Upload a file | the file | account, currency, period | stays on upload with progress; then shows rows and items to confirm, tapping goes to Audit |
| Record one | amount, income/spending/transfer, account | today; category judged by the app | that transaction's page, with "record another" |
| Add an asset | type, name, value now | base currency, today | that asset's page |
