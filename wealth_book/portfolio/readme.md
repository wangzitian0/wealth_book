# portfolio

What each account holds, in units. It follows from the lists of holdings that the files print (`extraction`), the
account that each file is of (`book`) and the price of a unit (`pricing`). It stores nothing.

- On a day an account holds what its latest list up to that day says. An older list adds nothing to it, and a security
  that the latest list does not have is gone. So the order of upload does not matter.
- Of two files of one account and day, the one uploaded last counts. Two accounts of one broker add up in the totals.
- Lines of one security in one list are added up.
- A file that prints no day for its list is dated by its upload, and is to confirm.

Import from `wealth_book.portfolio`: `load`, `lists_of`, `latest`, `positions`, `Holdings`, `Listed`, `Position`.
