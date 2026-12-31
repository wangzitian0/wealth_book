// Which months of each account the files hold, the days that they lack or show twice, how old the latest one is and
// the balance that it ends with.

import { useTranslations } from "next-intl";

import type { Coverage as Report } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";

export function Coverage({ report }: { report: Report }) {
  const t = useTranslations("files.coverage");
  const dates = useDates();
  if (report.items.length === 0) return null;
  const span = ({ start, end }: { start: string; end: string }) =>
    start === end ? dates.day(start) : `${dates.day(start)} – ${dates.day(end)}`;
  return (
    <section aria-label={t("title")} className="card">
      <h2 className="border-b px-4 py-2 text-sm font-semibold">{t("title")}</h2>
      <ul className="divide-y">
        {report.items.map((of) => {
          const missing = new Set(of.missing);
          return (
            <li key={of.account_id} aria-label={of.name} className="space-y-1.5 px-4 py-3 text-sm">
              <div className="flex items-start justify-between gap-3">
                <p className="min-w-0 break-words font-medium">
                  {of.name} <span className="text-xs font-normal text-content-muted">{of.currency}</span>
                </p>
                <span className={of.stale ? "badge-warning" : "badge-success"}>
                  {of.stale ? t("old") : t("upToDate")}
                </span>
              </div>
              <p className="text-xs text-content-muted">
                {t("latest", { day: dates.day(of.latest), days: Math.max(of.days_old, 0) })}
                {of.balance !== null && t("latestBalance", { amount: money(of.balance, of.currency) })}
              </p>
              <ul aria-label={t("months", { name: of.name })} className="flex flex-wrap gap-1">
                {[...of.months, ...of.missing].sort().map((each) => (
                  <li key={each} className={missing.has(each) ? "badge-warning" : "badge-muted"}>
                    {dates.month(each)}
                    {missing.has(each) && (
                      <>
                        {t("missing")}
                        {/* The files are dropped at the top of this page. */}
                        <a
                          href="#upload"
                          aria-label={t("uploadOf", { month: dates.month(each), name: of.name })}
                          className="underline"
                        >
                          {t("upload")}
                        </a>
                      </>
                    )}
                  </li>
                ))}
              </ul>
              {of.gaps.map((gap) => (
                <p key={gap.start} className="text-xs text-status-warning">
                  {t("gap", { span: span(gap) })}
                </p>
              ))}
              {of.overlaps.map((overlap) => (
                <p key={overlap.start} className="text-xs text-content-muted">
                  {t("overlap", { span: span(overlap) })}
                </p>
              ))}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
