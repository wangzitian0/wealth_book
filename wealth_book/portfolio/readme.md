# portfolio

What each account holds, in units, what was paid for it, and the dividends that it pays. What is held follows from the lists of holdings
that the files print (`extraction`), the account that each file is of (`book`) and the price of a unit (`pricing`).
It stores what a person says of a dividend, the tax withheld and the security that paid it, and the trades that a person types.

- On a day an account holds what its latest list up to that day says. An older list adds nothing to it, and a security
  that the latest list does not have is gone. So the order of upload does not matter.
- Of two files of one account and day, the one uploaded last counts. Two accounts of one broker add up in the totals.
- Lines of one security in one list are added up.
- A file that prints no day for its list is dated by its upload, and is to confirm.

## Trades and cost basis

- A statement lists the money of a trade, not the units, so a person types them (`POST /trades`). No row or entry is
  changed by it.
- A purchase opens a lot at its cost, fees included. A sale takes units from the open lots by the method that it
  names: FIFO, LIFO, or the average cost, after which every unit left has cost that average. It gains what it brought,
  less its fees, over that cost. The purchases of a day come before its sales. A sale of more units than are recorded
  as bought is kept, and its cost and gain are not known.
- A holding of a list costs what the lots that the list shows and that are still open cost, where they cover the units
  held in all accounts, and its share where they are more; else what the list says.
- A sale that a movement of the books is, of a row or typed (currency and amount, within three days), is split in the
  reports: the investments give up the cost of the lots, and the rest is `Income - Realized Capital Gains`. A sale that
  no movement is changes no report.
- A trade can say which account it is of (`account_id`). A sale that says it takes its units from the list of that
  account and of no other; where its file is read again and the account gets another id, the files that it had find it.
  Where a sale says no account, or none that a list shows the security of, the units are taken from a list that is older
  than the sale, of the account that the bank names, else of one that shows the security, so they are not there as money
  and as a holding. What the books credit for them goes with what the lists take the place of, unless the books have
  their purchase beside the lists.
- Else the units of a holding follow from the lists: a purchase, and a sale that the books do not have, change none.

## Dividends and withholding tax

- A statement lists a dividend as what arrived. A person says what was withheld, which security paid it, or both
  (`PUT /dividends`), naming the payment by its day, currency and amount. It is kept in `withheld_taxes`, and no row or
  entry is changed. Said again it is corrected, also where only the second time names the security or the tax.
- The reports get one more balanced entry for it: the tax as `Expense - Dividend Withholding Tax`, and as that much
  more dividend income at the rate of the payment. So income is the gross dividend and the cash is what arrived.
- It holds in any order of upload. A word that no file answers stands in the list and changes no report.

Import from `wealth_book.portfolio`: `load`, `lists_of`, `latest`, `positions`, `sold_since`, `fetch_prices`,
`Holdings`, `Listed`, `Position`, `Booked`,
`dividends`, `with_withheld_tax`, `put_withheld`, `delete_withheld`, `Dividend`, `add_trade`, `delete_trade`,
`load_trades`, `trade_days`, `lots_of`, `listed_sales`, `with_realized_gains`, `Trade`, `Lots`, `Lot`, `Sale`, `Side`,
`Method`.
