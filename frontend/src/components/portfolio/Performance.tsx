// How the investments did: the return of all that was invested, the return of this year, what the dividends are of
// what is held, and what was gained and paid this year. A figure that cannot be told is not there, and the report
// says why. What each figure is from is listed below them.

import { useTranslations } from "next-intl";

import type { Performance as Report } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";
import { useServerWords } from "@/lib/server-words";

/** The figures whose sources the server lists, in the order that they are shown. */
const FIGURES = ["value_at_start", "value", "bought_and_sold", "dividends", "realized_gain", "dividend_income"] as const;

export function Performance({ report }: { report: Report }) {
  const t = useTranslations("wealth.performance");
  const { said } = useServerWords();
  const dates = useDates();
  // A payment of the books is its memo and its day: `PAY ACME of 2026-03-01, typed by you`.
  const source = (label: string) => {
    const paid = /^(.*) of (\d{4}-\d{2}-\d{2})(, (?:recorded|typed) by you)?$/.exec(label);
    if (!paid) return said(label);
    const [, memo, day, how] = paid;
    const key = how === ", recorded by you" ? "paidRecorded" : how ? "paidTyped" : "paid";
    return t(key, { memo, day: dates.day(day) });
  };
  const { currency, start_date, end_date } = report;
  const returns = [
    [t("xirr"), report.xirr],
    [t("since", { day: dates.day(start_date) }), report.time_weighted_return],
    [t("yield"), report.dividend_yield],
  ] as const;
  const year = end_date.slice(0, 4);
  const amounts = [
    [t("heldOn", { day: dates.day(start_date) }), report.value_at_start],
    [t("heldOn", { day: dates.day(end_date) }), report.value],
    [t("bought"), report.bought],
    [t("sold"), report.sold],
    [t("dividends"), report.dividends],
    [t("realizedIn", { year }), report.realized_gain],
    [t("incomeIn", { year }), report.dividend_income],
  ] as const;
  return (
    <section aria-label={t("label")} className="card">
      <h2 className="border-b px-4 py-2 text-sm font-semibold">{t("title", { currency })}</h2>
      <dl className="grid gap-3 px-4 py-3 sm:grid-cols-3">
        {returns.map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs text-content-muted">{label}</dt>
            <dd className="text-lg font-semibold tabular-nums">{value === null ? t("notKnown") : `${value}%`}</dd>
          </div>
        ))}
      </dl>
      <dl className="divide-y border-t text-sm">
        {amounts.map(([label, amount]) => (
          <div key={label} className="flex justify-between gap-3 px-4 py-2">
            <dt className="text-content-muted">{label}</dt>
            <dd className="tabular-nums">{amount === null ? t("notKnown") : money(amount, currency)}</dd>
          </div>
        ))}
      </dl>
      {report.sources.length > 0 && (
        <details className="border-t px-4 py-3 text-sm">
          <summary className="cursor-pointer text-accent">{t("sources")}</summary>
          {FIGURES.map((figure) => {
            const from = report.sources.filter((of) => of.figure === figure);
            if (from.length === 0) return null;
            const title = t(`figure.${figure}`);
            return (
              <div key={figure} className="mt-2">
                <h3 className="text-xs font-semibold text-content-muted">{title}</h3>
                <ul aria-label={t("sourcesOf", { title })}>
                  {from.map((of) => (
                    <li key={`${of.label} ${of.file_id}`} className="break-words">
                      {source(of.label)}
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
        <ul aria-label={t("notes")} className="space-y-1 border-t px-4 py-3 text-sm text-content-muted">
          {report.notes.map((note) => (
            <li key={note}>{said(note)}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
