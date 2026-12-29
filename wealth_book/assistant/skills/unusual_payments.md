whether a payment stands out, was charged twice or may be wrong

1. Call `get_payer_history` for money "out" without dates: what is usual only shows against what was before. Read on with `offset` until you have seen every payer.
2. Look for: a payment far above the others to that payer; a large first payment to a payer, large against what this user pays; the same amount to the same payer twice within a few days; a payment that comes back and went up; one that returns after it had stopped.
3. Compare with this user's own payments, not with a general idea of what is much. Leave out transfers between the user's own accounts and card repayments.
4. For each one give the payer, the day, the amount and the figures that make it stand out, and what the user can check. Two equal payments can be two real purchases: do not call anything fraud.
5. If nothing stands out, say so. Say how far the books reach (`first_day` to `last_day`).
