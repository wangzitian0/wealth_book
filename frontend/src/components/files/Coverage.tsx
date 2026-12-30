// Which months of each account the files hold, the days that they lack or show twice, how old the latest one is and
// the balance that it ends with.

import type { Coverage as Report } from "@/lib/api/queries";
import { day, money, month } from "@/lib/format";

function age(days: number) {
  if (days <= 0) return "";
  return days === 1 ? ", 1 day ago" : `, ${days} days ago`;
}

const span = ({ start, end }: { start: string; end: string }) =>
  start === end ? day(start) : `${day(start)} – ${day(end)}`;

export function Coverage({ report }: { report: Report }) {
  if (report.items.length === 0) return null;
  return (
    <section aria-label="Statement coverage" className="card">
      <h2 className="border-b px-4 py-2 text-sm font-semibold">Statement coverage</h2>
      <ul className="divide-y">
        {report.items.map((of) => {
          const missing = new Set(of.missing);
          return (
            <li key={of.account_id} aria-label={of.name} className="space-y-1.5 px-4 py-3 text-sm">
              <div className="flex items-start justify-between gap-3">
                <p className="min-w-0 break-words font-medium">
                  {of.name} <span className="text-xs font-normal text-content-muted">{of.currency}</span>
                </p>
                <span className={of.stale ? "badge-warning" : "badge-success"}>{of.stale ? "Old" : "Up to date"}</span>
              </div>
              <p className="text-xs text-content-muted">
                The latest file reaches {day(of.latest)}
                {age(of.days_old)}.{of.balance !== null && ` Balance ${money(of.balance, of.currency)}.`}
              </p>
              <ul aria-label={`Months of ${of.name}`} className="flex flex-wrap gap-1">
                {[...of.months, ...of.missing].sort().map((each) => (
                  <li key={each} className={missing.has(each) ? "badge-warning" : "badge-muted"}>
                    {month(`${each}-01`)}
                    {missing.has(each) && (
                      <>
                        {" missing · "}
                        {/* The files are dropped at the top of this page. */}
                        <a href="#upload" aria-label={`Upload ${month(`${each}-01`)} of ${of.name}`} className="underline">
                          Upload
                        </a>
                      </>
                    )}
                  </li>
                ))}
              </ul>
              {of.gaps.map((gap) => (
                <p key={gap.start} className="text-xs text-status-warning">
                  No file covers {span(gap)}.
                </p>
              ))}
              {of.overlaps.map((overlap) => (
                <p key={overlap.start} className="text-xs text-content-muted">
                  Two files both show {span(overlap)}. What both list is counted once.
                </p>
              ))}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
