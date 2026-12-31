// What a thing was worth, or how much of it was held, over time: it stays as it is up to the day that it changes, so the
// line goes in steps. The values are the server's text: their numbers only place the marks.

import { useState } from "react";

import { useDates } from "@/lib/dates";

export interface Panel {
  name: string;
  /** One for each day. */
  values: string[];
  said: (value: string) => string;
}

export function StepChart({ days, panels }: { days: string[]; panels: Panel[] }) {
  const dates = useDates();
  const [at, setAt] = useState<number>();
  const times = days.map((day) => Date.parse(day));
  const span = times[times.length - 1]! - times[0]! || 1;
  const along = (place: number) => ((times[place]! - times[0]!) / span) * 100;
  const shown = at ?? days.length - 1;

  /** The day whose value holds where the pointer is. */
  function point(event: React.PointerEvent<HTMLDivElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const time = times[0]! + ((event.clientX - box.left) / box.width) * span;
    setAt(Math.max(0, times.findLastIndex((of) => of <= time)));
  }

  return (
    <div className="space-y-3">
      <p className="text-xs text-content-muted">{dates.day(days[shown]!)}</p>
      {panels.map((panel) => {
        const most = panel.values.reduce((found, each) => (Number(each) > Number(found) ? each : found), "0");
        const up = (value: string) => (Number(value) / (Number(most) || 1)) * 100;
        const path = panel.values
          .map((value, place) =>
            place === 0 ? `M${along(0)},${100 - up(value)}` : `H${along(place)}V${100 - up(value)}`,
          )
          .join("");
        return (
          <figure key={panel.name} aria-label={panel.name}>
            <figcaption className="flex justify-between gap-3 text-xs text-content-muted">
              <span>{panel.name}</span>
              <span className="text-sm font-semibold tabular-nums text-content">{panel.said(panel.values[shown]!)}</span>
            </figcaption>
            <p className="text-xs tabular-nums text-content-muted">{panel.said(most)}</p>
            <div className="relative h-24 touch-pan-y" onPointerMove={point} onPointerDown={point}>
              <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full overflow-visible">
                <line x1="0" x2="100" y1="100" y2="100" stroke="var(--border)" vectorEffect="non-scaling-stroke" />
                <path d={path} fill="none" stroke="var(--series-1)" strokeWidth={2} vectorEffect="non-scaling-stroke" />
                <line
                  x1={along(shown)}
                  x2={along(shown)}
                  y1="0"
                  y2="100"
                  stroke="var(--foreground-muted)"
                  strokeDasharray="2 3"
                  vectorEffect="non-scaling-stroke"
                />
              </svg>
            </div>
          </figure>
        );
      })}
      <p className="flex justify-between text-xs text-content-muted">
        <span>{dates.day(days[0]!)}</span>
        <span>{dates.day(days[days.length - 1]!)}</span>
      </p>
    </div>
  );
}
