import { day } from "@/lib/format";
import { PRESETS, type Period } from "@/lib/period";

import { PeriodForm } from "./PeriodForm";

/** What of the address of the page a choice changes. A name without a value leaves the address. */
export type PeriodChange = { period?: string; start?: string; end?: string };

interface Props {
  period: Period;
  /** False while the first day of the books is not known: the range of `All` waits for it. */
  ready: boolean;
  /** The report is of one day: a period of one's own asks for its end only. */
  oneDay: boolean;
  onChange: (change: PeriodChange) => void;
}

const pressed = (on: boolean) =>
  `min-h-8 rounded px-2.5 py-1 text-xs font-medium ${on ? "bg-surface-card shadow-sm" : "text-content-muted hover:text-content"}`;
const STEP = "h-8 w-8 rounded border text-content-muted hover:text-content disabled:opacity-40";

/** The period of every report: a preset, a step to the one before or after, or two days of one's own. */
export function PeriodBar({ period, ready, oneDay, onChange }: Props) {
  const { preset, start, end, previousEnd, nextEnd } = period;
  return (
    <div className="space-y-2">
      <div role="group" aria-label="Reporting period" className="flex flex-wrap items-center gap-2">
        <div className="inline-flex flex-wrap gap-0.5 rounded-lg bg-surface-muted p-1">
          {PRESETS.map((each) => (
            <button
              key={each}
              type="button"
              aria-label={`Period ${each}`}
              aria-pressed={preset === each}
              className={pressed(preset === each)}
              onClick={() => onChange({ period: each === "All" ? undefined : each, start: undefined, end: undefined })}
            >
              {each}
            </button>
          ))}
          <button
            type="button"
            aria-label="Custom period"
            aria-pressed={preset === null}
            className={pressed(preset === null)}
            disabled={!ready} // it starts from the days that are shown
            onClick={() => onChange({ period: undefined, start, end })}
          >
            Custom
          </button>
        </div>
        {preset !== null && (
          <div className="inline-flex items-center gap-1">
            <button
              type="button"
              aria-label="Previous period"
              className={STEP}
              disabled={previousEnd === null}
              onClick={() => onChange({ end: previousEnd ?? undefined })}
            >
              ‹
            </button>
            <span data-testid="period-range" aria-live="polite" className="min-w-44 text-center text-xs tabular-nums">
              {ready ? `${day(start)} – ${day(end)}` : "…"}
            </span>
            <button
              type="button"
              aria-label="Next period"
              className={STEP}
              disabled={nextEnd === null}
              onClick={() => onChange({ end: nextEnd || undefined })}
            >
              ›
            </button>
          </div>
        )}
      </div>
      {preset === null && (
        <PeriodForm
          key={`${start} ${end} ${oneDay}`}
          from={oneDay ? undefined : start}
          to={end}
          onShow={({ from, to }) => {
            const first = from ?? (start <= to ? start : to);
            onChange({ period: undefined, start: first, end: to });
          }}
        />
      )}
    </div>
  );
}
