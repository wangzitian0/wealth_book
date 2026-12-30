// The investment performance section of a package: the returns, the gains and each security's part in them.

import { Performance } from "@/components/portfolio/Performance";
import { Shares } from "@/components/portfolio/Shares";
import type { Package } from "@/lib/api/queries";
import { money, plain } from "@/lib/format";

type Report = NonNullable<Package["document"]["investment_performance"]>;

const FIGURES = [
  ["value", "Market value"],
  ["cost", "Cost"],
  ["unrealized_gain", "Unrealized gain"],
  ["realized_gain", "Realized gain"],
  ["dividends", "Dividends"],
] as const;

export function PackagePerformance({ report }: { report: Report }) {
  const { currency, securities } = report;
  const amount = (value: string | null) => (value === null ? "Not known" : money(value, currency));
  return (
    <div className="space-y-4">
      <Performance report={report} />
      <dl className="card divide-y text-sm">
        {(
          [
            ["Realized gain in the period", report.realized_gain],
            ["Unrealized gain at its end", report.unrealized_gain],
          ] as const
        ).map(([label, value]) => (
          <div key={label} className="flex justify-between gap-3 px-4 py-2">
            <dt className="text-content-muted">{label}</dt>
            <dd className="font-semibold tabular-nums">{amount(value)}</dd>
          </div>
        ))}
      </dl>
      {securities.length > 0 && (
        <ul aria-label="Securities" className="card divide-y text-sm">
          {securities.map((of) => (
            <li key={of.security} className="space-y-1 px-4 py-2">
              <p className="font-medium">
                {of.security}
                {of.units !== null && <span className="text-content-muted"> · {plain(of.units)} units</span>}
              </p>
              <dl className="grid grid-cols-2 gap-x-3 sm:grid-cols-5">
                {FIGURES.map(([field, label]) => (
                  <div key={field}>
                    <dt className="text-xs text-content-muted">{label}</dt>
                    <dd className="tabular-nums">{amount(of[field])}</dd>
                  </div>
                ))}
              </dl>
            </li>
          ))}
        </ul>
      )}
      {securities.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2">
          <Shares title="By sector" unnamed="No sector said" shares={report.by_sector} currency={currency} />
          <Shares title="By country or region" unnamed="No country said" shares={report.by_geography} currency={currency} />
        </div>
      )}
    </div>
  );
}
