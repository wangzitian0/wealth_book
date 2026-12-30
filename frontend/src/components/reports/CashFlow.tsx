// The cash flow of a frozen package: what each label came to. The page 现金流量表 shows the one of the books.

import type { CashFlow as Report } from "@/lib/api/queries";
import { day } from "@/lib/format";

import { Section, type Row } from "./Section";

export function CashFlow({ report }: { report: Report }) {
  const { currency, summary } = report;
  const rows: Row[] = report.lines.map((line) => ({
    key: line.line_id,
    label: line.description,
    amount: line.amount,
    native:
      line.source_currency === currency ? undefined : { amount: line.native_amount, currency: line.source_currency },
    toConfirm: !line.confirmed,
  }));
  return (
    <div className="space-y-4">
      <p className="text-sm text-content-muted">
        {day(report.start_date)} to {day(report.end_date)}, in {currency}
      </p>
      <Section title="By label" currency={currency} rows={rows} total={{ label: "Net cash flow", amount: summary.net_cash_flow }} />
      <Section
        title="Cash"
        currency={currency}
        rows={[{ key: "beginning", label: "Cash at the start", amount: summary.beginning_cash }]}
        total={{ label: "Cash at the end", amount: summary.ending_cash }}
      />
    </div>
  );
}
