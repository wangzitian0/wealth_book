// Net worth at the end of each month as a small line. A piece of it is dashed where a month at one of its ends lacks a
// statement. The amounts are the server's text: their numbers only place the marks.

import { useTranslations } from "next-intl";

import type { NetWorth } from "@/lib/api/queries";
import { type Held, stateOf } from "@/lib/coverage";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";

const WIDTH = 112;
const HEIGHT = 44;
const EDGE = 5;

export function Trend({ report, held }: { report: NetWorth; held: Held[] }) {
  const t = useTranslations("home");
  const { month } = useDates();
  const { points, currency } = report;
  if (points.length < 2) return null; // one month is no line
  const values = points.map((each) => Number(each.net_assets));
  const low = Math.min(...values);
  const range = Math.max(...values) - low || 1;
  const x = (at: number) => EDGE + (at * (WIDTH - 2 * EDGE)) / (points.length - 1);
  const y = (at: number) => HEIGHT - EDGE - ((values[at] - low) / range) * (HEIGHT - 2 * EDGE);
  const lacking = points.map((each) => stateOf(held, [each.as_of_date.slice(0, 7)]) !== "full");
  const said = (at: number) => ({ month: month(points[at].as_of_date), amount: money(points[at].net_assets, currency) });
  const [from, to] = [said(0), said(points.length - 1)];
  return (
    <svg
      viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      width={WIDTH}
      height={HEIGHT}
      role="img"
      aria-label={t("trend", { from: from.month, first: from.amount, to: to.month, last: to.amount })}
      // Beside the figure while some room is left there, under it when the figure takes all.
      className="relative z-[1] h-auto min-w-12 max-w-28 flex-1 basis-12 text-accent"
    >
      {points.slice(1).map((each, at) => (
        <line
          key={each.as_of_date}
          x1={x(at)}
          y1={y(at)}
          x2={x(at + 1)}
          y2={y(at + 1)}
          stroke="currentColor"
          strokeWidth={2}
          strokeLinecap="round"
          strokeDasharray={lacking[at] || lacking[at + 1] ? "1 4" : undefined}
        />
      ))}
      {points.map((each, at) => (
        <circle key={each.as_of_date} cx={x(at)} cy={y(at)} r={at === points.length - 1 ? 4 : 2} fill="currentColor">
          <title>{`${said(at).month}: ${said(at).amount}`}</title>
        </circle>
      ))}
    </svg>
  );
}
