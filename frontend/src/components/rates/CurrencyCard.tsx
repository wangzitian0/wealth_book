// One currency of the rates page: what prices today, who uses it, its closes, and the box that sets a day's close.

import { useTranslations } from "next-intl";

import { grouped, ungrouped } from "@/lib/amount";
import type { ExchangeRates, NewRate } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { plain } from "@/lib/format";
import { today } from "@/lib/period";

interface Props {
  of: ExchangeRates["items"][number];
  /** The base currency: a rate is how much of it one unit of the currency is. */
  base: string;
  disabled: boolean;
  onSave: (rate: NewRate, saved: () => void) => void;
}

export function CurrencyCard({ of, base, disabled, onSave }: Props) {
  const t = useTranslations("wealth.rates");
  const dates = useDates();
  const source = (stated: boolean) => t(stated ? "typed" : "fetched");
  return (
    <section aria-label={of.currency} className="card p-4 text-sm">
      <h2 className="flex items-baseline justify-between gap-3 text-base font-semibold">
        <span>{of.currency}</span>
        {of.current && (
          <span className="tabular-nums">
            {plain(of.current.rate)} {base}
          </span>
        )}
      </h2>
      <p className="text-xs text-content-muted">
        {of.current
          ? t("current", { day: dates.day(of.current.day), source: source(of.current.stated) })
          : t("noClose", { currency: of.currency })}
      </p>
      {of.used_by.length > 0 && (
        <p className="text-xs text-content-muted">{t("usedBy", { list: of.used_by.join(t("separator")) })}</p>
      )}
      <form
        aria-label={t("setFor", { currency: of.currency })}
        className="mt-3 flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const said = Object.fromEntries(new FormData(form)) as Record<string, string>;
          onSave({ currency: of.currency, day: said.day, rate: ungrouped(said.rate) }, () => form.reset());
        }}
      >
        <fieldset disabled={disabled} className="contents">
          <label className="grid gap-1">
            <span className="text-xs text-content-muted">{t("day")}</span>
            <input type="date" name="day" required max={today()} defaultValue={of.current?.day} className="input" />
          </label>
          <label className="grid gap-1">
            <span className="text-xs text-content-muted">{t("oneUnit", { currency: of.currency, base })}</span>
            <input name="rate" required inputMode="decimal" pattern={grouped(6)} className="input w-32" />
          </label>
          <button type="submit" className="btn-secondary">
            {t("save")}
          </button>
        </fieldset>
      </form>
      {of.closes.length > 0 && (
        <details className="mt-3">
          <summary className="cursor-pointer font-medium">{t("closes")}</summary>
          <table className="mt-2 w-full">
            <thead>
              <tr className="text-xs text-content-muted">
                <th className="text-left font-normal">{t("day")}</th>
                <th className="text-right font-normal">{base}</th>
                <th className="text-right font-normal">{t("source")}</th>
              </tr>
            </thead>
            <tbody>
              {of.closes.map((close) => (
                <tr key={close.day}>
                  <td className="py-1">{dates.day(close.day)}</td>
                  <td className="text-right tabular-nums">{plain(close.rate)}</td>
                  <td className="text-right text-content-muted">{source(close.stated)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </section>
  );
}
