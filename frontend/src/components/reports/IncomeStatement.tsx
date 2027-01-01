import { useTranslations } from "next-intl";

import type { IncomeStatement as Report } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { figure, money } from "@/lib/format";
import { useNames } from "@/lib/names";

import { Chart } from "./Chart";
import { incomeLine, type Target } from "./lines";
import { Section, useAccountRow, Warnings } from "./Section";

export function IncomeStatement({ report, onOpen }: { report: Report; onOpen?: (target: Target) => void }) {
  const { currency, fx_warnings } = report;
  const t = useTranslations("statements");
  const { day, month } = useDates();
  const accountRow = useAccountRow(currency, fx_warnings);
  const { account } = useNames();
  const latest = report.trends.slice(-12); // what the chart has room for; the table below has every month
  const unexplained = report.unexplained_of ?? []; // a package of an earlier version has none
  const someMonth = report.trends.some((each) => Number(each.unexplained ?? 0) !== 0);
  const rows = (lines: Report["income"]) =>
    lines.map((line) => ({
      ...accountRow(line),
      onOpen: onOpen && (() => onOpen(incomeLine(line, report))),
    }));
  return (
    <div className="space-y-4">
      <p className="text-sm text-content-muted">
        {t("daysIn", { start: day(report.start_date), end: day(report.end_date), currency })}
      </p>
      <Warnings messages={fx_warnings.map((each) => each.message)} />
      <Section
        title={t("income")}
        currency={currency}
        rows={rows(report.income)}
        total={{ label: t("totalIncome"), amount: report.total_income }}
      />
      <Section
        title={t("spending")}
        currency={currency}
        rows={rows(report.expenses)}
        total={{ label: t("totalSpending"), amount: report.total_expenses }}
      />
      {unexplained.length > 0 && (
        <Section
          title={t("unexplained")}
          currency={currency}
          rows={unexplained.map((of) => ({
            key: `${of.account_id} ${of.source_currency}`,
            label: account(of.name),
            amount: of.amount,
            native:
              of.source_currency === currency ? undefined : { amount: of.native_amount, currency: of.source_currency },
            note: t("incomeStatement.noRecord", { months: of.months.map(month).join(t("separator")) }),
          }))}
          total={{ label: t("incomeStatement.totalUnexplained"), amount: report.unexplained }}
        />
      )}
      <dl className="card space-y-1 px-4 py-3 text-sm">
        {(
          [
            [t("operatingProfit"), report.net_income],
            [t("fairValueChange"), report.fair_value_change ?? "0"],
            [t("exchangeGain"), report.exchange_gain ?? "0"],
            // A package of an earlier version has no figure below the operating one.
            [t("netProfit"), report.net_profit],
            [t("otherComprehensive"), report.other_comprehensive_income ?? "0"],
          ] as const
        ).map(([label, amount]) => (
          <div key={label} className={`flex justify-between gap-3 ${label === t("netProfit") ? "font-semibold" : ""}`}>
            <dt>{label}</dt>
            <dd className="tabular-nums">{money(amount, currency)}</dd>
          </div>
        ))}
      </dl>
      {latest.length > 1 && (
        <section aria-label={t("monthly")} className="card p-4">
          <h2 className="mb-3 text-sm font-semibold">{t("monthly")}</h2>
          <Chart
            currency={currency}
            labels={latest.map((each) => month(each.period_start))}
            short={latest.map((each) => month(each.period_start))}
            bars={[
              { name: t("income"), values: latest.map((each) => each.total_income) },
              { name: t("spending"), values: latest.map((each) => each.total_expenses) },
            ]}
            line={{ name: t("operatingProfit"), values: latest.map((each) => each.net_income) }}
            apart
          />
        </section>
      )}
      {report.trends.length > 0 && (
        <section aria-label={t("incomeStatement.monthByMonth")} className="card overflow-x-auto">
          <h2 className="border-b px-4 py-2 text-sm font-semibold">{t("incomeStatement.monthByMonth")}</h2>
          <table className="w-full text-right text-xs tabular-nums sm:text-sm">
            <thead className="text-content-muted">
              <tr>
                <th className="px-2 py-2 text-left font-medium sm:px-4">{t("month")}</th>
                <th className="px-2 py-2 font-medium sm:px-4">{t("income")}</th>
                <th className="px-2 py-2 font-medium sm:px-4">{t("spending")}</th>
                {someMonth && <th className="px-2 py-2 font-medium sm:px-4">{t("unexplained")}</th>}
                <th className="px-2 py-2 font-medium sm:px-4">{t("operatingProfit")}</th>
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
