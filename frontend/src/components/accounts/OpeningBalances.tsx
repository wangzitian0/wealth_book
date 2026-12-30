import { useState } from "react";

import { accountLabel } from "@/components/journal/accountLabel";
import { ErrorAlert } from "@/components/ui";
import { grouped, ungrouped } from "@/lib/amount";
import type { Account, NewOpeningBalances } from "@/lib/api/queries";

/** The accounts that can have held something: what a person has or owes, in use. Money on its way and money outside
 * these books is worked out by the books, and of equity only an account that a person made has a balance to say. */
function canOpen(account: Account) {
  if (!account.active || account.nature === "in_transit" || account.nature === "outside") return false;
  return account.type === "asset" || account.type === "liability" || (account.type === "equity" && account.made);
}

interface Props {
  accounts: Account[];
  saving: boolean;
  error: Error | null;
  /** True when the balances are in the books. */
  onRecord: (balances: NewOpeningBalances) => Promise<boolean>;
  onClose: () => void;
}

/** What many accounts held at the start of one day. An account that is left empty is not spoken of. */
export function OpeningBalances({ accounts, saving, error, onRecord, onClose }: Props) {
  const [day, setDay] = useState("");
  const [amounts, setAmounts] = useState<Record<string, string>>({});
  const [zero, setZero] = useState(false); // the last try to record had a zero in a box
  const offered = accounts.filter(canOpen);
  const balances = Object.fromEntries(
    Object.entries(amounts).flatMap(([id, amount]) => (amount.trim() ? [[id, ungrouped(amount.trim())]] : [])),
  );

  async function save(event: React.FormEvent) {
    event.preventDefault();
    // The server takes no zero, and would name the account only by its id.
    if (Object.values(balances).some((amount) => /^0+(\.0+)?$/.test(amount))) return setZero(true);
    if (await onRecord({ day, balances })) onClose();
  }

  return (
    <form onSubmit={save} aria-label="Opening balances" className="card space-y-3 p-4">
      <h2 className="text-sm font-semibold">Opening balances</h2>
      <p className="text-sm text-content-muted">
        What was in each account, or owed on it, at the start of one day. One that is typed again replaces the one before.
      </p>
      <label className="flex w-48 flex-col gap-1 text-xs text-content-muted">
        Date
        <input type="date" required className="input py-1 text-sm" value={day} onChange={(e) => setDay(e.target.value)} />
      </label>
      {offered.length === 0 && <p className="text-sm">Add an account first.</p>}
      <ul className="space-y-1">
        {offered.map((account) => (
          <li key={account.id}>
            <label className="flex items-center gap-3 text-sm">
              <span className="min-w-0 flex-1 break-words">{accountLabel(account)}</span>
              <input
                aria-label={`Opening balance of ${account.name}`}
                inputMode="decimal"
                pattern={grouped(4)}
                className="input w-32 py-1 text-right text-sm"
                placeholder="0.00"
                value={amounts[account.id] ?? ""}
                onChange={(e) => {
                  setZero(false);
                  setAmounts((all) => ({ ...all, [account.id]: e.target.value }));
                }}
              />
            </label>
          </li>
        ))}
      </ul>
      {zero && <ErrorAlert message="Balances must be positive amounts. Leave an account empty if nothing was there." />}
      {error && !zero && <ErrorAlert message={error.message} />}
      <div className="flex gap-2">
        <button type="submit" disabled={saving || Object.keys(balances).length === 0} className="btn-primary py-1 text-sm">
          {saving ? "Recording…" : "Record"}
        </button>
        <button type="button" className="btn-secondary py-1 text-sm" onClick={onClose}>
          Cancel
        </button>
      </div>
    </form>
  );
}
