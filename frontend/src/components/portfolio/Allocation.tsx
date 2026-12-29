// What net worth is made of. A liability is below zero, so the rows add up to net worth.

import type { Allocation as Report } from "@/lib/api/queries";
import { money } from "@/lib/format";

const WORDS: Record<string, string> = {
  cash: "Cash",
  public_equity: "Public equity",
  restricted_comp: "Restricted compensation",
  real_estate: "Real estate",
  retirement_and_benefit_assets: "Retirement and benefit assets",
  liability: "Liability",
  other: "Other",
  liquid: "Liquid",
  restricted: "Restricted",
  illiquid: "Illiquid",
};

interface Props {
  report: Report;
  include: boolean; // as chosen: the figures follow when the server answers
  onInclude: (include: boolean) => void;
}

export function Allocation({ report, include, onInclude }: Props) {
  const { currency, rows } = report;
  return (
    <section aria-label="Allocation" className="card">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2 text-sm">
        <h2 className="font-semibold">Allocation, in {currency}</h2>
        <label className="flex items-center gap-2 text-content-muted">
          <input type="checkbox" checked={include} onChange={(e) => onInclude(e.target.checked)} />
          Include restricted and illiquid
        </label>
      </div>
      {rows.length === 0 && <p className="px-4 py-2 text-sm text-content-muted">Nothing is held or owed.</p>}
      <ul className="divide-y">
        {rows.map((row) => (
          <li key={`${row.asset_class} ${row.liquidity} ${row.source_currency}`} className="space-y-1 px-4 py-3 text-sm">
            <p className="flex items-start justify-between gap-3">
              <span className="min-w-0 break-words">
                <span className="font-medium">{WORDS[row.asset_class] ?? row.asset_class}</span>
                <span className="block text-xs text-content-muted">
                  {[WORDS[row.liquidity], row.source_currency, ...row.lines.map((of) => of.name)]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </span>
              <span className="shrink-0 text-right tabular-nums">
                {money(row.value, currency)}
                {row.percent !== null && <span className="block text-xs text-content-muted">{row.percent}%</span>}
              </span>
            </p>
            {row.percent !== null && (
              <div className="h-1.5 overflow-hidden rounded-full bg-surface-muted" aria-hidden="true">
                <div
                  className={`h-full ${Number(row.value) < 0 ? "bg-status-error" : "bg-accent"}`}
                  style={{ width: `${Math.min(100, Math.abs(Number(row.percent)))}%` }}
                />
              </div>
            )}
          </li>
        ))}
      </ul>
      <p className="flex justify-between gap-3 border-t px-4 py-2 text-sm font-semibold">
        <span>{report.include_restricted ? "Net worth" : "Liquid net worth"}</span>
        <span className="tabular-nums">{money(report.net_worth, currency)}</span>
      </p>
    </section>
  );
}
