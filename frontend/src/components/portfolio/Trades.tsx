// What a person bought and sold, in units: a statement lists the money of a trade and not the units.

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { grouped, ungrouped } from "@/lib/amount";
import type { Account, NewTrade, TradeList } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { useNames } from "@/lib/names";
import { money, plain, signed } from "@/lib/format";

interface Props {
  trades: TradeList;
  accounts: Account[];
  disabled: boolean;
  onSave: (trade: NewTrade, saved: () => void) => void;
  onDelete: (trade: TradeList["items"][number]) => void;
  /** Which units the sales of a holding take from now on, and so took. */
  onMethod: (symbol: string, method: Method) => void;
  /** Whether a movement of the books is the payment of a trade. */
  onPayment: (trade: string, entry: string, same: boolean) => void;
}

type Method = NonNullable<NewTrade["method"]>;

const METHODS = ["FIFO", "LIFO", "AvgCost"] as const;

interface FormProps {
  /** The accounts that hold securities: a trade can say which one bought or sold. */
  held: TradeList["accounts"];
  /** All accounts: those that hold money can have paid for the trade, or received it. */
  accounts: Account[];
  disabled: boolean;
  onSave: (trade: NewTrade, saved: () => void) => void;
  /** What the form starts from: the security whose page it is on, or a trade that is changed. */
  of?: Partial<NewTrade>;
  className?: string;
}

/** A purchase or a sale, as a person types it. */
export function TradeForm({ held, accounts, disabled, onSave, of, className = "" }: FormProps) {
  const names = useNames();
  const t = useTranslations("wealth.trades");
  // What the form says so far: a sale of what several accounts hold has to say which one sold.
  const start = { sell: of?.side === "SELL", symbol: of?.symbol ?? "", currency: of?.currency ?? "" };
  const [typed, setTyped] = useState(start);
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
      aria-label={t("record")}
      className={`grid grid-cols-2 gap-2 text-sm sm:grid-cols-4 ${className}`}
      onSubmit={(event) => {
        event.preventDefault();
        const said = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
        const trade = { ...(said as unknown as NewTrade), currency: said.currency.toUpperCase() };
        const numbers = { units: ungrouped(said.units), price: ungrouped(said.price) || null, fees: ungrouped(said.fees) || "0" };
        const named = { account_id: said.account_id || null, cash_account_id: said.cash_account_id || null };
        onSave({ ...trade, ...numbers, ...named }, () => {
          setSaved((count) => count + 1);
          setTyped(start);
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
          <span className="text-xs text-content-muted">{t("side")}</span>
          <select name="side" defaultValue={of?.side} className="input">
            <option value="BUY">{t("buy")}</option>
            <option value="SELL">{t("sell")}</option>
          </select>
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t("security")}</span>
          <input name="symbol" required maxLength={200} defaultValue={of?.symbol} className="input uppercase" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t("day")}</span>
          <input type="date" name="day" required defaultValue={of?.day} className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t("units")}</span>
          <input name="units" required inputMode="decimal" pattern={grouped(6)} defaultValue={of?.units} className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t("price")}</span>
          <input name="price" inputMode="decimal" pattern={grouped(8)} placeholder={t("dayPrice")} defaultValue={of?.price ?? ""} className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t("currency")}</span>
          <input name="currency" required maxLength={3} defaultValue={of?.currency} className="input uppercase" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t("fees")}</span>
          <input name="fees" inputMode="decimal" pattern={grouped(4)} placeholder="0" defaultValue={of?.fees} className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t("saleTakes")}</span>
          <select name="method" defaultValue={of?.method} className="input">
            {METHODS.map((method) => (
              <option key={method} value={method}>
                {t(`method.${method}`)}
              </option>
            ))}
          </select>
        </label>
        {held.length > 0 && (
          <label className="col-span-2 grid grid-cols-1 gap-1">
            <span className="text-xs text-content-muted">{typed.sell ? t("soldFrom") : t("boughtInto")}</span>
            <select name="account_id" defaultValue={of?.account_id ?? ""} required={listed.length > 1} className="input">
              <option value="">{listed.length > 1 ? t("whichAccount") : t("notSaid")}</option>
              {holders.map((of) => (
                <option key={of.id} value={of.id}>
                  {names.account(of.name)}
                </option>
              ))}
            </select>
          </label>
        )}
        <label className="col-span-2 grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{typed.sell ? t("receivedIn") : t("paidFrom")}</span>
          <select name="cash_account_id" defaultValue={of?.cash_account_id ?? ""} className="input">
            <option value="">{t("asStatement")}</option>
            {paying.map((of) => (
              <option key={of.id} value={of.id}>
                {names.account(of.name)}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" className="btn-primary col-span-full">
          {t("save")}
        </button>
      </fieldset>
    </form>
  );
}

export function Trades({ trades, accounts, disabled, onSave, onDelete, onMethod, onPayment }: Props) {
  const names = useNames();
  const t = useTranslations("wealth.trades");
  const dates = useDates();
  // The method of a holding is that of its sales; none where they differ. A holding without a sale has no use for one.
  const methodOf = (symbol: string) => {
    const said = new Set(trades.items.filter((of) => of.symbol === symbol && of.side === "SELL").map((of) => of.method));
    return said.size === 0 ? undefined : said.size === 1 ? [...said][0] : "";
  };
  return (
    <section aria-label={t("label")} className="card">
      <h2 className="border-b px-4 py-2 text-sm font-semibold">{t("title")}</h2>
      {trades.open.length > 0 && (
        <ul aria-label={t("openLots")} className="divide-y border-b bg-surface-muted">
          {trades.open.map((of) => {
            const method = methodOf(of.symbol);
            return (
              <li key={`${of.symbol} ${of.currency}`} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 px-4 py-2 text-sm">
                <span className="min-w-0 flex-1 break-words">
                  {t("heldSince", { symbol: of.symbol, units: plain(of.units), day: dates.day(of.since) })}
                </span>
                <span className="shrink-0 tabular-nums">{t("cost", { amount: money(of.cost, of.currency) })}</span>
                {method !== undefined && (
                  <label className="flex w-full items-center gap-2 text-xs text-content-muted">
                    <span>{t("basisOf", { symbol: of.symbol })}</span>
                    <select
                      value={method}
                      disabled={disabled}
                      onChange={(event) => onMethod(of.symbol, event.target.value as Method)}
                      className="input py-1"
                    >
                      {method === "" && (
                        <option value="" disabled>
                          {t("perSale")}
                        </option>
                      )}
                      {METHODS.map((value) => (
                        <option key={value} value={value}>
                          {t(`method.${value}`)}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {trades.items.length === 0 && <p className="px-4 py-2 text-sm text-content-muted">{t("none")}</p>}
      <ul aria-label={t("typed")} className="divide-y">
        {trades.items.map((of) => (
          <li key={of.id} className="space-y-1 px-4 py-3 text-sm">
            <p className="flex items-start justify-between gap-3">
              <span className="min-w-0 break-words">
                <span className="font-medium">
                  {t(of.side === "BUY" ? "bought" : "sold", { units: plain(of.units), symbol: of.symbol })}
                </span>
                <span className="block text-xs text-content-muted">
                  {dates.day(of.day)} · {t(of.price_stated ? "at" : "atDayPrice", { price: plain(of.price), currency: of.currency })}
                  {Number(of.fees) !== 0 && ` · ${t("withFees", { amount: money(of.fees, of.currency) })}`}
                  {of.side === "SELL" && ` · ${t(`methodName.${of.method}`)}`}
                  {trades.accounts.filter((account) => account.id === of.account_id).map((account) => ` · ${names.account(account.name)}`)}
                  {accounts
                    .filter((account) => account.id === of.cash_account_id)
                    .map(
                      (account) =>
                        ` · ${t(of.side === "BUY" ? "paidFromAccount" : "receivedInAccount", { account: names.account(account.name) })}`,
                    )}
                </span>
              </span>
              <span className="shrink-0 tabular-nums">{money(of.amount, of.currency)}</span>
            </p>
            {of.had && (
              <p className="text-xs">
                <span className="badge-muted">{t("had")}</span>
              </p>
            )}
            {of.to_reconcile && (
              <p className="flex flex-wrap items-center gap-2 text-xs text-content-muted">
                <span className="badge-warning">{t("toReconcile")}</span>
                {of.payment
                  ? t("mayBePaid", { day: dates.day(of.payment.day), memo: of.payment.memo, amount: money(of.payment.amount, of.currency) })
                  : t("noMoney")}
              </p>
            )}
            {of.judged && of.payment && (
              <p className="text-xs text-content-muted">
                {t("judged", { why: of.judged })}{" "}
                <Link href={`/transactions/${of.payment.entry_id}`} className="text-accent hover:underline">
                  {of.payment.memo}
                </Link>
              </p>
            )}
            {of.payment && (of.to_reconcile || of.judged) && (
              <p className="flex flex-wrap gap-2">
                {of.to_reconcile && (
                  <button type="button" disabled={disabled} className="btn-secondary py-1 text-xs" onClick={() => onPayment(of.id, of.payment!.entry_id, true)}>
                    {t("samePayment")}
                  </button>
                )}
                <button type="button" disabled={disabled} className="btn-secondary py-1 text-xs" onClick={() => onPayment(of.id, of.payment!.entry_id, false)}>
                  {t("otherPayment")}
                </button>
              </p>
            )}
            <p className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-content-muted">
                {of.side === "BUY" ? null : of.gain === null || of.cost === null ? (
                  t("gainUnknown")
                ) : (
                  <>
                    {t("result", { cost: money(of.cost, of.currency), gain: signed(of.gain, of.currency) })}
                    {!of.in_reports && Number(of.gain) !== 0 && ` ${t("notInReports")}`}
                  </>
                )}
              </span>
              <button
                type="button"
                disabled={disabled}
                onClick={() => onDelete(of)}
                aria-label={t("deleteOf", { symbol: of.symbol, day: dates.day(of.day) })}
                className="text-status-error hover:underline"
              >
                {t("delete")}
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
