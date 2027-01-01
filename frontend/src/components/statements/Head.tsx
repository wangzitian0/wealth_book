// The top of the three statements: three numbers, and beside them on a wide screen, under them on a narrow one, how
// they changed over the period in buckets that are finer than the period.

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { useDates } from "@/lib/dates";
import { type Held, monthsBetween, stateOf } from "@/lib/coverage";
import { isNegative } from "@/lib/decimal";
import { money } from "@/lib/format";
import type { Days } from "@/lib/span";

export type Bucket = "day" | "week" | "month";

/** A month is shown by day, a quarter by week, a year by month; other days by what their length calls for. */
export function bucketOf({ by, start, end }: Days): Bucket {
  if (by) return ({ m: "day", q: "week", y: "month" } as const)[by];
  const days = (Date.parse(end) - Date.parse(start)) / 86_400_000 + 1;
  return days <= 31 ? "day" : days <= 92 ? "week" : "month";
}

interface Of {
  start_date: string;
  end_date: string;
}

/** What the chart says of its buckets, and which of them no statement covers. */
export function useBuckets(by: Bucket, points: Of[], held: Held[]) {
  const t = useTranslations("statements.period");
  const { day, month } = useDates();
  const name = (of: Of) => {
    if (by === "month") return month(of.start_date);
    if (by === "day") return day(of.start_date);
    return t("range", { start: day(of.start_date), end: day(of.end_date) });
  };
  const first = points[0];
  const last = points.at(-1);
  const ends: [string, string] =
    by === "month"
      ? [first ? month(first.start_date) : "", last ? month(last.start_date) : ""]
      : [first ? day(first.start_date) : "", last ? day(last.end_date) : ""];
  return {
    labels: points.map(name),
    ends,
    lacking: points.map((of) => stateOf(held, monthsBetween(of.start_date, of.end_date)) === "none"),
  };
}

interface Props {
  /** The three numbers, each with its name. */
  numbers: [string, string][];
  currency: string;
  title: string;
  /** The chart; nothing while it is read. */
  children: ReactNode;
}

export function StatementHead({ numbers, currency, title, children }: Props) {
  const t = useTranslations("statements");
  return (
    <div className="flex flex-wrap items-stretch gap-3">
      <dl aria-label={t("summary")} className="flex min-w-0 flex-1 basis-56 flex-col gap-3">
        {numbers.map(([name, amount]) => (
          <div key={name} className="card card-metric flex-1 px-4 py-3">
            <dt className="text-sm text-content-muted">{name}</dt>
            <dd className={`break-words text-xl font-bold tabular-nums ${isNegative(amount) ? "text-status-error" : ""}`}>
              {money(amount, currency)}
            </dd>
          </div>
        ))}
      </dl>
      <section aria-label={title} className="card card-chart min-w-0 flex-[3] basis-80 p-4">
        <h2 className="mb-2 text-sm font-semibold">{title}</h2>
        {children}
      </section>
    </div>
  );
}
