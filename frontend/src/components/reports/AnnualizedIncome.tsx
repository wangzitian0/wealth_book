// The income of the 365 days up to the end of a period, and the stock and options that cannot be sold yet.

import type { Package } from "@/lib/api/queries";
import { day, money } from "@/lib/format";

type Schedule = NonNullable<Package["document"]["annualized_income"]>;

export function AnnualizedIncome({ report }: { report: Schedule }) {
  const parts = [
    ["All income", report.total],
    ["Salary", report.salary],
    ["Bonus", report.bonus],
    ["Dividends and coupons", report.dividend],
  ] as const;
  return (
    <section aria-label="Annualized income schedule" className="card space-y-4 p-4">
      <p className="text-sm text-content-muted">
        The 365 days from {day(report.start_date)} to {day(report.end_date)}.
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
        <h4 className="text-sm font-semibold">Restricted holdings</h4>
        {report.restricted.length === 0 ? (
          <p className="text-sm text-content-muted">No restricted stock or option has a typed value.</p>
        ) : (
          <ul className="divide-y">
            {report.restricted.map((of) => (
              <li key={`${of.kind} ${of.name}`} className="flex justify-between gap-3 py-2 text-sm">
                <span className="min-w-0 break-words">
                  <span className="font-medium">{of.name}</span>
                  <span className="block text-xs text-content-muted">
                    {of.label}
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
          <span>Total restricted</span>
          <span className="tabular-nums">{money(report.restricted_total, report.currency)}</span>
        </p>
      </div>
      <ul className="space-y-1 text-xs text-content-muted">
        {report.notes.map((note) => (
          <li key={note}>{note}</li>
        ))}
      </ul>
    </section>
  );
}
