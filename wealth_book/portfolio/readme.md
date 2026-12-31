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
- A trade needs a day and units; a price is optional. Without one it is worth the close of the day before (asked of the
  market), else the latest earlier price that is stored or that a list prints; where none is known, the price is asked
  for. The trade keeps that the person said none (`price_stated`).
- A purchase opens a lot at its cost, fees included. A sale takes units from the open lots by the method that it
  names: FIFO, LIFO, or the average cost, after which every unit left has cost that average. It gains what it brought,
  less its fees, over that cost. The purchases of a day come before its sales. A sale of more units than are recorded
  as bought is kept, and its cost and gain are not known.
- The method of a holding can be changed afterwards (`PUT /trades/method`): every trade of the security takes it, so
  its lots and the gain of each of its sales are worked out again. A frozen package keeps what it said.
- A holding of a list costs what the lots that the list shows and that are still open cost, where they cover the units
  held in all accounts, and its share where they are more; else what the list says.
- A sale that a movement of the books is, of a row or typed (currency and amount, within three days), is split in the
  reports: the investments give up the cost of the lots, and the rest is `Income - Realized Capital Gains`. A sale that
  no movement is changes no report.
- A sale takes out of the investments what was put into them. The cost of units that no movement paid for comes into
  them from `Opening balances` on the day of the sale, as an entry of the reports: what was held before the books
  began. Where no purchase says the cost, what comes in is what the account would be short of.
- A trade can say which account it is of (`account_id`). A sale that says it takes its units from the list of that
  account and of no other; where its file is read again and the account gets another id, the files that it had find it.
  Where a sale says no account, or one that no list is of, the units are taken from a list that is older
  than the sale, of the account that the bank names, else of one that shows the security, so they are not there as money
  and as a holding. What the books credit for them goes with what the lists take the place of, unless the books have
  their purchase beside the lists.
- A trade can say which account paid it or received its money (`cash_account_id`, in the currency of the trade). The
  money then moves as an entry that the person typed (`book`): a row of that account of the same amount within three
  days is that entry and counts once. Deleting the trade voids the entry.
- A stock or a fund that a person had already (`POST /assets` without `paid_from`) is a purchase whose entry is against
  the opening balances: no money moves, nothing is income, and no trade waits for a payment.

## Trades to reconcile

- A trade that no movement of the books is and that no list of its day or a later one covers is to reconcile. It moves
  no money: the reports have it at its worth in the investments, against `Trades to reconcile` of the equity, so net
  worth has it, its change says so apart (`reconcile`), and the balance sheet says how many there are.
- A movement into the investments (out of them, for a sale) of its amount and currency within three days is its
  payment, and the trade is to reconcile no more.
- Where a movement only looks like it (close in amount and day, or its amount within a month) the trade counts nothing
  until that is answered, so it is never there twice. The model judges which movement of a month either way is the
  payment (`book.match`): one that it is sure of is attached and marked, and the trade costs what was paid. A person
  says so or otherwise (`POST /trades/{trade_id}/payment`), which beats the model and is not asked again.
- A purchase that the books have, dated after the latest list of its account, adds its units to what the account
  holds, until a list of that day or later says what it holds. The account is the one that the purchase says, else the
  one that the bank names, else the one that shows the security; a purchase that nobody says, of a security that a list
  of that day or later shows, adds none. What the books carry for it goes with what the lists take the place of. A new
  security is at the price of the purchase until there is a later one.
- A list that says what a security is worth and not how many units has none to add to: what was paid stays beside it.
- A security that no list shows is a holding of the open lots of its trades that the books have. It is worth what was
  paid for it until a price of the day of its newest purchase or later is stated or fetched. Its cost is taken out of
  the investments, as a list's is.
- Else the units of a holding follow from the lists.

## Things that are had by the unit

- A kind of one's own (`GET /asset-kinds`) has a name, what one is called and where the person looks for its price. A
  thing of it is an account, as a car is.
- The units that a movement of a thing bought or sold are kept in `thing_units`, by the entry that it is. A sale takes
  out of the account the mean cost of the units held, and the rest of its money is a realized gain. It is worked out
  when read, so a voided entry takes it with it. Where a movement of a thing keeps no units (added before they were
  kept, or written in the journal) a sale takes out its money as it is.

## Dividends and withholding tax

- A statement lists a dividend as what arrived. A person says what was withheld, which security paid it, or both
  (`PUT /dividends`), naming the payment by its day, currency and amount. It is kept in `withheld_taxes`, and no row or
  entry is changed. Said again it is corrected, also where only the second time names the security or the tax.
- The reports get one more balanced entry for it: the tax as `Expense - Dividend Withholding Tax`, and as that much
  more dividend income at the rate of the payment. So income is the gross dividend and the cash is what arrived.
- A person can also record a dividend that no file lists (`POST /dividends`): gross, tax and security. What arrived is
  a typed entry onto the account that they name, else `Brokerage Cash` of the currency, against dividend income; the
  tax is said of it as above. A file that lists the payment on that account counts it once. Deleting it voids the entry.
- It holds in any order of upload. A word that no file answers stands in the list and changes no report.

Import from `wealth_book.portfolio`: `load`, `lists_of`, `latest`, `positions`, `disposed`, `Disposed`, `sold_since`, `bought_since`,
`fetch_prices`, `price_of_day`, `broker_account`, `unfound`, `counted`, `payments_of`, `reconcile`, `reconciliation`, `with_unreconciled`,
`unreconciled_account`, `judge_trades`, `say_payment`, `Holdings`, `Listed`, `Position`, `Booked`, `Payment`,
`Reconciliation`,
`dividends`, `with_withheld_tax`, `put_withheld`, `record_dividend`, `delete_withheld`, `Dividend`, `add_trade`, `delete_trade`,
`load_trades`, `set_method`, `own_kinds`, `add_kind`, `remove_kind`, `AssetKind`,
`keep_units`, `thing_units`, `with_thing_gains`, `ThingSale`, `trade_days`, `lots_of`, `with_realized_gains`, `Trade`, `Lots`, `Lot`, `Sale`, `Side`,
`Method`.
