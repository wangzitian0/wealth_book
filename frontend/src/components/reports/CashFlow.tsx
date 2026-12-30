import type { CashFlow as Report } from "@/lib/api/queries";
import { day, money } from "@/lib/format";

import { cashLine, statedBalances, type Target } from "./lines";
import { Section, Warnings, type Row } from "./Section";

const SECTIONS = [
  ["operating", "Operating activities", "operating_activities"],
  ["investing", "Investing activities", "investing_activities"],
  ["financing", "Financing activities", "financing_activities"],
] as const;

export function CashFlow({ report, onOpen }: { report: Report; onOpen?: (target: Target) => void }) {
  const { currency, summary, cash_bridge: bridge } = report;
  const rows = (lines: Report["operating"]): Row[] =>
    lines.map((line) => ({
      key: line.line_id,
      label: line.description,
      amount: line.amount,
      native:
        line.source_currency === currency
          ? undefined
          : { amount: line.native_amount, currency: line.source_currency },
      unrated: report.fx_warnings.some((of) => of.base_currency === line.source_currency),
      toConfirm: !line.confirmed,
      onOpen: onOpen && (() => onOpen(cashLine(line, report))),
    }));
  const warnings = [
    ...report.fx_warnings.map((each) => each.message),
    ...report.proof_reasons.map((reason) => `Not proven: ${reason.replaceAll("_", " ")}.`),
    ...report.unconverted_cash.map(
      (each) =>
        `Cash in ${each.currency} is in no total: ${money(each.beginning_cash, each.currency)} at the start, ` +
        `${money(each.ending_cash, each.currency)} at the end.`,
    ),
    ...(bridge.opening_gap_months.length > 0 ? [`No file covers ${bridge.opening_gap_months.join(", ")}.`] : []),
    ...(bridge.reconciles ? [] : [`The cash flow is off by ${money(bridge.discrepancy, currency)}.`]),
  ];
  return (
    <div className="space-y-4">
      <p className="text-sm text-content-muted">
        {day(report.start_date)} to {day(report.end_date)}, in {currency}
      </p>
      <Warnings messages={warnings} />
      {SECTIONS.map(([key, title, total]) => (
        <Section
          key={key}
          title={title}
          currency={currency}
          rows={rows(report[key])}
          total={{ label: `Net from ${key} activities`, amount: summary[total] }}
        />
      ))}
      <Section
        title="Cash"
        currency={currency}
        rows={[
          { key: "beginning", label: "Cash at the start", amount: summary.beginning_cash },
          { key: "net", label: "Net cash flow", amount: summary.net_cash_flow },
          { key: "fx", label: "Of which from exchange rates", amount: bridge.fx_effect },
          {
            key: "stated",
            label: "Difference to stated balances",
            amount: bridge.opening_stock_adjustment,
            onOpen: onOpen && (() => onOpen(statedBalances(report))),
          },
        ]}
        total={{ label: "Cash at the end", amount: summary.ending_cash }}
      />
      <p className="text-xs text-content-muted">
        The difference to stated balances is what the cash changed by with no movement to show for it: an account whose
        first balance is after the start, and balances that the rows do not explain.
        {onOpen && " Choose it to see each one and its file."}
      </p>
    </div>
  );
}
