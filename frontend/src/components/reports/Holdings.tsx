import type { Holdings as Report } from "@/lib/api/queries";
import { day, money, plain } from "@/lib/format";

import { holdingLine, type Target } from "./lines";
import { Section, Warnings, type Row } from "./Section";

function row(of: Report["holdings"][number], base: string): Row {
  const units = of.units === null ? "" : `${plain(of.units)} units`;
  const price = of.price === null ? "" : `at ${plain(of.price)} ${of.currency} of ${day(of.price_date)}`;
  return {
    key: `${of.account_id} ${of.symbol ?? of.name} ${of.currency}`,
    label: [of.symbol, of.name, units, price].filter(Boolean).join(" · "),
    amount: of.amount ?? "0",
    native: of.currency !== base && of.value !== null ? { amount: of.value, currency: of.currency } : undefined,
    unrated: of.value !== null && of.amount === null,
    unvalued: of.value === null,
    toConfirm: !of.confirmed,
  };
}

export function Holdings({ report, onOpen }: { report: Report; onOpen?: (target: Target) => void }) {
  const { currency, holdings } = report;
  const accounts = [...new Set(holdings.map((of) => of.account))];
  return (
    <div className="space-y-4">
      <p className="text-sm text-content-muted">
        At the end of {day(report.as_of_date)}, in {currency}
      </p>
      <Warnings messages={report.fx_warnings.map((each) => each.message)} />
      {accounts.length === 0 && <p className="text-sm text-content-muted">Nothing is held.</p>}
      {accounts.map((account) => (
        <Section
          key={account}
          title={account}
          currency={currency}
          rows={holdings
            .filter((of) => of.account === account)
            .map((of) => ({ ...row(of, currency), onOpen: onOpen && (() => onOpen(holdingLine(of, report.as_of_date))) }))}
        />
      ))}
      {accounts.length > 0 && (
        <p className="card flex justify-between gap-3 px-4 py-2 text-sm font-semibold">
          <span>Total value</span>
          <span className="tabular-nums">{money(report.total, currency)}</span>
        </p>
      )}
    </div>
  );
}
