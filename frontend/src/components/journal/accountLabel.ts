import type { Account } from "@/lib/api/queries";
import { useNames } from "@/lib/names";

/** An account as a person can tell it from the others: its code if they gave one, its name, and its currency. */
export function useAccountLabel() {
  const names = useNames();
  return (account: Account) =>
    `${account.code ? `${account.code} - ` : ""}${names.account(account.name)} (${account.currency})`;
}
