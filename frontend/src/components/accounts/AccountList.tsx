import { useState } from "react";

import type { Account, AccountChanges } from "@/lib/api/queries";
import { money } from "@/lib/format";
import { nested } from "@/lib/nested";

import { EditAccountForm } from "./AccountForm";

const GROUPS = [
  ["asset", "Assets"],
  ["liability", "Liabilities"],
  ["equity", "Equity"],
  ["income", "Income"],
  ["expense", "Expenses"],
] as const;

/** What an asset held, or what was owed on a liability, at the start of a day. */
function OpeningBalanceForm(props: {
  account: Account;
  saving: boolean;
  onSave: (day: string, amount: string) => void;
  onCancel: () => void;
}) {
  const { account, saving, onSave, onCancel } = props;
  const [day, setDay] = useState("");
  const [amount, setAmount] = useState("");
  return (
    <form
      aria-label={`Opening balance of ${account.name}`}
      className="flex w-full flex-wrap items-end gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        onSave(day, amount);
      }}
    >
      <span className="basis-full text-sm">
        {account.type === "liability" ? "What was owed on" : "What was in"} {account.name} at the start of the day
      </span>
      <label className="flex flex-col gap-1 text-xs text-content-muted">
        Date
        <input type="date" required className="input py-1 text-sm" value={day} onChange={(e) => setDay(e.target.value)} />
      </label>
      <label className="flex flex-col gap-1 text-xs text-content-muted">
        Amount in {account.currency}
        <input
          required
          inputMode="decimal"
          pattern="\d+(\.\d{1,4})?"
          className="input w-32 py-1 text-right text-sm"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
        />
      </label>
      <button type="submit" disabled={saving} className="btn-primary py-1 text-sm">
        Record
      </button>
      <button type="button" className="btn-secondary py-1 text-sm" onClick={onCancel}>
        Cancel
      </button>
    </form>
  );
}

interface Props {
  accounts: Account[];
  saving: boolean;
  /** True when what was said is in the books. */
  onChange: (id: string, changes: AccountChanges) => Promise<boolean>;
  onOpen: (id: string, day: string, amount: string) => Promise<boolean>;
  onDelete: (account: Account) => void;
}

/** The accounts by their type, each under the one that it is part of. */
export function AccountList({ accounts, saving, onChange, onOpen, onDelete }: Props) {
  const [editing, setEditing] = useState<string>();
  const [opening, setOpening] = useState<string>();
  const rows = nested(
    accounts,
    (of) => of.id,
    (of) => of.parent_id,
  );
  // What is part of an account of another type is listed with its holder.
  const groupOf = new Map<string, string>();
  let group = "";
  for (const [account, depth] of rows) {
    if (depth === 0) group = account.type;
    groupOf.set(account.id, group);
  }
  return (
    <div className="space-y-4">
      {GROUPS.map(([type, title]) => {
        const listed = rows.filter(([account]) => groupOf.get(account.id) === type);
        if (listed.length === 0) return null;
        return (
          <section key={type} aria-label={title} className="card">
            <h2 className="border-b px-4 py-2 text-sm font-semibold">{title}</h2>
            <ul>
              {listed.map(([account, depth]) => (
                <li
                  key={account.id}
                  aria-label={account.name}
                  className="flex flex-wrap items-center gap-2 px-4 py-2 text-sm"
                >
                  {editing === account.id ? (
                    <EditAccountForm
                      account={account}
                      accounts={accounts}
                      saving={saving}
                      onCancel={() => setEditing(undefined)}
                      onSave={(changes) =>
                        void onChange(account.id, changes).then((done) => done && setEditing(undefined))
                      }
                    />
                  ) : opening === account.id ? (
                    <OpeningBalanceForm
                      account={account}
                      saving={saving}
                      onCancel={() => setOpening(undefined)}
                      onSave={(day, amount) =>
                        void onOpen(account.id, day, amount).then((done) => done && setOpening(undefined))
                      }
                    />
                  ) : (
                    <>
                      <span className="min-w-0 flex-1 break-words" style={{ paddingLeft: `${depth * 1.25}rem` }}>
                        {account.name}
                        {!account.confirmed && <span className="badge-warning ml-2">To confirm</span>}
                      </span>
                      <span className="text-right tabular-nums">
                        {account.balances.length === 0
                          ? money("0", account.currency)
                          : account.balances.map((of) => money(of.amount, of.currency)).join(", ")}
                      </span>
                      <button
                        type="button"
                        className="btn-secondary py-1 text-xs"
                        aria-label={`Edit ${account.name}`}
                        onClick={() => setEditing(account.id)}
                      >
                        Edit
                      </button>
                      {(account.type === "asset" || account.type === "liability") && (
                        <button
                          type="button"
                          className="btn-secondary py-1 text-xs"
                          aria-label={`Opening balance of ${account.name}`}
                          onClick={() => setOpening(account.id)}
                        >
                          Opening balance
                        </button>
                      )}
                      {account.made && (
                        <button
                          type="button"
                          className="btn-secondary py-1 text-xs"
                          aria-label={`Delete ${account.name}`}
                          onClick={() => onDelete(account)}
                        >
                          Delete
                        </button>
                      )}
                    </>
                  )}
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
