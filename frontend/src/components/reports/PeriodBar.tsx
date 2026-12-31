import { useTranslations } from "next-intl";

import { useDates } from "@/lib/dates";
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
  `min-h-11 md:min-h-8 rounded-[10px] px-2.5 py-1 text-xs ${on ? "bg-surface-card font-bold shadow-sm" : "text-content-muted hover:text-content"}`;
const STEP = "h-11 w-11 md:h-8 md:w-8 rounded-xl text-lg text-accent hover:bg-accent-muted disabled:opacity-40";

/** The period of every report: a preset, a step to the one before or after, or two days of one's own. */
export function PeriodBar({ period, ready, oneDay, onChange }: Props) {
  const { preset, start, end, previousEnd, nextEnd } = period;
  const t = useTranslations("statements.period");
  const { day } = useDates();
  return (
    <div className="space-y-2">
      <div role="group" aria-label={t("reporting")} className="flex flex-wrap items-center gap-2">
        <div className="inline-flex flex-wrap gap-[3px] rounded-xl bg-surface-muted p-[3px]">
          {PRESETS.map((each) => (
            <button
              key={each}
              type="button"
              aria-label={t("preset", { name: t(`presets.${each}`) })}
              aria-pressed={preset === each}
              className={pressed(preset === each)}
              onClick={() => onChange({ period: each === "All" ? undefined : each, start: undefined, end: undefined })}
            >
              {t(`presets.${each}`)}
            </button>
          ))}
          <button
            type="button"
            aria-label={t("customPeriod")}
            aria-pressed={preset === null}
            className={pressed(preset === null)}
            disabled={!ready} // it starts from the days that are shown
            onClick={() => onChange({ period: undefined, start, end })}
          >
            {t("custom")}
          </button>
        </div>
        {preset !== null && (
          <div className="inline-flex items-center gap-1">
            <button
              type="button"
              aria-label={t("previous")}
              className={STEP}
              disabled={previousEnd === null}
              onClick={() => onChange({ end: previousEnd ?? undefined })}
            >
              ‹
            </button>
            <span data-testid="period-range" aria-live="polite" className="min-w-44 text-center text-xs tabular-nums">
              {ready ? t("range", { start: day(start), end: day(end) }) : "…"}
            </span>
            <button
              type="button"
              aria-label={t("next")}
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
