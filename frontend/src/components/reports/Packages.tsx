// The reports of a period, frozen: they stay as they were made while the books change.

import Link from "next/link";

import type { Package, PackageSummary } from "@/lib/api/queries";
import { day, moment } from "@/lib/format";

import { Loading } from "../ui";
import { BalanceSheet } from "./BalanceSheet";
import { CashFlow } from "./CashFlow";
import { Holdings } from "./Holdings";
import { IncomeStatement } from "./IncomeStatement";

const EXPORTS = [
  ["csv", "CSV"],
  ["json", "JSON"],
  ["zip", "ZIP"],
] as const;

const period = (of: PackageSummary) => `${day(of.start_date)} to ${day(of.end_date)}`;

function Frozen({ of }: { of: Package }) {
  const { balance_sheet, income_statement, cash_flow, holdings, quality } = of.document;
  return (
    <article aria-label="Frozen package" className="space-y-4">
      <div className="card space-y-2 p-4">
        <h2 className="font-semibold">{period(of)}</h2>
        <p className="text-sm text-content-muted">
          Frozen {moment(of.created_at)}, in {of.currency}. Data quality then: {quality.score} of 100, grade{" "}
          {quality.grade}.
        </p>
        <p className="flex flex-wrap gap-2">
          {EXPORTS.map(([format, label]) => (
            <a key={format} href={`/api/reports/packages/${of.id}/export?format=${format}`} download className="btn-secondary">
              Download {label}
            </a>
          ))}
        </p>
      </div>
      <h3 className="text-lg font-semibold">Balance sheet</h3>
      <BalanceSheet report={balance_sheet} />
      <h3 className="text-lg font-semibold">Income statement</h3>
      <IncomeStatement report={income_statement} />
      <h3 className="text-lg font-semibold">Cash flow</h3>
      <CashFlow report={cash_flow} />
      <h3 className="text-lg font-semibold">Holdings</h3>
      <Holdings report={holdings} />
    </article>
  );
}

interface Props {
  /** The period that is chosen above: a new package is of it. */
  start: string;
  end: string;
  packages?: PackageSummary[];
  chosen?: Package;
  freezing: boolean;
  address: (id: string) => string;
  onFreeze: () => void;
}

export function Packages({ start, end, packages, chosen, freezing, address, onFreeze }: Props) {
  return (
    <div className="space-y-4">
      <div className="card flex flex-wrap items-center justify-between gap-3 p-4">
        <p className="text-sm text-content-muted">
          A package keeps the reports of a period as they are now, to hand on or to keep for a year.
        </p>
        <button type="button" onClick={onFreeze} disabled={freezing} className="btn-secondary">
          {freezing ? "Freezing…" : `Freeze ${day(start)} – ${day(end)}`}
        </button>
      </div>
      {!packages && <Loading label="Loading the packages" />}
      {packages?.length === 0 && <p className="text-sm text-content-muted">No package yet.</p>}
      {packages !== undefined && packages.length > 0 && (
        <ul aria-label="Packages" className="card divide-y">
          {packages.map((each) => (
            <li key={each.id}>
              <Link
                href={address(each.id)}
                aria-current={chosen?.id === each.id ? "true" : undefined}
                className="flex flex-wrap justify-between gap-2 px-4 py-2 text-sm hover:bg-surface-muted aria-[current]:bg-accent-muted"
              >
                <span className="font-medium">{period(each)}</span>
                <span className="text-content-muted">Frozen {moment(each.created_at)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {chosen && <Frozen of={chosen} />}
    </div>
  );
}
