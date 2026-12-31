import type { IncomeStatement as Report } from "@/lib/api/queries";
import { day, figure, money, month } from "@/lib/format";

import { Chart } from "./Chart";
import { incomeLine, type Target } from "./lines";
import { accountRow, Section, Warnings } from "./Section";

export function IncomeStatement({ report, onOpen }: { report: Report; onOpen?: (target: Target) => void }) {
  const { currency, fx_warnings } = report;
  const latest = report.trends.slice(-12); // what the chart has room for; the table below has every month
  const unexplained = report.unexplained_of ?? []; // a package of an earlier version has none
  const someMonth = report.trends.some((each) => Number(each.unexplained ?? 0) !== 0);
  const rows = (lines: Report["income"]) =>
    lines.map((line) => ({
      ...accountRow(line, currency, fx_warnings),
      onOpen: onOpen && (() => onOpen(incomeLine(line, report))),
    }));
  return (
    <div className="space-y-4">
      <p className="text-sm text-content-muted">
        {day(report.start_date)} to {day(report.end_date)}, in {currency}
      </p>
      <Warnings messages={fx_warnings.map((each) => each.message)} />
      <Section
        title="Income"
        currency={currency}
        rows={rows(report.income)}
        total={{ label: "Total income", amount: report.total_income }}
      />
      <Section
        title="Expenses"
        currency={currency}
        rows={rows(report.expenses)}
        total={{ label: "Total expenses", amount: report.total_expenses }}
      />
      {unexplained.length > 0 && (
        <Section
          title="Unexplained"
          currency={currency}
          rows={unexplained.map((of) => ({
            key: `${of.account_id} ${of.source_currency}`,
            label: of.name,
            amount: of.amount,
            native:
              of.source_currency === currency ? undefined : { amount: of.native_amount, currency: of.source_currency },
            note: `No record says this of ${of.months.map((each) => month(`${each}-01`)).join(", ")}`,
          }))}
          total={{ label: "Total unexplained", amount: report.unexplained }}
        />
      )}
      <p className="card flex justify-between gap-3 px-4 py-3 font-semibold">
        <span>Net income</span>
        <span className="tabular-nums">{money(report.net_income, currency)}</span>
      </p>
      {latest.length > 1 && (
        <section aria-label="Monthly comparison" className="card p-4">
          <h2 className="mb-3 text-sm font-semibold">Monthly comparison</h2>
          <Chart
            kind="bars"
            currency={currency}
            labels={latest.map((each) => month(each.period_start))}
            series={[
              { name: "Income", values: latest.map((each) => each.total_income) },
              { name: "Expenses", values: latest.map((each) => each.total_expenses) },
            ]}
            also={{ name: "Net", values: latest.map((each) => each.net_income) }}
          />
        </section>
      )}
      {report.trends.length > 0 && (
        <section aria-label="Month by month" className="card overflow-x-auto">
          <h2 className="border-b px-4 py-2 text-sm font-semibold">Month by month</h2>
          <table className="w-full text-right text-xs tabular-nums sm:text-sm">
            <thead className="text-content-muted">
              <tr>
                <th className="px-2 py-2 text-left font-medium sm:px-4">Month</th>
                <th className="px-2 py-2 font-medium sm:px-4">Income</th>
                <th className="px-2 py-2 font-medium sm:px-4">Expenses</th>
                {someMonth && <th className="px-2 py-2 font-medium sm:px-4">Unexplained</th>}
                <th className="px-2 py-2 font-medium sm:px-4">Net</th>
              </tr>
            </thead>
            <tbody>
              {report.trends.map((each) => (
                <tr key={each.period_start} className="border-t">
                  <th className="whitespace-nowrap px-2 py-2 text-left font-normal sm:px-4">{month(each.period_start)}</th>
                  <td className="px-2 py-2 sm:px-4">{figure(each.total_income, currency)}</td>
                  <td className="px-2 py-2 sm:px-4">{figure(each.total_expenses, currency)}</td>
                  {someMonth && <td className="px-2 py-2 sm:px-4">{figure(each.unexplained ?? "0", currency)}</td>}
                  <td className="px-2 py-2 sm:px-4">{figure(each.net_income, currency)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}
