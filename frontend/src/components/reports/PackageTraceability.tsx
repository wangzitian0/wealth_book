// The traceability appendix of a package: each line with the entries that make it and the files that they are from.
// On the screen a line is opened; on paper every line is open.

import Link from "next/link";
import { useState } from "react";

import type { Package } from "@/lib/api/queries";
import { day, money } from "@/lib/format";

type Line = NonNullable<Package["document"]["traceability"]>["lines"][number];

const REPORTS: Record<Line["statement"], string> = {
  balance_sheet: "Balance sheet",
  income_statement: "Income statement",
  cash_flow: "Cash flow",
  holdings: "Holdings",
  investment_performance: "Investment performance",
  annualized_income: "Annualized income schedule",
};

const BASIS = {
  files: ["badge-success", "From files"],
  typed: ["badge-muted", "Typed by hand"],
  none: ["badge-warning", "No source"],
} as const;

function TracedLine({ line }: { line: Line }) {
  const [open, setOpen] = useState(false);
  const [badge, label] = BASIS[line.basis];
  return (
    <li className="px-4 py-2">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex w-full justify-between gap-3 text-left">
        <span className="min-w-0 break-words">
          {line.line} <span className={`${badge} ml-1`}>{label}</span>
        </span>
        <span className="shrink-0 tabular-nums">{line.amount === null ? "No value" : money(line.amount, line.currency)}</span>
      </button>
      <ul aria-label={`Sources of ${line.line}`} className={`mt-1 space-y-1 text-xs text-content-muted ${open ? "" : "hidden print:block"}`}>
        {line.entries.length === 0 && <li>No entry makes this line.</li>}
        {line.entries.map((entry, index) => (
          <li key={index} className="border-t pt-1">
            <p className="flex justify-between gap-3">
              <span className="min-w-0 break-words">
                {day(entry.day)} · {entry.memo}
              </span>
              <span className="shrink-0 tabular-nums">{money(entry.amount, line.currency)}</span>
            </p>
            {entry.sources.map((source, place) => (
              <p key={place} className="break-words pl-3">
                <Link href={`/files/${source.file_id}`} className="text-accent hover:underline">
                  {source.file_name}
                </Link>
                {source.position !== null && `, row ${source.position}: ${source.text}`}
              </p>
            ))}
            {entry.sources.length === 0 && entry.typed && <p className="pl-3">Typed by hand</p>}
          </li>
        ))}
      </ul>
    </li>
  );
}

export function PackageTraceability({ appendix }: { appendix: NonNullable<Package["document"]["traceability"]> }) {
  const reports = [...new Set(appendix.lines.map((line) => line.statement))];
  return (
    <section aria-label="Traceability appendix" className="space-y-3 text-sm">
      {reports.map((report) => (
        <div key={report} className="card">
          <h4 className="border-b px-4 py-2 font-semibold">{REPORTS[report]}</h4>
          <ul className="divide-y">
            {appendix.lines
              .filter((line) => line.statement === report)
              .map((line, index) => (
                <TracedLine key={index} line={line} />
              ))}
          </ul>
        </div>
      ))}
    </section>
  );
}
