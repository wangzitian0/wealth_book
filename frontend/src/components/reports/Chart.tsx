"use client";

// Lines or bars of amounts over time. The amounts are the server's text: their numbers only place the marks.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { figure, money } from "@/lib/format";

export interface Series {
  name: string;
  values: string[];
}

interface Props {
  kind: "line" | "bars";
  currency: string;
  /** What each place along the time axis is called. */
  labels: string[];
  series: Series[];
  /** Said with the place that is pointed at, and drawn nowhere. */
  also?: Series;
}

const COLORS = ["var(--series-1)", "var(--series-2)"];

export function Chart({ kind, currency, labels, series, also }: Props) {
  const [at, setAt] = useState<number>();
  const t = useTranslations("statements.chart");
  // The scale holds zero and every amount, so that its two ends are amounts that the server said, or zero.
  const amounts = series.flatMap((each) => each.values);
  const top = amounts.reduce((found, each) => (Number(each) > Number(found) ? each : found), "0");
  const bottom = amounts.reduce((found, each) => (Number(each) < Number(found) ? each : found), "0");
  const range = Number(top) - Number(bottom) || 1;
  const up = (amount: string | number) => ((Number(amount) - Number(bottom)) / range) * 100;
  const along = (place: number) => ((place + 0.5) / labels.length) * 100;
  const said = (place: number) =>
    [...series, ...(also ? [also] : [])].map((each) => `${each.name} ${money(each.values[place]!, currency)}`);

  return (
    <div>
      {series.length > 1 && (
        <ul aria-label={t("legend")} className="mb-3 flex flex-wrap gap-4 text-xs text-content-muted">
          {series.map((each, index) => (
            <li key={each.name} className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm" style={{ background: COLORS[index] }} />
              {each.name}
            </li>
          ))}
        </ul>
      )}
      <div className="flex gap-2">
        <div className="flex shrink-0 flex-col justify-between text-right text-xs tabular-nums text-content-muted">
          <span>{figure(top, currency)}</span>
          <span>{figure(bottom, currency)}</span>
        </div>
        <div className="relative my-2 h-44 flex-1" onPointerLeave={() => setAt(undefined)}>
          <div className="absolute inset-x-0 border-t" style={{ bottom: `${up(0)}%` }} />
          {kind === "line" && (
            <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full overflow-visible">
              {series.map((each, index) => (
                <polyline
                  key={each.name}
                  points={each.values.map((value, place) => `${along(place)},${100 - up(value)}`).join(" ")}
                  fill="none"
                  stroke={COLORS[index]}
                  strokeWidth={2}
                  strokeLinejoin="round"
                  strokeLinecap="round"
                  vectorEffect="non-scaling-stroke"
                />
              ))}
            </svg>
          )}
          <div className="absolute inset-0 flex">
            {labels.map((label, place) => (
              <button
                key={label}
                type="button"
                tabIndex={kind === "bars" ? undefined : -1} // a line can have a place for each day: its table says them
                aria-label={`${label}: ${said(place).join(", ")}`}
                onPointerEnter={() => setAt(place)}
                onFocus={() => setAt(place)}
                onClick={() => setAt(place)}
                onBlur={() => setAt(undefined)}
                className={`flex h-full min-w-0 flex-1 justify-center gap-0.5 px-px ${at === place ? "bg-surface-muted/50" : ""}`}
              >
                {kind === "bars" &&
                  series.map((each, index) => {
                    const value = Number(each.values[place]);
                    return (
                      <span key={each.name} className="relative h-full w-full max-w-4">
                        <span
                          className={`absolute inset-x-0 ${value < 0 ? "rounded-b" : "rounded-t"}`}
                          style={{
                            bottom: `${up(Math.min(value, 0))}%`,
                            height: `${(Math.abs(value) / range) * 100}%`,
                            background: COLORS[index],
                          }}
                        />
                      </span>
                    );
                  })}
              </button>
            ))}
          </div>
          {kind === "line" &&
            at !== undefined &&
            series.map((each, index) => (
              <span
                key={each.name}
                className="pointer-events-none absolute h-2 w-2 -translate-x-1/2 translate-y-1/2 rounded-full ring-2 ring-surface-card"
                style={{ left: `${along(at)}%`, bottom: `${up(each.values[at]!)}%`, background: COLORS[index] }}
              />
            ))}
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
      <p aria-hidden className="flex justify-between gap-2 text-xs text-content-muted">
        <span>{labels[0]}</span>
        <span>{labels.length > 1 && labels.at(-1)}</span>
      </p>
    </div>
  );
}
