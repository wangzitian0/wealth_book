// How the investments did: the return of all that was invested, the return of this year, what the dividends are of
// what is held, and what was gained and paid this year. A figure that cannot be told is not there, and the report
// says why.

import type { Performance as Report } from "@/lib/api/queries";
import { day, money } from "@/lib/format";

export function Performance({ report }: { report: Report }) {
  const { currency, start_date, end_date } = report;
  const returns = [
    ["A year, all that was invested (XIRR)", report.xirr],
    [`Since ${day(start_date)}`, report.time_weighted_return],
    ["Dividend yield, last 12 months", report.dividend_yield],
  ] as const;
  const year = end_date.slice(0, 4);
  const amounts = [
    [`Held on ${day(start_date)}`, report.value_at_start],
    [`Held on ${day(end_date)}`, report.value],
    ["Bought since", report.bought],
    ["Sold since", report.sold],
    ["Dividends since", report.dividends],
    [`Realized gain in ${year}`, report.realized_gain],
    [`Dividend income in ${year}`, report.dividend_income],
  ] as const;
  return (
    <section aria-label="Performance" className="card">
      <h2 className="border-b px-4 py-2 text-sm font-semibold">Performance, in {currency}</h2>
      <dl className="grid gap-3 px-4 py-3 sm:grid-cols-3">
        {returns.map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs text-content-muted">{label}</dt>
            <dd className="text-lg font-semibold tabular-nums">{value === null ? "Not known" : `${value}%`}</dd>
          </div>
        ))}
      </dl>
      <dl className="divide-y border-t text-sm">
        {amounts.map(([label, amount]) => (
          <div key={label} className="flex justify-between gap-3 px-4 py-2">
            <dt className="text-content-muted">{label}</dt>
            <dd className="tabular-nums">{amount === null ? "Not known" : money(amount, currency)}</dd>
          </div>
        ))}
      </dl>
      {report.notes.length > 0 && (
        <ul aria-label="Why a figure is not there" className="space-y-1 border-t px-4 py-3 text-sm text-content-muted">
          {report.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
