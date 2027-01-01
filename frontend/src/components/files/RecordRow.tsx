// One thing that was put in, as a line of the list: its name, where it stands, and whose account, which months and when.

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";

import type { FileRecord } from "@/lib/api/records";
import { useDates } from "@/lib/dates";
import { useNames } from "@/lib/names";

const TONES = {
  queued: "badge-muted",
  reading: "badge-warning",
  ask: "badge-warning",
  fail: "badge-error",
  gap: "badge-warning",
  done: "badge-success",
  recorded: "badge-success",
  waiting: "badge-warning",
  draft: "badge-muted",
  voided: "badge-muted",
} as const;

export function StatusTag({ status, rows }: { status: FileRecord["status"]; rows: number }) {
  const t = useTranslations("files.records");
  return <span className={`shrink-0 ${TONES[status]}`}>{status === "done" && rows === 0 ? t("status.read") : t(`status.${status}`, { count: rows })}</span>;
}

/** `3月` for a month of this year on a Chinese page, else the month with its year. */
export function useShortMonth() {
  const locale = useLocale();
  const dates = useDates();
  return (day: string) => {
    const [year, month] = day.split("-").map(Number);
    return locale === "zh" && year === new Date().getFullYear() ? `${month}月` : dates.month(day);
  };
}

/** Where a record leads: a file and what was typed open here or on their page. */
export function pageOfRecord(of: FileRecord): string | undefined {
  if (of.status === "waiting") return "/todo";
  if (of.kind === "note") return "/journal";
  if (of.kind === "price") return /^[A-Z]{3}$/.test(of.title) ? `/rates?currency=${of.title}` : "/assets";
  if (of.kind === "asset" || of.kind === "trade") return "/assets";
  return undefined;
}

export function RecordRow({ of, onOpen }: { of: FileRecord; onOpen: (id: string) => void }) {
  const t = useTranslations("files.records");
  const names = useNames();
  const dates = useDates();
  const month = useShortMonth();
  // The server writes what a person added as `Added 100 the name`, and its own accounts in English.
  const added = /^Added [\d.]+ (.*)$/.exec(of.title);
  const title = added ? t("added", { name: added[1] }) : of.title || t("untitled");
  const account = (name: string) => (name === "Investments" ? t("investments") : names.account(name));
  const href = pageOfRecord(of);
  const sub = [
    of.accounts.map(account).join(t("separator")),
    of.last_day ? t("periodOf", { month: month(of.last_day) }) : of.kind === "file" && t("noPeriod"),
    of.added_at && t(of.kind === "file" ? "uploadedAt" : "typedAt", { moment: dates.moment(of.added_at) }),
  ];
  const inside = (
    <>
      <span className="min-w-0 flex-1">
        <span className="flex items-center justify-between gap-2">
          <span className="min-w-0 break-all font-semibold">{title}</span>
          <StatusTag status={of.status} rows={of.rows} />
        </span>
        <span className="block text-xs text-content-muted">{sub.filter(Boolean).join(" · ")}</span>
      </span>
      <ChevronRight aria-hidden="true" className="h-4 w-4 shrink-0 text-content-faint" />
    </>
  );
  const row = "flex w-full items-center gap-1.5 py-2 pl-3 pr-2.5 text-left hover:bg-surface-muted";
  return (
    <div role="listitem" data-record={of.id} data-status={of.status}>
      {href ? (
        <Link href={href} className={row}>
          {inside}
        </Link>
      ) : (
        <button type="button" onClick={() => onOpen(of.id)} className={row}>
          {inside}
        </button>
      )}
    </div>
  );
}
