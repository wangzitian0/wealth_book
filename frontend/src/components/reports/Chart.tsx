"use client";

// Two bars and a third amount for each bucket of time: a line where it is a level that goes on, a dot in each bucket
// where it is what came of that bucket alone. The amounts are the server's text: their numbers only place the marks and
// the round figures of the axis.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { figure, money, tick } from "@/lib/format";

export interface Series {
  name: string;
  /** Null: the bucket has no figure, which is not zero. */
  values: (string | null)[];
}

interface Props {
  currency: string;
  /** What each bucket is called. */
  labels: string[];
  /** The same, short: what the time axis says under the chart. */
  short: string[];
  bars: [Series, Series];
  line: Series;
  /** The third amount is what came of each bucket alone: no line joins one to the next. */
  apart?: boolean;
  /** The buckets that no statement covers: their bars are drawn hollow. */
  hollow?: boolean[];
}

const COLORS = ["var(--series-1)", "var(--series-2)"];
const LINE = "var(--foreground)";
/** How tall the outline of a bucket without a figure is, in percent of the chart. */
const STUB = 12;
/** About how many periods the time axis names: as many as a phone has room for. */
const NAMED = 6;

/** The round figures that the axis says: from under the lowest amount to over the highest, zero among them. */
function ticks(low: number, high: number): number[] {
  const rough = (high - low || 1) / 4;
  const ten = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((each) => each * ten).find((each) => each >= rough)!;
  const first = Math.floor(low / step);
  const last = Math.max(Math.ceil(high / step), first + 1);
  return Array.from({ length: last - first + 1 }, (_, at) => Number(((first + at) * step).toPrecision(12)));
}

export function Chart({ currency, labels, short, bars, line, apart = false, hollow = [] }: Props) {
  const [at, setAt] = useState<number>();
  const t = useTranslations("statements.chart");
  const series = [...bars, line];
  const amounts = series.flatMap((each) => each.values).filter((each): each is string => each !== null);
  const marks = ticks(Math.min(0, ...amounts.map(Number)), Math.max(0, ...amounts.map(Number)));
  const bottom = marks[0]!;
  const range = marks.at(-1)! - bottom;
  const every = Math.ceil(labels.length / NAMED);
  const up = (amount: string | number) => ((Number(amount) - bottom) / range) * 100;
  const along = (place: number) => ((place + 0.5) / labels.length) * 100;
  const said = (place: number) => {
    const words = [
      ...(hollow[place] ? [t("noStatement")] : []),
      ...series.flatMap((each) => {
        const value = each.values[place];
        return value === null || value === undefined ? [] : [`${each.name} ${money(value, currency)}`];
      }),
    ];
    return words.length > 0 ? words : ["—"]; // before the books begin
  };
  // The line breaks where a bucket has no figure.
  const runs: string[][] = [[]];
  line.values.forEach((value, place) => {
    if (value === null || apart) runs.push([]);
    if (value !== null) runs.at(-1)!.push(`${along(place)},${100 - up(value)}`);
  });

  return (
    <div>
      <ul aria-label={t("legend")} className="mb-3 flex flex-wrap gap-4 text-xs text-content-muted">
        {bars.map((each, index) => (
          <li key={each.name} className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm" style={{ background: COLORS[index] }} />
            {each.name}
          </li>
        ))}
        <li className="flex items-center gap-1.5">
          <span className={apart ? "h-1.5 w-1.5 rounded-full" : "h-0.5 w-4 rounded"} style={{ background: LINE }} />
          {line.name}
        </li>
        {hollow.some(Boolean) && (
          <li className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm border border-dashed border-content-muted" />
            {t("noStatement")}
          </li>
        )}
      </ul>
      <div className="flex gap-2">
        {/* The hidden copies give the column the width of its widest figure. */}
        <div aria-hidden className="relative my-2 shrink-0 text-right text-[11px] tabular-nums text-content-muted">
          {marks.map((mark) => (
            <span key={mark} className="invisible block h-0 overflow-hidden whitespace-nowrap">
              {tick(mark, currency)}
            </span>
          ))}
          {marks.map((mark) => (
            <span key={mark} data-tick className="absolute right-0 translate-y-1/2 whitespace-nowrap leading-none" style={{ bottom: `${up(mark)}%` }}>
              {tick(mark, currency)}
            </span>
          ))}
        </div>
        <div className="relative my-2 h-64 min-w-0 flex-1" onPointerLeave={() => setAt(undefined)}>
          {marks.map((mark) => (
            <div
              key={mark}
              className={`absolute inset-x-0 border-t ${mark === 0 ? "" : "opacity-40"}`}
              style={{ bottom: `${up(mark)}%` }}
            />
          ))}
          <div className="absolute inset-0 flex">
            {labels.map((label, place) => (
              <button
                key={label}
                type="button"
                aria-label={`${label}: ${said(place).join(", ")}`}
                onPointerEnter={() => setAt(place)}
                onFocus={() => setAt(place)}
                onClick={() => setAt(place)}
                onBlur={() => setAt(undefined)}
                className={`flex h-full min-w-0 flex-1 justify-center gap-px px-px ${at === place ? "bg-surface-muted/50" : ""}`}
              >
                {bars.map((each, index) => {
                  const value = Number(each.values[place] ?? 0);
                  // Without a figure in either, both are outlines: a zero beside a carried balance stays a zero.
                  const empty = hollow[place] && bars.every((of) => Number(of.values[place] ?? 0) === 0);
                  return (
                    <span key={each.name} className="relative h-full w-full max-w-5">
                      <span
                        data-hollow={hollow[place] ? "true" : undefined}
                        className={`absolute inset-x-0 ${value < 0 ? "rounded-b" : "rounded-t"} ${hollow[place] ? "border border-dashed" : ""}`}
                        style={{
                          bottom: `${up(Math.min(value, 0))}%`,
                          height: `${empty ? STUB : (Math.abs(value) / range) * 100}%`,
                          ...(hollow[place]
                            ? { borderColor: empty ? "var(--foreground-faint)" : COLORS[index] }
                            : { background: COLORS[index] }),
                        }}
                      />
                    </span>
                  );
                })}
              </button>
            ))}
          </div>
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true" className="pointer-events-none absolute inset-0 h-full w-full overflow-visible">
            {runs
              .filter((run) => run.length > 0)
              .map((run) => (
                <polyline
                  key={run[0]}
                  // A run of one bucket is a dot: its two ends are the same, and the round cap draws it.
                  points={(run.length > 1 ? run : [run[0], run[0]]).join(" ")}
                  fill="none"
                  stroke={LINE}
                  strokeWidth={run.length > 1 ? 2 : 5}
                  strokeLinejoin="round"
                  strokeLinecap="round"
                  vectorEffect="non-scaling-stroke"
                />
              ))}
          </svg>
          {at !== undefined && (
            <div
              role="status"
              className="card pointer-events-none absolute top-0 z-10 whitespace-nowrap px-3 py-2 text-xs tabular-nums shadow"
              style={at < labels.length / 2 ? { left: `${along(at)}%` } : { right: `${100 - along(at)}%` }}
            >
              <p className="font-semibold">{labels[at]}</p>
              {said(at).map((each) => (
                <p key={each}>{each}</p>
              ))}
            </div>
          )}
        </div>
      </div>
      {/* Under the buckets, as wide as they are. */}
      <div aria-hidden className="flex gap-2 text-[11px] text-content-muted">
        <div className="invisible h-0 shrink-0 overflow-hidden">
          {marks.map((mark) => (
            <span key={mark} className="block whitespace-nowrap tabular-nums">
              {tick(mark, currency)}
            </span>
          ))}
        </div>
        <div className="relative h-4 min-w-0 flex-1">
          {short.map((label, place) =>
            place % every === 0 ? (
              <span
                key={labels[place]}
                data-period
                className="absolute top-0 whitespace-nowrap"
                style={
                  place === 0
                    ? { left: 0 }
                    : along(place) > 90
                      ? { right: 0 }
                      : { left: `${along(place)}%`, transform: "translateX(-50%)" }
                }
              >
                {label}
              </span>
            ) : null,
          )}
        </div>
      </div>
      <details className="mt-2 text-xs">
        <summary className="cursor-pointer text-content-muted">{t("figures")}</summary>
        <div className="overflow-x-auto">
          <table className="w-full text-right tabular-nums">
            <thead className="text-content-muted">
              <tr>
                <th className="py-1 text-left font-medium">{t("period")}</th>
                {series.map((each) => (
                  <th key={each.name} className="px-1 py-1 font-medium">
                    {each.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {labels.map((label, place) => (
                <tr key={label} className="border-t">
                  <th className="py-1 text-left font-normal">
                    {label}
                    {hollow[place] && <span className="badge-muted ml-1">{t("noStatement")}</span>}
                  </th>
                  {series.map((each) => {
                    const value = each.values[place];
                    return (
                      <td key={each.name} className="px-1 py-1">
                        {value === null || value === undefined ? "—" : figure(value, currency)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}
