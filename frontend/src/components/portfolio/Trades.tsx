// What a person bought and sold, in units: a statement lists the money of a trade and not the units.

import { useState } from "react";

import { grouped, ungrouped } from "@/lib/amount";
import type { Account, NewTrade, TradeList } from "@/lib/api/queries";
import { day, money, plain, signed } from "@/lib/format";

interface Props {
  trades: TradeList;
  accounts: Account[];
  disabled: boolean;
  onSave: (trade: NewTrade, saved: () => void) => void;
  onDelete: (trade: TradeList["items"][number]) => void;
}

const NOTHING_TYPED = { sell: false, symbol: "", currency: "" };

interface FormProps {
  /** The accounts that hold securities: a trade can say which one bought or sold. */
  held: TradeList["accounts"];
  /** All accounts: those that hold money can have paid for the trade, or received it. */
  accounts: Account[];
  disabled: boolean;
  onSave: (trade: NewTrade, saved: () => void) => void;
  className?: string;
}

/** A purchase or a sale, as a person types it. */
export function TradeForm({ held, accounts, disabled, onSave, className = "" }: FormProps) {
  // What the form says so far: a sale of what several accounts hold has to say which one sold.
  const [typed, setTyped] = useState(NOTHING_TYPED);
  // A form of its own after each save: what a reset leaves behind would not be heard when it is typed again.
  const [saved, setSaved] = useState(0);
  const listed = held.filter((of) => of.symbols.includes(typed.symbol));
  const holders = listed.length > 0 ? listed : held;
  // Money can have moved on an account that holds money, in the currency of the trade.
  const paying = accounts.filter(
    (of) => (of.nature === "bank" || of.nature === "card") && of.currency === typed.currency,
  );
  return (
    <form
      key={saved}
      aria-label="Record a trade"
      className={`grid grid-cols-2 gap-2 text-sm sm:grid-cols-4 ${className}`}
      onSubmit={(event) => {
        event.preventDefault();
        const said = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
        const trade = { ...(said as unknown as NewTrade), currency: said.currency.toUpperCase() };
        const numbers = { units: ungrouped(said.units), price: ungrouped(said.price), fees: ungrouped(said.fees) || "0" };
        const named = { account_id: said.account_id || null, cash_account_id: said.cash_account_id || null };
        onSave({ ...trade, ...numbers, ...named }, () => {
          setSaved((count) => count + 1);
          setTyped(NOTHING_TYPED);
        });
      }}
      onChange={(event) => {
        const said = new FormData(event.currentTarget);
        const upper = (name: string) => String(said.get(name) ?? "").toUpperCase();
        setTyped({ sell: said.get("side") === "SELL", symbol: upper("symbol"), currency: upper("currency") });
      }}
    >
      {/* `grid-cols-1` on a label: its column is as wide as its cell, not as wide as the control would like to be. */}
      {/* Locked while it is saved: the reset that follows must not clear what is typed meanwhile. */}
      <fieldset disabled={disabled} className="contents">
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Side</span>
          <select name="side" className="input">
            <option value="BUY">Buy</option>
            <option value="SELL">Sell</option>
          </select>
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Security</span>
          <input name="symbol" required maxLength={200} className="input uppercase" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Day</span>
          <input type="date" name="day" required className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Units</span>
          <input name="units" required inputMode="decimal" pattern={grouped(6)} className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Price of one</span>
          <input name="price" required inputMode="decimal" pattern={grouped(8)} className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Currency</span>
          <input name="currency" required maxLength={3} className="input uppercase" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Fees</span>
          <input name="fees" inputMode="decimal" pattern={grouped(4)} placeholder="0" className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">A sale takes</span>
          <select name="method" className="input">
            <option value="FIFO">The oldest first (FIFO)</option>
            <option value="LIFO">The newest first (LIFO)</option>
            <option value="AvgCost">At the average cost</option>
          </select>
        </label>
        {held.length > 0 && (
          <label className="col-span-2 grid grid-cols-1 gap-1">
            <span className="text-xs text-content-muted">{typed.sell ? "Sold from" : "Bought into"}</span>
            <select name="account_id" required={listed.length > 1} className="input">
              <option value="">{listed.length > 1 ? "Which account?" : "Not said"}</option>
              {holders.map((of) => (
                <option key={of.id} value={of.id}>
                  {of.name}
                </option>
              ))}
            </select>
          </label>
        )}
        <label className="col-span-2 grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{typed.sell ? "Money received in" : "Money paid from"}</span>
          <select name="cash_account_id" className="input">
            <option value="">As a statement says</option>
            {paying.map((of) => (
              <option key={of.id} value={of.id}>
                {of.name}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" className="btn-primary col-span-full">
          Save trade
        </button>
      </fieldset>
    </form>
  );
}

export function Trades({ trades, accounts, disabled, onSave, onDelete }: Props) {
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
                  {accounts
                    .filter((account) => account.id === of.cash_account_id)
                    .map((account) => ` · ${of.side === "BUY" ? "paid from" : "received in"} ${account.name}`)}
                </span>
              </span>
              <span className="shrink-0 tabular-nums">{money(of.amount, of.currency)}</span>
            </p>
            {of.to_confirm && (
              <p className="flex flex-wrap items-center gap-2 text-xs text-content-muted">
                <span className="badge-warning">To confirm</span>
                Its money is in no file and no entry, and no list of that day or later says what is held: it changes no
                holding and no money. Upload the statement, or type it again with the account that the money moved on.
              </p>
            )}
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
                onClick={() => onDelete(of)}
                aria-label={`Delete the trade of ${of.symbol} of ${day(of.day)}`}
                className="text-status-error hover:underline"
              >
                Delete
              </button>
            </p>
          </li>
        ))}
      </ul>
      <TradeForm
        held={trades.accounts}
        accounts={accounts}
        disabled={disabled}
        onSave={onSave}
        className="border-t px-4 py-3"
      />
    </section>
  );
}
