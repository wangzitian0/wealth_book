// A total: what a person remembers an account changed by over months that no statement says. What the entries in those
// months do not say of it is unexplained.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ErrorAlert } from "@/components/ui";
import { grouped, ungrouped } from "@/lib/amount";
import { type Account, useNotedTotals, useNoteTotal, useVoidTotal } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { signed } from "@/lib/format";

/** An account that can hold or owe money, as a total is noted of. */
const takesTotal = (of: Account) =>
  of.active && (of.type === "asset" || of.type === "liability") && !["in_transit", "outside", "investment", "fund"].includes(of.nature ?? "");

export function Totals({ accounts }: { accounts: Account[] }) {
  const t = useTranslations("transactions");
  const dates = useDates();
  const totals = useNotedTotals();
  const noting = useNoteTotal();
  const voiding = useVoidTotal();
  const [account, setAccount] = useState("");
  const [first, setFirst] = useState("");
  const [last, setLast] = useState("");
  const [change, setChange] = useState("");
  const chosen = accounts.find((of) => of.id === account);
  const names = new Map(accounts.map((of) => [of.id, of.name]));
  const failed = totals.error ?? noting.error ?? voiding.error;

  async function save(event: React.FormEvent) {
    event.preventDefault();
    const total = { account_id: account, first_month: first, last_month: last || null, change: ungrouped(change) };
    await noting.mutateAsync(total).then(
      () => setChange(""),
      () => undefined,
    );
  }

  return (
    <section aria-label={t("journal.totals.title")} className="card space-y-3 p-4">
      <h2 className="text-sm font-semibold">{t("journal.totals.title")}</h2>
      <p className="text-xs text-content-muted">{t("journal.totals.help")}</p>
      <form onSubmit={save} aria-label={t("journal.totals.title")} className="flex flex-wrap items-end gap-2">
        <label className="flex min-w-0 flex-1 basis-full flex-col gap-1 text-xs text-content-muted sm:basis-0">
          {t("journal.totals.account")}
          <select required className="input py-1 text-sm" value={account} onChange={(e) => setAccount(e.target.value)}>
            <option value="" disabled>
              {t("journal.totals.chooseAccount")}
            </option>
            {accounts.filter(takesTotal).map((of) => (
              <option key={of.id} value={of.id}>
                {of.name} ({of.currency})
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs text-content-muted">
          {t("journal.totals.first")}
          <input type="month" required className="input py-1 text-sm" value={first} onChange={(e) => setFirst(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1 text-xs text-content-muted">
          {t("journal.totals.last")}
          <input type="month" min={first} className="input py-1 text-sm" value={last} onChange={(e) => setLast(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1 text-xs text-content-muted">
          {chosen?.type === "liability" ? t("journal.totals.owedChange") : t("journal.totals.change")}
          <input
            required
            inputMode="decimal"
            pattern={`-?${grouped(2)}`}
            className="input w-32 py-1 text-right text-sm"
            placeholder="-1000.00"
            value={change}
            onChange={(e) => setChange(e.target.value)}
          />
        </label>
        <button type="submit" disabled={noting.isPending} className="btn-primary py-1 text-sm">
          {t("journal.totals.save")}
        </button>
      </form>
      {failed && <ErrorAlert message={failed.message} />}
      {(totals.data ?? []).length > 0 && (
        <ul aria-label={t("journal.totals.noted")} className="divide-y border-t">
          {totals.data?.map((of) => (
            <li key={of.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
              <span className="min-w-0 break-words">
                {names.get(of.account_id)} · {dates.month(of.first_month)}
                {of.last_month !== of.first_month && `—${dates.month(of.last_month)}`}
                <span className="block text-xs text-content-muted">
                  {of.used ? t("journal.totals.unexplained", { amount: signed(of.unexplained, of.currency) }) : t("journal.totals.unused")}
                </span>
              </span>
              <span className="flex items-center gap-3">
                <span className="tabular-nums">{signed(of.change, of.currency)}</span>
                <button
                  type="button"
                  disabled={voiding.isPending}
                  className="btn-secondary py-1 text-xs"
                  onClick={() => voiding.mutate(of.id)}
                >
                  {t("journal.totals.delete")}
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
