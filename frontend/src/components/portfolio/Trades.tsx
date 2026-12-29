// What a person bought and sold, in units: a statement lists the money of a trade and not the units.

import { useState } from "react";

import type { NewTrade, TradeList } from "@/lib/api/queries";
import { day, money, plain, signed } from "@/lib/format";

interface Props {
  trades: TradeList;
  disabled: boolean;
  onSave: (trade: NewTrade, saved: () => void) => void;
  onDelete: (id: string) => void;
}

const NOTHING_TYPED = { sell: false, symbol: "" };

export function Trades({ trades, disabled, onSave, onDelete }: Props) {
  // What the form says so far: a sale of what several accounts hold has to say which one sold.
  const [typed, setTyped] = useState(NOTHING_TYPED);
  const listed = trades.accounts.filter((of) => of.symbols.includes(typed.symbol));
  const sellers = listed.length > 0 ? listed : trades.accounts;
  return (
    <section aria-label="Trades" className="card">
      <h2 className="border-b px-4 py-2 text-sm font-semibold">Trades and cost basis</h2>
      {trades.open.length > 0 && (
        <ul aria-label="Open lots" className="divide-y border-b bg-surface-muted">
          {trades.open.map((of) => (
            <li key={`${of.symbol} ${of.currency}`} className="flex justify-between gap-3 px-4 py-2 text-sm">
              <span className="min-w-0 break-words">
                {of.symbol} · {plain(of.units)} units held since {day(of.since)}
              </span>
              <span className="shrink-0 tabular-nums">Cost {money(of.cost, of.currency)}</span>
            </li>
          ))}
        </ul>
      )}
      {trades.items.length === 0 && <p className="px-4 py-2 text-sm text-content-muted">No trade is typed yet.</p>}
      <ul aria-label="Typed trades" className="divide-y">
        {trades.items.map((of) => (
          <li key={of.id} className="space-y-1 px-4 py-3 text-sm">
            <p className="flex items-start justify-between gap-3">
              <span className="min-w-0 break-words">
                <span className="font-medium">
                  {of.side === "BUY" ? "Bought" : "Sold"} {plain(of.units)} {of.symbol}
                </span>
                <span className="block text-xs text-content-muted">
                  {day(of.day)} · at {plain(of.price)} {of.currency}
                  {Number(of.fees) !== 0 && ` · fees ${money(of.fees, of.currency)}`}
                  {of.side === "SELL" && ` · ${of.method}`}
                  {trades.accounts.filter((account) => account.id === of.account_id).map((account) => ` · ${account.name}`)}
                </span>
              </span>
              <span className="shrink-0 tabular-nums">{money(of.amount, of.currency)}</span>
            </p>
            <p className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-content-muted">
                {of.side === "BUY" ? null : of.gain === null || of.cost === null ? (
                  "More sold than is recorded as bought: the gain is not known"
                ) : (
                  <>
                    Cost {money(of.cost, of.currency)}, gain {signed(of.gain, of.currency)}
                    {!of.in_reports && Number(of.gain) !== 0 && " (the books have no such money: no report has it)"}
                  </>
                )}
              </span>
              <button
                type="button"
                disabled={disabled}
                onClick={() => onDelete(of.id)}
                aria-label={`Delete the trade of ${of.symbol} of ${day(of.day)}`}
                className="text-status-error hover:underline"
              >
                Delete
              </button>
            </p>
          </li>
        ))}
      </ul>
      <form
        aria-label="Record a trade"
        className="grid grid-cols-2 gap-2 border-t px-4 py-3 text-sm sm:grid-cols-4"
        onSubmit={(event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const said = Object.fromEntries(new FormData(form)) as Record<string, string>;
          const trade = { ...(said as unknown as NewTrade), currency: said.currency.toUpperCase() };
          onSave({ ...trade, fees: said.fees || "0", account_id: said.account_id || null }, () => {
            form.reset();
            setTyped(NOTHING_TYPED);
          });
        }}
        onChange={(event) => {
          const said = new FormData(event.currentTarget);
          setTyped({ sell: said.get("side") === "SELL", symbol: String(said.get("symbol") ?? "").toUpperCase() });
        }}
      >
        {/* Locked while it is saved: the reset that follows must not clear what is typed meanwhile. */}
        <fieldset disabled={disabled} className="contents">
          <label className="grid gap-1">
            <span className="text-xs text-content-muted">Side</span>
            <select name="side" className="input">
              <option value="BUY">Buy</option>
              <option value="SELL">Sell</option>
            </select>
          </label>
          <label className="grid gap-1">
            <span className="text-xs text-content-muted">Security</span>
            <input name="symbol" required maxLength={200} className="input uppercase" />
          </label>
          <label className="grid gap-1">
            <span className="text-xs text-content-muted">Day</span>
            <input type="date" name="day" required className="input" />
          </label>
          <label className="grid gap-1">
            <span className="text-xs text-content-muted">Units</span>
            <input name="units" required inputMode="decimal" pattern="\d+(\.\d{1,6})?" className="input" />
          </label>
          <label className="grid gap-1">
            <span className="text-xs text-content-muted">Price of one</span>
            <input name="price" required inputMode="decimal" pattern="\d+(\.\d{1,8})?" className="input" />
          </label>
          <label className="grid gap-1">
            <span className="text-xs text-content-muted">Currency</span>
            <input name="currency" required maxLength={3} className="input uppercase" />
          </label>
          <label className="grid gap-1">
            <span className="text-xs text-content-muted">Fees</span>
            <input name="fees" inputMode="decimal" pattern="\d+(\.\d{1,4})?" placeholder="0" className="input" />
          </label>
          <label className="grid gap-1">
            <span className="text-xs text-content-muted">A sale takes</span>
            <select name="method" className="input">
              <option value="FIFO">The oldest first (FIFO)</option>
              <option value="LIFO">The newest first (LIFO)</option>
              <option value="AvgCost">At the average cost</option>
            </select>
          </label>
          {typed.sell && trades.accounts.length > 0 && (
            <label className="col-span-2 grid gap-1">
              <span className="text-xs text-content-muted">Sold from</span>
              <select name="account_id" required={listed.length > 1} className="input">
                <option value="">{listed.length > 1 ? "Which account?" : "Not said"}</option>
                {sellers.map((of) => (
                  <option key={of.id} value={of.id}>
                    {of.name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button type="submit" className="btn-primary col-span-full">
            Save trade
          </button>
        </fieldset>
      </form>
    </section>
  );
}
