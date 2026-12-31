import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";

import { Sheet } from "@/components/Sheet";
import { type Held, monthsBetween, stateOf, useCoverageText } from "@/lib/coverage";
import { type By, type Days, quarterOf, type Span, spanOf } from "@/lib/span";

const KINDS = ["m", "q", "y"] as const;

/** Every period of one year, each with what the files cover of it. */
function Periods({ year, held, onChoose }: { year: number; held: Held[]; onChoose: (to: Days) => void }) {
  const t = useTranslations("statements.period");
  const format = useFormatter();
  const { mark } = useCoverageText();
  const first = `${year}-01-01`;
  const groups = [
    [t("groups.m"), Array.from({ length: 12 }, (_, at) => spanOf("m", first, at))],
    [t("groups.q"), Array.from({ length: 4 }, (_, at) => spanOf("q", first, at))],
    [t("groups.y"), [spanOf("y", first)]],
  ] as const;
  // Within one year a period is named without it: `Mar`, `Q1`.
  const short = ({ by, start }: Days) => {
    if (by === "y") return t("wholeYear");
    if (by === "q") return t("quarter", { quarter: quarterOf(start) });
    return format.dateTime(new Date(`${start}T00:00:00Z`), { month: "short" });
  };
  return (
    <div className="space-y-4">
      {groups.map(([title, spans]) => (
        <section key={title} aria-label={title}>
          <h3 className="mb-2 text-sm font-semibold">{title}</h3>
          <ul className="grid grid-cols-4 gap-2">
            {spans.map((of) => (
              <li key={of.start}>
                <button type="button" className="btn-secondary w-full flex-col py-2 text-sm" onClick={() => onChoose(of)}>
                  <span className="block">{short(of)}</span>
                  <span className="block text-xs text-content-muted">
                    {mark(stateOf(held, monthsBetween(of.start, of.end)))}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

interface Props {
  span: Span;
  onChange: (to: Days) => void;
  /** What the files cover; with it the period opens a list to choose from. */
  held?: Held[];
  /** Of a page that can also list all of the time: whether it does, and the way to ask for it. */
  all?: { on: boolean; choose: () => void };
}

/** Month, quarter or year, one step back or forth. */
export function PeriodStepper({ span, onChange, held, all }: Props) {
  const [choosing, setChoosing] = useState(false);
  const by: By = span.by ?? "m";
  const year = Number(span.start.slice(0, 4));
  const t = useTranslations("statements.period");
  const on = all?.on ?? false;
  const label = on ? t("all") : span.label;
  const step = "btn-secondary px-2.5 py-1.5 text-sm disabled:opacity-40";
  return (
    <div className="flex min-w-0 flex-1 items-center gap-1 sm:flex-none sm:gap-2">
      <div role="group" aria-label={t("length")} className="inline-flex shrink-0 gap-0.5 rounded-md bg-surface-muted p-0.5">
        {KINDS.map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={!on && span.by === key}
            className={`rounded px-2 py-1.5 text-xs sm:px-3 sm:text-sm ${!on && span.by === key ? "bg-surface-card font-medium shadow-sm" : "text-content-muted"}`}
            onClick={() => onChange(spanOf(key, span.end))}
          >
            {t(`by.${key}`)}
          </button>
        ))}
      </div>
      <button type="button" aria-label={t("previous")} disabled={on} className={step} onClick={() => onChange(spanOf(by, span.start, -1))}>
        ‹
      </button>
      {held ? (
        <button type="button" className="min-w-0 flex-1 text-center text-sm font-medium underline-offset-4 hover:underline sm:min-w-28 sm:flex-none" onClick={() => setChoosing(true)}>
          {label}
        </button>
      ) : (
        <span className="min-w-0 flex-1 text-center text-sm font-medium sm:min-w-28 sm:flex-none">{label}</span>
      )}
      <button type="button" aria-label={t("next")} disabled={on} className={step} onClick={() => onChange(spanOf(by, span.start, 1))}>
        ›
      </button>
      {choosing && held && (
        <Sheet title={t("choose", { year: String(year) })} onClose={() => setChoosing(false)}>
          {all && (
            <button
              type="button"
              aria-pressed={on}
              className="btn-secondary mb-4 w-full py-2 text-sm"
              onClick={() => {
                setChoosing(false);
                all.choose();
              }}
            >
              {t("all")}
            </button>
          )}
          <Periods
            year={year}
            held={held}
            onChoose={(to) => {
              setChoosing(false);
              onChange(to);
            }}
          />
        </Sheet>
      )}
    </div>
  );
}
