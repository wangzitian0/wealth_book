// The income of the 365 days up to the end of a period, and the stock and options that cannot be sold yet.

import { useTranslations } from "next-intl";

import type { Package } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";
import { useNames } from "@/lib/names";
import { useServerWords } from "@/lib/server-words";

type Schedule = NonNullable<Package["document"]["annualized_income"]>;

export function AnnualizedIncome({ report }: { report: Schedule }) {
  const t = useTranslations("statements");
  const { said } = useServerWords();
  const { day } = useDates();
  const { kind } = useNames();
  const parts = [
    [t("annualized.total"), report.total],
    [t("annualized.salary"), report.salary],
    [t("annualized.bonus"), report.bonus],
    [t("annualized.dividend"), report.dividend],
  ] as const;
  return (
    <section aria-label={t("report.annualized_income")} className="card space-y-4 p-4">
      <p className="text-sm text-content-muted">
        {t("annualized.days", { start: day(report.start_date), end: day(report.end_date) })}
      </p>
      {report.fx_warnings.map((warning) => (
        <p key={warning.message} className="text-sm text-status-warning">
          {warning.message}
        </p>
      ))}
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {parts.map(([label, amount]) => (
          <div key={label}>
            <dt className="text-xs text-content-muted">{label}</dt>
            <dd className="font-semibold tabular-nums">{money(amount, report.currency)}</dd>
          </div>
        ))}
      </dl>
      <div>
        <h4 className="text-sm font-semibold">{t("annualized.restricted")}</h4>
        {report.restricted.length === 0 ? (
          <p className="text-sm text-content-muted">{t("annualized.none")}</p>
        ) : (
          <ul className="divide-y">
            {report.restricted.map((of) => (
              <li key={`${of.kind} ${of.name}`} className="flex justify-between gap-3 py-2 text-sm">
                <span className="min-w-0 break-words">
                  <span className="font-medium">{of.name}</span>
                  <span className="block text-xs text-content-muted">
                    {kind(of.kind)}
                    {of.note ? ` · ${of.note}` : ""}
                  </span>
                </span>
                <span className="shrink-0 text-right tabular-nums">
                  {money(of.value, of.currency)}
                  {of.currency !== report.currency && of.amount !== null && (
                    <span className="block text-xs text-content-muted">{money(of.amount, report.currency)}</span>
                  )}
                </span>
              </li>
            ))}
          </ul>
        )}
        <p className="flex justify-between gap-3 border-t pt-2 text-sm font-medium">
          <span>{t("annualized.totalRestricted")}</span>
          <span className="tabular-nums">{money(report.restricted_total, report.currency)}</span>
        </p>
      </div>
      <ul className="space-y-1 text-xs text-content-muted">
        {report.notes.map((note) => (
          <li key={note}>{said(note)}</li>
        ))}
      </ul>
    </section>
  );
}
