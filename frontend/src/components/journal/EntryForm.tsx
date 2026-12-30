import { useState } from "react";

import { ErrorAlert } from "@/components/ui";
import { grouped, ungrouped } from "@/lib/amount";
import type { Account, NewEntry } from "@/lib/api/queries";

import { accountLabel } from "./accountLabel";
import { CASH_FLOW_TYPES, type CashFlowType } from "./cashFlowTypes";

interface Line {
  key: number;
  account: string;
  direction: "debit" | "credit";
  amount: string;
  rate: string;
  cashFlowType: CashFlowType | "";
}

const line = (key: number, direction: Line["direction"]): Line => ({
  key,
  account: "",
  direction,
  amount: "",
  rate: "",
  cashFlowType: "",
});

/** The cash-flow types that can be said of a line of this account. */
const offeredOf = (account: Account | undefined) => CASH_FLOW_TYPES[account?.type ?? ""] ?? [];

/** Today, where the person is. */
const today = () => new Date().toLocaleDateString("en-CA");

interface Props {
  accounts: Account[];
  base: string;
  saving: boolean;
  error: Error | null;
  /** True when the entry is in the books. */
  onType: (entry: NewEntry) => Promise<boolean>;
}

/** The form of one entry of the journal: a day, what it was, and the lines. The server says whether it balances. */
export function EntryForm({ accounts, base, saving, error, onType }: Props) {
  const [day, setDay] = useState(today);
  const [memo, setMemo] = useState("");
  const [lines, setLines] = useState<Line[]>([line(1, "debit"), line(2, "credit")]);
  const [posts, setPosts] = useState(true);
  const change = (key: number, to: Partial<Line>) =>
    setLines((all) => all.map((each) => (each.key === key ? { ...each, ...to } : each)));

  async function save(event: React.FormEvent) {
    event.preventDefault();
    const entry: NewEntry = {
      day,
      memo,
      draft: !posts,
      lines: lines.map((each) => ({
        account_id: each.account,
        direction: each.direction,
        amount: ungrouped(each.amount),
        rate: each.rate || null,
        // What was chosen for another account, before this one, is not said.
        cash_flow_type:
          offeredOf(accounts.find((of) => of.id === each.account)).find(([value]) => value === each.cashFlowType)?.[0] ??
          null,
      })),
    };
    if (await onType(entry)) {
      setMemo("");
      setLines([line(1, "debit"), line(2, "credit")]);
    }
  }

  return (
    <form onSubmit={save} aria-label="New entry" className="card space-y-3 p-4">
      <h2 className="text-sm font-semibold">New entry</h2>
      <div className="flex flex-wrap gap-2">
        <label className="flex flex-col gap-1 text-xs text-content-muted">
          Date
          <input type="date" required className="input py-1 text-sm" value={day} onChange={(e) => setDay(e.target.value)} />
        </label>
        <label className="flex min-w-48 flex-1 flex-col gap-1 text-xs text-content-muted">
          Memo
          <input
            required
            maxLength={500}
            className="input py-1 text-sm"
            placeholder="What it was"
            value={memo}
            onChange={(e) => setMemo(e.target.value)}
          />
        </label>
      </div>
      {lines.map((each, at) => {
        const chosen = accounts.find((of) => of.id === each.account);
        return (
          <fieldset key={each.key} className="flex flex-wrap gap-2">
            <legend className="sr-only">Line {at + 1}</legend>
            <select
              aria-label={`Account of line ${at + 1}`}
              required
              className="input min-w-0 flex-1 basis-full py-1 text-sm sm:basis-0"
              value={each.account}
              onChange={(e) => change(each.key, { account: e.target.value })}
            >
              <option value="" disabled>
                Account
              </option>
              {accounts.filter((of) => of.active).map((account) => (
                <option key={account.id} value={account.id}>
                  {accountLabel(account)}
                </option>
              ))}
            </select>
            <select
              aria-label={`Debit or credit of line ${at + 1}`}
              className="input py-1 text-sm"
              value={each.direction}
              onChange={(e) => change(each.key, { direction: e.target.value as Line["direction"] })}
            >
              <option value="debit">Debit</option>
              <option value="credit">Credit</option>
            </select>
            <input
              aria-label={`Amount of line ${at + 1}`}
              required
              inputMode="decimal"
              pattern={grouped(4)}
              className="input w-28 py-1 text-right text-sm"
              placeholder="0.00"
              value={each.amount}
              onChange={(e) => change(each.key, { amount: e.target.value })}
            />
            {chosen && chosen.currency !== base && (
              <input
                aria-label={`Exchange rate of line ${at + 1}`}
                inputMode="decimal"
                pattern="\d+(\.\d{1,6})?"
                className="input w-32 py-1 text-right text-sm"
                placeholder={`${base} for 1 ${chosen.currency}`}
                value={each.rate}
                onChange={(e) => change(each.key, { rate: e.target.value })}
              />
            )}
            {offeredOf(chosen).length > 0 && (
              <select
                aria-label={`Cash-flow type of line ${at + 1}`}
                className="input py-1 text-sm"
                value={each.cashFlowType}
                onChange={(e) => change(each.key, { cashFlowType: e.target.value as Line["cashFlowType"] })}
              >
                <option value="">Cash-flow type: not set</option>
                {offeredOf(chosen).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            )}
            {lines.length > 2 && (
              <button
                type="button"
                className="btn-secondary py-1 text-sm"
                aria-label={`Remove line ${at + 1}`}
                onClick={() => setLines((all) => all.filter((of) => of.key !== each.key))}
              >
                ×
              </button>
            )}
          </fieldset>
        );
      })}
      {error && <ErrorAlert message={error.message} />}
      <div className="flex flex-wrap justify-between gap-2">
        <button
          type="button"
          className="btn-secondary py-1 text-sm"
          onClick={() => setLines((all) => [...all, line(Math.max(...all.map((of) => of.key)) + 1, "debit")])}
        >
          Add line
        </button>
        <label className="ml-auto flex items-center gap-2 text-sm">
          <input type="checkbox" checked={posts} onChange={(e) => setPosts(e.target.checked)} />
          Post immediately
        </label>
        <button type="submit" disabled={saving} className="btn-primary py-1 text-sm">
          {saving ? "Booking…" : posts ? "Book entry" : "Save draft"}
        </button>
      </div>
    </form>
  );
}
