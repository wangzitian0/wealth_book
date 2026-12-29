import type { Account } from "@/lib/api/queries";

/** An account as a person can tell it from the others: its name, and its currency. */
export function accountLabel(account: Account | undefined) {
  return account ? `${account.name} (${account.currency})` : "An account that is gone";
}
