import { useTranslations } from "next-intl";
import { useState } from "react";

import { ErrorAlert } from "@/components/ui";
import { grouped, ungrouped } from "@/lib/amount";
import type { Account, NewEntry } from "@/lib/api/queries";

import { useAccountLabel } from "./accountLabel";

interface Line {
  key: number;
  account: string;
  direction: "debit" | "credit";
  amount: string;
  rate: string;
}

const line = (key: number, direction: Line["direction"]): Line => ({
  key,
  account: "",
  direction,
  amount: "",
  rate: "",
});

/** The choice of a line whose account nobody has said: the server books it as to confirm. */
const UNSAID = "unsaid";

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
  const accountLabel = useAccountLabel();
  const t = useTranslations("transactions");
  const [day, setDay] = useState(today);
  const [memo, setMemo] = useState("");
  const [lines, setLines] = useState<Line[]>([line(1, "debit"), line(2, "credit")]);
  const [posts, setPosts] = useState(true);
  const [monthOnly, setMonthOnly] = useState(false);
  const change = (key: number, to: Partial<Line>) =>
    setLines((all) => all.map((each) => (each.key === key ? { ...each, ...to } : each)));

  async function save(event: React.FormEvent) {
    event.preventDefault();
    const entry: NewEntry = {
      day,
      month_only: monthOnly,
      memo,
      draft: !posts,
      lines: lines.map((each) => ({
        account_id: each.account === UNSAID ? null : each.account,
        direction: each.direction,
        amount: ungrouped(each.amount),
        rate: each.rate || null,
      })),
    };
    if (await onType(entry)) {
      setMemo("");
      setLines([line(1, "debit"), line(2, "credit")]);
    }
  }

  return (
    <form onSubmit={save} aria-label={t("journal.form.title")} className="card p-4">
      {/* What is typed while an entry is on its way would be cleared with it: nothing is typed then. */}
      <fieldset disabled={saving} className="min-w-0 space-y-3">
        <h2 className="text-sm font-semibold">{t("journal.form.title")}</h2>
        <div className="flex flex-wrap gap-2">
          <label className="flex flex-col gap-1 text-xs text-content-muted">
            {t("common.date")}
            {monthOnly ? (
              <input
                type="month"
                required
                className="input py-1 text-sm"
                value={day.slice(0, 7)}
                onChange={(e) => setDay(e.target.value && `${e.target.value}-01`)}
              />
            ) : (
              <input type="date" required className="input py-1 text-sm" value={day} onChange={(e) => setDay(e.target.value)} />
            )}
          </label>
          <label className="flex items-center gap-1.5 self-end py-1.5 text-xs text-content-muted">
            <input type="checkbox" checked={monthOnly} onChange={(e) => setMonthOnly(e.target.checked)} />
            {t("journal.form.monthOnly")}
          </label>
          <label className="flex min-w-48 flex-1 flex-col gap-1 text-xs text-content-muted">
            {t("journal.form.memo")}
            <input
              required
              maxLength={500}
              className="input py-1 text-sm"
              placeholder={t("journal.form.memoHint")}
              value={memo}
              onChange={(e) => setMemo(e.target.value)}
            />
          </label>
        </div>
        {lines.map((each, at) => {
          const chosen = accounts.find((of) => of.id === each.account);
          return (
            <fieldset key={each.key} className="flex min-w-0 flex-wrap gap-2">
              <legend className="sr-only">{t("journal.form.line", { line: at + 1 })}</legend>
              <select
                aria-label={t("journal.form.lineAccount", { line: at + 1 })}
                required
                className="input min-w-0 flex-1 basis-full py-1 text-sm sm:basis-0"
                value={each.account}
                onChange={(e) => change(each.key, { account: e.target.value })}
              >
                <option value="" disabled>
                  {t("journal.form.account")}
                </option>
                <option value={UNSAID}>{t("journal.form.unsaid")}</option>
                {/* What is unexplained is worked out: nobody types on it. */}
                {accounts.filter((of) => of.active && of.nature !== "unexplained").map((account) => (
                  <option key={account.id} value={account.id}>
                    {accountLabel(account)}
                  </option>
                ))}
              </select>
              <select
                aria-label={t("journal.form.lineDirection", { line: at + 1 })}
                className="input py-1 text-sm"
                value={each.direction}
                onChange={(e) => change(each.key, { direction: e.target.value as Line["direction"] })}
              >
                <option value="debit">{t("journal.form.debit")}</option>
                <option value="credit">{t("journal.form.credit")}</option>
              </select>
              <input
                aria-label={t("journal.form.lineAmount", { line: at + 1 })}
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
                  aria-label={t("journal.form.lineRate", { line: at + 1 })}
                  inputMode="decimal"
                  pattern="\d+(\.\d{1,6})?"
                  className="input w-32 py-1 text-right text-sm"
                  placeholder={t("journal.form.rateHint", { base, currency: chosen.currency })}
                  value={each.rate}
                  onChange={(e) => change(each.key, { rate: e.target.value })}
                />
              )}
              {lines.length > 2 && (
                <button
                  type="button"
                  className="btn-secondary py-1 text-sm"
                  aria-label={t("journal.form.removeLine", { line: at + 1 })}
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
            {t("journal.form.addLine")}
          </button>
          <label className="ml-auto flex items-center gap-2 text-sm">
            <input type="checkbox" checked={posts} onChange={(e) => setPosts(e.target.checked)} />
            {t("journal.form.postNow")}
          </label>
          <button type="submit" disabled={saving} className="btn-primary py-1 text-sm">
            {saving ? t("journal.form.booking") : posts ? t("journal.form.book") : t("journal.form.saveDraft")}
          </button>
        </div>
      </fieldset>
    </form>
  );
}
