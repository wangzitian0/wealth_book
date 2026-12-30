// How the investments did: the return of all that was invested, the return of this year, what the dividends are of
// what is held, and what was gained and paid this year. A figure that cannot be told is not there, and the report
// says why. What each figure is from is listed below them.

import type { Performance as Report } from "@/lib/api/queries";
import { day, money } from "@/lib/format";

const FIGURES = {
  value_at_start: "Held at the start",
  value: "Held at the end",
  bought_and_sold: "Money paid and received, and the returns",
  dividends: "Dividends of the period",
  realized_gain: "Realized gain",
  dividend_income: "Dividend income",
};

export function Performance({ report }: { report: Report }) {
  const { currency, start_date, end_date } = report;
  const returns = [
    ["Money-weighted return a year (XIRR)", report.xirr],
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
      {report.sources.length > 0 && (
        <details className="border-t px-4 py-3 text-sm">
          <summary className="cursor-pointer text-accent">What the figures are from</summary>
          {Object.entries(FIGURES).map(([figure, title]) => {
            const from = report.sources.filter((of) => of.figure === figure);
            if (from.length === 0) return null;
            return (
              <div key={figure} className="mt-2">
                <h3 className="text-xs font-semibold text-content-muted">{title}</h3>
                <ul aria-label={`Sources: ${title}`}>
                  {from.map((of) => (
                    <li key={`${of.label} ${of.file_id}`} className="break-words">
                      {of.label}
                      {of.file_id && (
                        <>
                          {" · "}
                          <a href={`/api/files/${of.file_id}/content`} className="text-accent hover:underline">
                            {of.file_name}
                          </a>
                        </>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}
        </details>
      )}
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
