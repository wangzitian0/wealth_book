import type { Account } from "@/lib/api/queries";

/** An account as a person can tell it from the others: its code if they gave one, its name, and its currency. */
export function accountLabel(account: Account | undefined) {
  if (!account) return "An account that is gone";
  return `${account.code ? `${account.code} - ` : ""}${account.name} (${account.currency})`;
}
