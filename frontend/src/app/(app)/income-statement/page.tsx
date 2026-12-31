"use client";

// The income statement: income and spending of a period by category, what no record says, and what net worth changed by.

import { useTranslations } from "next-intl";
import { Suspense, useState } from "react";

import { Behind } from "@/app/(app)/Behind";
import { Chart } from "@/components/reports/Chart";
import { incomeLine, type Target } from "@/components/reports/lines";
import { PeriodHeader, useLineName, useSpan, Views } from "@/components/statements/Frame";
import { type Part, Shares } from "@/components/statements/Shares";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { type Overview, useOverview } from "@/lib/api/queries";
import { missingIn, monthsBetween, useCoverageText } from "@/lib/coverage";
import { useDates } from "@/lib/dates";
import { add, isNegative, isZero, negate } from "@/lib/decimal";
import { figure, money, percent, signed } from "@/lib/format";

type Report = Overview["income_statement"];

/** The fixed lines of the statement, in the order that they stand in. */
const HEADINGS = ["operating_income", "investment_income", "operating_expense", "other_expense"] as const;

/** The lines of one side under their headings, with what is unexplained on the side that it falls on. */
function usePartsOf(report: Report | undefined, onOpen: (target: Target) => void) {
  const t = useTranslations("statements");
  const { months: monthsText } = useCoverageText();
  const lineName = useLineName();
  return (side: "income" | "expenses"): Part[] => {
    if (!report) return [];
    const headingOf = new Map(report[side].map((line) => [`${line.account_id} ${line.source_currency}`, line.heading]));
    const headings: Part[] = HEADINGS.flatMap((heading, rank) =>
      report[side].some((line) => line.heading === heading)
        ? [{ id: heading, parent: null, name: t(`incomeStatement.heading.${heading}`), amount: "0", rank }]
        : [],
    );
    const lines = report[side].map((line) => {
      const above = `${line.parent_id} ${line.source_currency}`;
      return {
        id: `${line.account_id} ${line.source_currency}`,
        // Under its account where that is of the same heading, so that a heading adds up to what is its own.
        parent: headingOf.get(above) === line.heading ? above : line.heading,
        name: lineName(line),
        amount: line.amount,
        badge: line.confirmed ? undefined : t("toConfirm"),
        kept: !line.confirmed || line.category === "TO_CONFIRM",
        onOpen: () => onOpen({ ...incomeLine(line, report), name: lineName(line) }),
      };
    });
    const { unexplained } = report;
    if (isZero(unexplained) || isNegative(unexplained) !== (side === "expenses")) return [...headings, ...lines];
    const year = report.end_date.slice(0, 4);
    const of = report.unexplained_of ?? [];
    const months = [...new Set(of.flatMap((each) => each.months))].sort();
    const note = t("incomeStatement.inferred", { months: monthsText(months, year) });
    const onThisSide = (amount: string) => (side === "expenses" ? negate(amount) : amount);
    // Opened, it says which account each part is of; they add up to it.
    const accounts = of.map((each) => ({
      id: `unexplained ${each.account_id} ${each.source_currency}`,
      parent: "unexplained",
      name: each.name,
      amount: onThisSide(each.amount),
      note: monthsText(each.months, year),
      kept: true,
    }));
    const whole = accounts.length > 0 ? "0" : onThisSide(unexplained);
    const unsaid = { id: "unexplained", parent: null, name: t("unexplained"), amount: whole, note, kept: true };
    return [...headings, ...lines, unsaid, ...accounts];
  };
}

/** Income and spending of each month of a period that has several. */
function Months({ report }: { report: Report }) {
  const months = report.trends;
  const t = useTranslations("statements");
  const { month } = useDates();
  if (months.length < 2) return null;
  const latest = months.slice(-12); // what the chart has room for; the table below has every month
  const unsaid = months.some((each) => !isZero(each.unexplained ?? "0"));
  return (
    <section aria-label={t("monthly")} className="card space-y-3 p-4">
      <h2 className="text-sm font-semibold">{t("monthly")}</h2>
      <Chart
        kind="bars"
        currency={report.currency}
        labels={latest.map((each) => month(each.period_start))}
        series={[
          { name: t("income"), values: latest.map((each) => each.total_income) },
          { name: t("spending"), values: latest.map((each) => each.total_expenses) },
        ]}
        also={{ name: t("netProfit"), values: latest.map((each) => each.net_income) }}
      />
      <table className="w-full text-right text-xs tabular-nums">
        <thead className="text-content-muted">
          <tr>
            <th className="py-1 text-left font-medium">{t("month")}</th>
            <th className="py-1 font-medium">{t("income")}</th>
            <th className="py-1 font-medium">{t("spending")}</th>
            {unsaid && <th className="py-1 font-medium">{t("unexplained")}</th>}
            <th className="py-1 font-medium">{t("netProfit")}</th>
          </tr>
        </thead>
        <tbody>
          {months.map((each) => (
            <tr key={each.period_start} className="border-t">
              <th className="whitespace-nowrap py-1 text-left font-normal">{month(each.period_start)}</th>
              <td className="py-1">{figure(each.total_income, report.currency)}</td>
              <td className="py-1">{figure(each.total_expenses, report.currency)}</td>
              {unsaid && <td className="py-1">{figure(each.unexplained ?? "0", report.currency)}</td>}
              <td className="py-1">{figure(each.net_income, report.currency)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

/** That net worth moved by the profit, or what else moved it. */
function Tie({ report }: { report: Overview }) {
  const { currency, net_assets } = report.balance_sheet;
  const { change_parts: parts, change_in_net_assets: change, change_since: since } = report;
  const t = useTranslations("statements");
  const { month } = useDates();
  if (!parts || change === null || change === undefined || !since) return null;
  const said = {
    before: money(add(net_assets, negate(change)), currency),
    month: month(since),
    now: money(net_assets, currency),
  };
  const others = [
    [t("check.valuation"), parts.valuation],
    [t("check.fx"), parts.fx],
    [t("check.added"), parts.added],
  ].filter(([, value]) => !isZero(value));
  return (
    <section aria-label={t("check.name")} className="card p-4 text-sm">
      <p>
        {others.length === 0
          ? t("check.exact", said)
          : t("check.changed", { ...said, change: signed(change, currency) })}
      </p>
      {others.length > 0 && (
        <dl className="mt-2 space-y-1">
          {[[t("netProfit"), parts.profit], ...others].map(([label, value]) => (
            <div key={label} className="flex justify-between gap-3">
              <dt>{label}</dt>
              <dd className="tabular-nums">{signed(value, currency)}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}

function Statement() {
  const { span, view, go, see, held, ready, error } = useSpan("/income-statement");
  const report = useOverview(span.start, span.end, view.currency, true, ready);
  const [target, setTarget] = useState<Target>();
  const t = useTranslations("statements");
  const { months } = useCoverageText();
  const failed = error ?? report.error;
  const found = report.data;
  const statement = found?.income_statement;
  const partsOf = usePartsOf(statement, setTarget);
  const lacking = missingIn(held, monthsBetween(span.start, span.end));
  const unexplained = statement?.unexplained ?? "0";
  const totals = statement && {
    income: add(statement.total_income, isNegative(unexplained) ? "0" : unexplained),
    expenses: add(statement.total_expenses, isNegative(unexplained) ? negate(unexplained) : "0"),
  };
  return (
    <div className="space-y-4">
      <PageHeader title={t("report.income_statement")} description={t("incomeStatement.description", { period: span.label })} />
      <PeriodHeader span={span} go={go} held={held} />
      {failed && <ErrorAlert message={failed.message} />}
      {!found || !statement || !totals ? (
        !failed && <Loading label={t("loading")} />
      ) : (
        <div className={`space-y-4 ${report.isPlaceholderData ? "opacity-40" : ""}`}>
          {lacking.length > 0 && (
            <p className="card border-warning/40 px-4 py-2 text-sm">
              {t("lacking", {
                list: lacking
                  .map((of) => t("lackingItem", { name: of.name, months: months(of.months, span.end.slice(0, 4)) }))
                  .join(t("separator")),
              })}
            </p>
          )}
          {statement.fx_warnings.length > 0 && (
            <p role="alert" className="alert-warning">
              {t("missingRates")}
            </p>
          )}
          <Shares title={t("totalIncome")} parts={partsOf("income")} total={totals.income} currency={statement.currency} />
          <Shares title={t("totalSpending")} parts={partsOf("expenses")} total={totals.expenses} currency={statement.currency} />
          <section aria-label={t("netProfit")} className="card flex justify-between gap-3 px-4 py-3 font-semibold">
            <span>{t("netProfit")}</span>
            <span className={`tabular-nums ${isNegative(statement.net_income) ? "text-status-error" : ""}`}>
              {money(statement.net_income, statement.currency)}
            </span>
          </section>
          {found.savings_rate !== null && found.savings_rate !== undefined && (
            <p className="px-1 text-sm text-content-muted">
              {t("incomeStatement.savingsRate", { rate: percent(found.savings_rate) })}
            </p>
          )}
          <Tie report={found} />
          <p className="px-1 text-xs text-content-muted">{t("incomeStatement.transfers")}</p>
          <Months report={statement} />
          <Views view={view} see={see} />
          <a
            href={`/api/reports/income-statement/export?${new URLSearchParams({
              start_date: span.start,
              end_date: span.end,
              ...(view.currency && { currency: view.currency }),
            })}`}
            download
            className="btn-secondary inline-block text-sm"
          >
            {t("downloadCsv")}
          </a>
        </div>
      )}
      {target && <Behind target={target} onClose={() => setTarget(undefined)} />}
    </div>
  );
}

export default function IncomeStatementPage() {
  return (
    <Suspense>
      <Statement />
    </Suspense>
  );
}
