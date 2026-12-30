// The flows of a cash flow statement, drawn: under each activity what came in and from where, and what went out and to
// what. A ribbon is as wide as its money. The numbers only draw: what is written is the server's text.

import type { CashFlow } from "@/lib/api/queries";
import { money } from "@/lib/format";

type Line = CashFlow["operating"][number];

const ACTIVITIES = [
  ["operating", "Operating", "var(--series-1)"],
  ["investing", "Investing", "var(--series-2)"],
  ["financing", "Financing", "var(--series-3)"],
] as const;

/** The height of the ribbons of the side with the most money, and what a line has at least for its two rows. */
const TALLEST = 160;
const SLOT = 40;

const size = (line: Line) => Math.abs(Number(line.amount));
const sum = (numbers: number[]) => numbers.reduce((total, each) => total + each, 0);

interface SideProps {
  title: string;
  color: string;
  out: boolean;
  lines: Line[];
  scale: number; // px of one unit of money
  currency: string;
}

/** One activity in one direction: the whole on one side, a ribbon to each of its lines on the other. */
function Side({ title, color, out, lines, scale, currency }: SideProps) {
  const widths = lines.map((line) => Math.max(size(line) * scale, 1));
  const slots = widths.map((width) => Math.max(width + 6, SLOT));
  const height = sum(slots);
  const whole = sum(widths);
  // At the whole the ribbons lie on each other without a gap; each ends in the middle of its own line.
  const from = widths.map((_, index) => (height - whole) / 2 + sum(widths.slice(0, index)));
  const to = widths.map((width, index) => sum(slots.slice(0, index)) + (slots[index] - width) / 2);
  return (
    <div role="group" aria-label={title} className={`flex ${out ? "flex-row-reverse text-right" : ""}`}>
      <p className="flex w-20 shrink-0 items-center text-sm font-medium">{title}</p>
      <div className="relative w-1.5 shrink-0">
        <span className="absolute w-full rounded-sm" style={{ top: from[0], height: whole, background: color }} />
      </div>
      <svg
        viewBox={`0 0 100 ${height}`}
        preserveAspectRatio="none"
        style={{ height }}
        className={`min-w-0 flex-1 ${out ? "-scale-x-100" : ""}`}
        aria-hidden="true"
      >
        {lines.map((line, index) => {
          const [a, b, width] = [from[index], to[index], widths[index]];
          return (
            <path
              key={line.line_id}
              d={`M0 ${a}C50 ${a} 50 ${b} 100 ${b}V${b + width}C50 ${b + width} 50 ${a + width} 0 ${a + width}Z`}
              fill={color}
              className="opacity-40 hover:opacity-70"
            >
              <title>{`${line.subcategory}: ${money(line.amount, currency)}`}</title>
            </path>
          );
        })}
      </svg>
      <div className="relative w-1.5 shrink-0">
        {lines.map((line, index) => (
          <span
            key={line.line_id}
            className="absolute w-full rounded-sm"
            style={{ top: to[index], height: widths[index], background: color }}
          />
        ))}
      </div>
      <ul className="w-1/2 shrink-0 sm:w-2/5">
        {lines.map((line, index) => (
          <li key={line.line_id} style={{ height: slots[index] }} className="flex flex-col justify-center px-2">
            <span className="truncate text-sm leading-tight" title={line.subcategory}>
              {line.subcategory}
            </span>
            <span className="text-xs tabular-nums text-content-muted">{money(line.amount, currency)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function CashFlowChart({ report }: { report: CashFlow }) {
  const sides = ACTIVITIES.flatMap(([key, name, color]) =>
    [false, true].map((out) => ({
      title: `${name} ${out ? "out" : "in"}`,
      color,
      out,
      // A line without an amount has no rate: the statement says so, and there is no width to draw.
      lines: report[key].filter((line) => (out ? Number(line.amount) < 0 : Number(line.amount) > 0)),
    })),
  ).filter((side) => side.lines.length > 0);
  if (sides.length === 0) return null;
  const scale = TALLEST / Math.max(...sides.map((side) => sum(side.lines.map(size))));
  return (
    <section aria-label="Cash flow chart" className="card">
      <h2 className="border-b px-4 py-2 text-sm font-semibold">Where the cash came from and went to</h2>
      <div className="space-y-4 px-4 py-3">
        {sides.map((side) => (
          <Side key={side.title} {...side} scale={scale} currency={report.currency} />
        ))}
      </div>
    </section>
  );
}
