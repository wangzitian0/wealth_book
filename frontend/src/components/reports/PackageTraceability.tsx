// The traceability appendix of a package: each line with the entries that make it and the files that they are from.
// On the screen a line is opened; on paper every line is open.

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import type { Package } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";
import { useNames } from "@/lib/names";

type Line = NonNullable<Package["document"]["traceability"]>["lines"][number];

const BADGE = { files: "badge-success", typed: "badge-muted", mixed: "badge-muted", none: "badge-warning" } as const;

function TracedLine({ line }: { line: Line }) {
  const [open, setOpen] = useState(false);
  const t = useTranslations("statements");
  const { day } = useDates();
  const { path } = useNames();
  // A line of the cash flow is named by its labels.
  const name = line.statement === "cash_flow" ? path(line.line) : line.line;
  return (
    <li className="px-4 py-2">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex w-full justify-between gap-3 text-left">
        <span className="min-w-0 break-words">
          {name} <span className={`${BADGE[line.basis]} ml-1`}>{t(`trace.basis.${line.basis}`)}</span>
        </span>
        <span className="shrink-0 tabular-nums">{line.amount === null ? t("section.noValue") : money(line.amount, line.currency)}</span>
      </button>
      <ul aria-label={t("trace.sources", { line: name })} className={`mt-1 space-y-1 text-xs text-content-muted ${open ? "" : "hidden print:block"}`}>
        {line.entries.length === 0 && <li>{t("trace.noEntry")}</li>}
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
                {source.position !== null && t("trace.row", { position: String(source.position), text: String(source.text) })}
              </p>
            ))}
            {entry.sources.length === 0 && entry.typed && <p className="pl-3">{t("trace.basis.typed")}</p>}
          </li>
        ))}
      </ul>
    </li>
  );
}

export function PackageTraceability({ appendix }: { appendix: NonNullable<Package["document"]["traceability"]> }) {
  const reports = [...new Set(appendix.lines.map((line) => line.statement))];
  const t = useTranslations("statements.report");
  return (
    <section aria-label={t("traceability")} className="space-y-3 text-sm">
      {reports.map((report) => (
        <div key={report} className="card">
          <h4 className="border-b px-4 py-2 font-semibold">{t(report)}</h4>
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
