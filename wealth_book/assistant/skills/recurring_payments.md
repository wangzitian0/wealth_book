subscriptions, bills and other payments that come back, and what they cost

1. Call `get_payer_history` for money "out" without dates, so that you see all that the books hold. Read on with `offset` until you have seen every payer.
2. A payment comes back when one payer is paid again and again at a steady distance: a week, a month, a quarter or a year. Its amount can move a little, as a bill for use does, or step up, as a price does. Payments to a shop on no steady day are shopping.
3. Leave out transfers between the user's own accounts, and card repayments. A loan repayment and a regular investment are `between_own_accounts` too, but they are paid again and again: list them apart, by their category.
4. For each one say who is paid, how often, the last amount and its day, and what it comes to in a year. Call the yearly figure an estimate. Say what changed: a new price, or payments that stopped.
5. Say how far the books reach (`first_day` to `last_day`). A yearly payment cannot show in a few months. Days that no file covers look like payments that stopped: look at `get_open_points` before you say that one did.
6. A subscription is something that can be cancelled. Rent, insurance, loans and utilities come back too: list them apart. Where you cannot tell from the name and the category, say that it is a guess.
