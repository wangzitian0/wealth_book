"use client";

// What was read from the files that were sent from this page: their rows, how many wait for a word, and the way to
// their transactions.

import Link from "next/link";
import { useTranslations } from "next-intl";

import { useAllRows } from "@/lib/api/pages";
import type { FileRecord } from "@/lib/api/records";
import { iso, today } from "@/lib/period";

/** Audit on the month, the quarter or the year that holds all of the days; on all time where they span years. */
function audit(files: FileRecord[]): string {
  const first = files.flatMap((of) => of.first_day ?? []).sort()[0];
  const last = files.flatMap((of) => of.last_day ?? []).sort().at(-1);
  if (!first || !last || first.slice(0, 4) !== last.slice(0, 4)) return "/transactions";
  const year = Number(last.slice(0, 4));
  const month = (day: string) => Number(day.slice(5, 7));
  const quarter = (day: string) => Math.ceil(month(day) / 3);
  const [period, through] =
    month(first) === month(last)
      ? ["1M", month(last)]
      : quarter(first) === quarter(last)
        ? ["1Q", quarter(last) * 3]
        : ["1Y", 12];
  const end = iso(new Date(year, through as number, 0));
  return `/transactions?period=${period}&end=${end < today() ? end : today()}`;
}

export function ReadFiles({ files }: { files: FileRecord[] }) {
  const t = useTranslations("files.records");
  const all = useAllRows().data;
  const ids = new Set(files.map((of) => of.id));
  const rows = files.reduce((sum, of) => sum + of.rows, 0);
  const mine = new Set(all?.rows.filter((of) => ids.has(of.file_id)).map((of) => of.id));
  const waiting = new Set(
    all?.said
      .filter((of) => mine.has(of.row_id) && of.category === "TO_CONFIRM" && !of.transfer && !of.typed)
      .map((of) => of.transaction_id),
  ).size;
  return (
    <section aria-label={t("read")}>
      <Link href={audit(files)} className={`card block space-y-1 px-3.5 py-3 text-sm ${waiting ? "card-action" : ""}`}>
        <span className="block font-bold">{t("readRows", { count: rows })}</span>
        {all && <span className="block text-xs text-content-muted">{t("toConfirm", { count: waiting })}</span>}
        <span className="block text-accent">{t("seeAudit")} ›</span>
      </Link>
    </section>
  );
}
