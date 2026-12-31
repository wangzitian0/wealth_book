"use client";

// 利润表: income and spending of a period by category, what no record says, and what net worth changed by.

import { Suspense, useState } from "react";

import { Behind } from "@/app/(app)/Behind";
import { Chart } from "@/components/reports/Chart";
import { incomeLine, type Target } from "@/components/reports/lines";
import { lineName, monthEnd, PeriodHeader, useSpan, Views } from "@/components/statements/Frame";
import { type Part, Shares } from "@/components/statements/Shares";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { type Overview, useOverview } from "@/lib/api/queries";
import { missingIn, monthsBetween, monthsText } from "@/lib/coverage";
import { add, isNegative, isZero, negate } from "@/lib/decimal";
import { figure, money, percent, signed } from "@/lib/format";
import { chineseMonth } from "@/lib/words";

type Report = Overview["income_statement"];

/** The lines of one side, with what is unexplained on the side that it falls on. */
function partsOf(report: Report, side: "income" | "expenses", onOpen: (target: Target) => void): Part[] {
  const lines = report[side].map((line) => ({
    id: `${line.account_id} ${line.source_currency}`,
    parent: line.parent_id ? `${line.parent_id} ${line.source_currency}` : null,
    name: lineName(line),
    amount: line.amount,
    badge: line.confirmed ? undefined : "待确认",
    kept: !line.confirmed || line.category === "TO_CONFIRM",
    onOpen: () => onOpen({ ...incomeLine(line, report), name: lineName(line) }),
  }));
  const { unexplained } = report;
  if (isZero(unexplained) || isNegative(unexplained) !== (side === "expenses")) return lines;
  const year = report.end_date.slice(0, 4);
  const of = report.unexplained_of ?? [];
  const months = [...new Set(of.flatMap((each) => each.months))].sort();
  const note = `缺账单，推出来的：${monthsText(months, year)}`;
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
  return [...lines, { id: "unexplained", parent: null, name: "未说明", amount: whole, note, kept: true }, ...accounts];
}

/** Income and spending of each month of a period that has several. */
function Months({ report }: { report: Report }) {
  const months = report.trends;
  if (months.length < 2) return null;
  const latest = months.slice(-12); // what the chart has room for; the table below has every month
  const unsaid = months.some((each) => !isZero(each.unexplained ?? "0"));
  return (
    <section aria-label="逐月对比" className="card space-y-3 p-4">
      <h2 className="text-sm font-semibold">逐月对比</h2>
      <Chart
        kind="bars"
        currency={report.currency}
        labels={latest.map((each) => chineseMonth(each.period_start))}
        series={[
          { name: "收入", values: latest.map((each) => each.total_income) },
          { name: "支出", values: latest.map((each) => each.total_expenses) },
        ]}
        also={{ name: "净利润", values: latest.map((each) => each.net_income) }}
      />
      <table className="w-full text-right text-xs tabular-nums">
        <thead className="text-content-muted">
          <tr>
            <th className="py-1 text-left font-medium">月</th>
            <th className="py-1 font-medium">收入</th>
            <th className="py-1 font-medium">支出</th>
            {unsaid && <th className="py-1 font-medium">未说明</th>}
            <th className="py-1 font-medium">净利润</th>
          </tr>
        </thead>
        <tbody>
          {months.map((each) => (
            <tr key={each.period_start} className="border-t">
              <th className="whitespace-nowrap py-1 text-left font-normal">{chineseMonth(each.period_start)}</th>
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
  if (!parts || change === null || change === undefined || !since) return null;
  const before = money(add(net_assets, negate(change)), currency);
  const others = [
    ["估值变动（按价格现算）", parts.valuation],
    ["汇兑", parts.fx],
    ["补记资产（不算收入）", parts.added],
  ].filter(([, value]) => !isZero(value));
  return (
    <section aria-label="核对" className="card p-4 text-sm">
      <p>
        {others.length === 0 ? "✓ " : ""}净资产从 {monthEnd(since)}的 {before} 到 {money(net_assets, currency)}，
        {others.length === 0 ? "正好多了净利润" : `变了 ${signed(change, currency)}`}
      </p>
      {others.length > 0 && (
        <dl className="mt-2 space-y-1">
          {[["净利润", parts.profit], ...others].map(([label, value]) => (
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
  const failed = error ?? report.error;
  const found = report.data;
  const statement = found?.income_statement;
  const lacking = missingIn(held, monthsBetween(span.start, span.end));
  const unexplained = statement?.unexplained ?? "0";
  const totals = statement && {
    income: add(statement.total_income, isNegative(unexplained) ? "0" : unexplained),
    expenses: add(statement.total_expenses, isNegative(unexplained) ? negate(unexplained) : "0"),
  };
  return (
    <div className="space-y-4">
      <PageHeader title="利润表" description={`${span.label}整段`} />
      <PeriodHeader span={span} go={go} held={held} />
      {failed && <ErrorAlert message={failed.message} />}
      {!found || !statement || !totals ? (
        !failed && <Loading label="正在读取" />
      ) : (
        <div className={`space-y-4 ${report.isPlaceholderData ? "opacity-40" : ""}`}>
          {lacking.length > 0 && (
            <p className="card border-warning/40 px-4 py-2 text-sm">
              缺 {lacking.map((of) => `${of.name} ${monthsText(of.months, span.end.slice(0, 4))}`).join("、")}
              账单。下面只算传上来的账单和你记过的。
            </p>
          )}
          {statement.fx_warnings.length > 0 && (
            <p role="alert" className="alert-warning">
              缺汇率，合计不完整。
            </p>
          )}
          <Shares title="收入合计" parts={partsOf(statement, "income", setTarget)} total={totals.income} currency={statement.currency} />
          <Shares title="支出合计" parts={partsOf(statement, "expenses", setTarget)} total={totals.expenses} currency={statement.currency} />
          <section aria-label="净利润" className="card flex justify-between gap-3 px-4 py-3 font-semibold">
            <span>净利润</span>
            <span className={`tabular-nums ${isNegative(statement.net_income) ? "text-status-error" : ""}`}>
              {money(statement.net_income, statement.currency)}
            </span>
          </section>
          {found.savings_rate !== null && found.savings_rate !== undefined && (
            <p className="px-1 text-sm text-content-muted">储蓄率 {percent(found.savings_rate)}（净利润占收入）</p>
          )}
          <Tie report={found} />
          <p className="px-1 text-xs text-content-muted">自己账户之间的转账和还房贷本金，不算收入也不算支出。</p>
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
            下载 CSV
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
