// What a figure without the restricted leaves out: each class with its amount, and what is owed on it.

import type { BalanceSheet } from "@/lib/api/queries";
import { WORDS } from "@/lib/assetClasses";
import { money } from "@/lib/format";

type Row = NonNullable<BalanceSheet["excluded_holdings"]>[number];

function text(row: Row, currency: string) {
  const label = WORDS[row.asset_class] ?? row.asset_class;
  if (row.net_worth === null || row.total_liabilities === null) {
    const gaps = (row.without_rate ?? []).map((of) => `no FX rate for ${of} to ${currency}`).join(", ");
    return `${label}: amount not available (${gaps})`;
  }
  const owed = Number(row.total_liabilities) === 0 ? "" : ` (net of ${money(row.total_liabilities, currency)} liabilities)`;
  return `${label} ${money(row.net_worth, currency)}${owed}`;
}

export function ExcludedHoldings({ rows, currency }: { rows?: Row[]; currency: string }) {
  if (!rows?.length) return null;
  return (
    <div role="note" aria-label="Left out" className="text-sm text-content-muted">
      <p>Excludes restricted and illiquid holdings:</p>
      <ul className="mt-0.5 space-y-0.5">
        {rows.map((row) => (
          <li key={row.asset_class}>{text(row, currency)}</li>
        ))}
      </ul>
    </div>
  );
}
