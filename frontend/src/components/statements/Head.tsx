// The top of the three statements: three numbers, and beside them on a wide screen, under them on a narrow one, how
// they changed over the period in buckets that are finer than the period.

import { useLocale, useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { useDates } from "@/lib/dates";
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

/** What the chart calls its buckets: in full, and short enough to stand under the time axis. */
export function useBuckets(by: Bucket, points: Of[]) {
  const t = useTranslations("statements.period");
  const locale = useLocale();
  const { day, month, span } = useDates();
  const name = (of: Of) => {
    if (by === "month") return month(of.start_date);
    if (by === "day") return day(of.start_date);
    return t("range", span(of.start_date, of.end_date));
  };
  const years = new Set(points.map((of) => of.start_date.slice(0, 4))).size > 1;
  const under = new Intl.DateTimeFormat(locale, {
    month: "short",
    ...(by === "month" ? (years ? { year: "2-digit" } : {}) : { day: "numeric" }),
  });
  return {
    labels: points.map(name),
    short: points.map((of) => under.format(new Date(`${of.start_date}T00:00:00`))),
  };
}

interface Props {
  /** The three numbers, each with its name. Null: there is no figure, which is not zero. */
  numbers: [string, string | null][];
  currency: string;
  title: string;
  /** The chart; nothing while it is read. */
  children: ReactNode;
}

export function StatementHead({ numbers, currency, title, children }: Props) {
  const t = useTranslations("statements");
  return (
    // By the room that it has, which in a column of a wide screen is less than the window: narrow, the three numbers
    // are one row over the chart.
    <div className="[container-type:inline-size]">
      <div className="flex flex-col gap-3 [@container(min-width:36rem)]:flex-row">
        <dl
          aria-label={t("summary")}
          className="grid grid-cols-3 gap-1.5 [@container(min-width:36rem)]:flex [@container(min-width:36rem)]:basis-56 [@container(min-width:36rem)]:flex-col [@container(min-width:36rem)]:gap-3"
        >
          {numbers.map(([name, amount]) => (
            <div key={name} className="card card-metric min-w-0 flex-1 !px-1.5 !py-2 [@container(min-width:36rem)]:!px-4 [@container(min-width:36rem)]:!py-3">
              <dt className="text-xs text-content-muted [@container(min-width:36rem)]:text-sm">{name}</dt>
              <dd
                className={`break-words text-[13px] font-bold tabular-nums tracking-tight [@container(min-width:36rem)]:text-xl [@container(min-width:36rem)]:tracking-normal ${amount !== null && isNegative(amount) ? "text-status-error" : ""}`}
              >
                {/* It breaks between the currency and the figure where one line does not hold both. */}
                {amount === null ? "—" : money(amount, currency).replace("\u00a0", " ")}
              </dd>
            </div>
          ))}
        </dl>
        <section aria-label={title} className="card card-chart min-w-0 flex-1 p-4">
          <h2 className="mb-2 text-sm font-semibold">{title}</h2>
          {children}
        </section>
      </div>
    </div>
  );
}
