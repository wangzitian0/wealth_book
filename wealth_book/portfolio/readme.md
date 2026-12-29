# portfolio

What each account holds, in units, and the dividends that it pays. What is held follows from the lists of holdings
that the files print (`extraction`), the account that each file is of (`book`) and the price of a unit (`pricing`).
It stores one thing: what a person says was withheld from a dividend.

- On a day an account holds what its latest list up to that day says. An older list adds nothing to it, and a security
  that the latest list does not have is gone. So the order of upload does not matter.
- Of two files of one account and day, the one uploaded last counts. Two accounts of one broker add up in the totals.
- Lines of one security in one list are added up.
- A file that prints no day for its list is dated by its upload, and is to confirm.

## Dividends and withholding tax

- A statement lists a dividend as what arrived. A person says what was withheld (`PUT /dividends`), naming the
  payment by its day, currency and amount. It is kept in `withheld_taxes`, and no row or entry is changed.
- The reports get one more balanced entry for it: the tax as `Expense - Dividend Withholding Tax`, and as that much
  more dividend income at the rate of the payment. So income is the gross dividend and the cash is what arrived.
- It holds in any order of upload. A word that no file answers stands in the list and changes no report.

Import from `wealth_book.portfolio`: `load`, `lists_of`, `latest`, `positions`, `Holdings`, `Listed`, `Position`,
`dividends`, `with_withheld_tax`, `put_withheld`, `delete_withheld`, `Dividend`.
