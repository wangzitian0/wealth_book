// The closes that price a thing, day by day, and a person's own close of a day: a new one, or one that changes what a
// day says. A price of a security and a rate of a currency are typed the same way.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { grouped, ungrouped } from "@/lib/amount";
import { useDates } from "@/lib/dates";
import { plain } from "@/lib/format";
import { today } from "@/lib/period";

export interface Close {
  day: string;
  value: string;
  currency?: string;
  source: string;
  /** A person set it, and it can be taken back. */
  removable?: boolean;
}

interface Props {
  /** The form, as it is called: what it sets a close of. */
  label: string;
  rows: Close[];
  /** What the button that opens the form says, and what a value is of. */
  add: string;
  valueLabel: string;
  /** The currency of a price, which can be another; none for a rate, whose currency is that of its page. */
  currency?: string;
  /** What the column of the values is headed, where `valueLabel` is too long for it. */
  column?: string;
  /** The decimals that a value can have. */
  places?: number;
  disabled: boolean;
  /** The rows are being read again: none is changed until they are, as the form would start from what it was. */
  reading: boolean;
  /** Take back what a person set for a day: offered while such a day is changed. */
  remove?: { label: string; run: (day: string, removed: () => void) => void };
  onSave: (close: { day: string; value: string; currency: string }, saved: () => void) => void;
}

export function Closes({ label, rows, add, valueLabel, currency, column, places = 8, disabled, reading, remove, onSave }: Props) {
  const t = useTranslations("wealth.closes");
  const dates = useDates();
  // What the form starts from: a row that is changed, or a new day.
  const [typed, setTyped] = useState<{ day: string; value: string; currency: string }>();
  const field = "flex min-w-0 flex-col gap-1 text-xs text-content-muted";
  return (
    <div className="space-y-2">
      {typed ? (
        <form
          aria-label={label}
          className="card grid grid-cols-2 gap-3 p-3 text-sm"
          onSubmit={(event) => {
            event.preventDefault();
            const said = { ...typed, value: ungrouped(typed.value), currency: typed.currency.toUpperCase() };
            onSave(said, () => setTyped(undefined));
          }}
        >
          <fieldset disabled={disabled} className="contents">
            <label className={field}>
              {t("day")}
              <input
                type="date"
                required
                max={today()}
                className="input py-1 text-sm"
                value={typed.day}
                onChange={(e) => setTyped({ ...typed, day: e.target.value })}
              />
            </label>
            <label className={field}>
              {valueLabel}
              <input
                required
                inputMode="decimal"
                pattern={grouped(places)}
                className="input py-1 text-right text-sm"
                value={typed.value}
                onChange={(e) => setTyped({ ...typed, value: e.target.value })}
              />
            </label>
            {currency !== undefined && (
              <label className={field}>
                {t("currency")}
                <input
                  required
                  maxLength={3}
                  className="input py-1 text-sm uppercase"
                  value={typed.currency}
                  onChange={(e) => setTyped({ ...typed, currency: e.target.value })}
                />
              </label>
            )}
            {remove && rows.some((row) => row.removable && row.day === typed.day) && (
              <button
                type="button"
                className="btn-danger col-span-2 py-1.5 text-sm"
                onClick={() => remove.run(typed.day, () => setTyped(undefined))}
              >
                {remove.label}
              </button>
            )}
            <div className="col-span-2 flex gap-2">
              <button type="submit" className="btn-primary flex-1 py-1.5 text-sm">
                {t("save")}
              </button>
              <button type="button" className="btn-secondary py-1.5 text-sm" onClick={() => setTyped(undefined)}>
                {t("cancel")}
              </button>
            </div>
          </fieldset>
        </form>
      ) : (
        <button
          type="button"
          className="btn-secondary w-full py-1.5 text-sm"
          onClick={() => setTyped({ day: today(), value: "", currency: currency ?? "" })}
        >
          ＋ {add}
        </button>
      )}
      {rows.length === 0 ? (
        <p className="card px-4 py-3 text-sm text-content-muted">{t("none")}</p>
      ) : (
        <table className="card w-full text-sm">
          <thead>
            <tr className="border-b text-xs text-content-muted">
              <th className="px-3 py-2 text-left font-normal">{t("day")}</th>
              <th className="px-3 py-2 text-right font-normal">{column ?? valueLabel}</th>
              <th className="px-3 py-2 text-right font-normal">{t("source")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((of, index) => (
              <tr key={index} className="border-b last:border-0">
                <td className="px-3 py-2">{dates.day(of.day)}</td>
                <td className="px-3 py-2 text-right tabular-nums">
                  {of.currency ? `${of.currency} ` : ""}
                  {plain(of.value)}
                </td>
                <td className="px-3 py-2 text-right text-content-muted">
                  {of.source} ·{" "}
                  <button
                    type="button"
                    disabled={reading}
                    aria-label={t("changeOf", { day: dates.day(of.day) })}
                    className="text-accent hover:underline"
                    onClick={() => setTyped({ day: of.day, value: plain(of.value), currency: of.currency ?? currency ?? "" })}
                  >
                    {t("change")}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
