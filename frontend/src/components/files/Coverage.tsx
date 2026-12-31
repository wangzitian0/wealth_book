// Which months of each account the files hold, as a grid of accounts by months: a month that is missing opens the
// upload. Below it, for each account, how old the latest file is, the balance that it ends with and the days that no
// file or two files show.

import { useTranslations } from "next-intl";

import type { Coverage as Report } from "@/lib/api/queries";
import { monthsBetween } from "@/lib/coverage";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";

type Held = Report["items"][number];

interface Props {
  report: Report;
  onUpload: (name: string, month: string) => void;
}

function Grid({ items, onUpload }: { items: Held[]; onUpload: Props["onUpload"] }) {
  const t = useTranslations("files.coverage");
  const grid = useTranslations("pages.coverage");
  const dates = useDates();
  const spoken = items.flatMap((of) => [...of.months, ...of.missing]).sort();
  const months = spoken.length ? monthsBetween(`${spoken[0]}-01`, `${spoken.at(-1)}-01`) : [];
  const held = items.reduce((sum, of) => sum + of.months.length, 0);
  const missing = items.reduce((sum, of) => sum + of.missing.length, 0);
  return (
    <section aria-label={t("title")} className="card">
      <p className="border-b px-4 py-2 text-sm font-semibold">
        {grid("summary", { missing, held, expected: held + missing })}
      </p>
      <div className="overflow-x-auto">
        <table aria-label={grid("grid")} className="min-w-full text-sm">
          <thead>
            <tr className="text-xs text-content-muted">
              <th scope="col" className="sticky left-0 bg-surface-card px-3 py-2 text-left font-medium">
                {grid("account")}
              </th>
              {months.map((month) => (
                <th key={month} scope="col" className="whitespace-nowrap px-2 py-2 font-medium">
                  {dates.month(month)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {items.map((of) => {
              const name = `${of.name} ${of.currency}`;
              return (
                <tr key={of.account_id} className="border-t">
                  <th scope="row" className="sticky left-0 bg-surface-card px-3 py-2 text-left font-medium">
                    {of.name} <span className="text-xs font-normal text-content-muted">{of.currency}</span>
                  </th>
                  {months.map((month) => (
                    <td key={month} className="px-2 py-1 text-center">
                      {of.months.includes(month) ? (
                        <span
                          role="img"
                          aria-label={grid("held", { name, month: dates.month(month) })}
                          className="badge-success"
                        >
                          ✓
                        </span>
                      ) : of.missing.includes(month) ? (
                        <button
                          type="button"
                          aria-label={t("uploadOf", { month: dates.month(month), name: of.name })}
                          className="rounded-md border border-dashed border-status-warning px-2 py-0.5 text-status-warning"
                          onClick={() => onUpload(of.name, month)}
                        >
                          +
                        </button>
                      ) : (
                        // Before the first file of the account, or after its last one: nothing is expected.
                        <span aria-hidden="true" className="text-content-muted">
                          ·
                        </span>
                      )}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function Coverage({ report, onUpload }: Props) {
  const t = useTranslations("files.coverage");
  const grid = useTranslations("pages.coverage");
  const dates = useDates();
  if (report.items.length === 0) return <p className="card p-8 text-center text-sm text-content-muted">{grid("empty")}</p>;
  const span = ({ start, end }: { start: string; end: string }) =>
    start === end ? dates.day(start) : `${dates.day(start)} – ${dates.day(end)}`;
  return (
    <div className="space-y-4">
      <Grid items={report.items} onUpload={onUpload} />
      <ul aria-label={grid("accounts")} className="card divide-y">
        {report.items.map((of) => (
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
        ))}
      </ul>
    </div>
  );
}
