import { ChevronDown, ChevronLeft, ChevronRight } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";

import { Sheet } from "@/components/Sheet";
import { type Held, monthsBetween, stateOf, useCoverageText } from "@/lib/coverage";
import { today } from "@/lib/period";
import { type By, type Days, quarterOf, type Span, spanOf } from "@/lib/span";

const KINDS = ["m", "q", "y"] as const;
const STEP = "flex h-11 w-9 shrink-0 items-center justify-center rounded-full text-accent hover:bg-accent-muted disabled:text-content-faint disabled:opacity-50";

/** A period that has not begun cannot be chosen. */
const ahead = ({ start }: Days) => start > today();

interface ChooserProps {
  span: Span;
  held: Held[];
  /** Of a page that can also list all of the time: whether it does, and the way to ask for it. */
  all?: { on: boolean; choose: () => void };
  onChoose: (to: Days) => void;
  onClose: () => void;
}

/** Three steps: month, quarter or year, then which year, then which quarter or month. A year is its own last step.
 * Each period says what the files cover of it. */
function Chooser({ span, held, all, onChoose, onClose }: ChooserProps) {
  const t = useTranslations("statements.period");
  const format = useFormatter();
  const { mark } = useCoverageText();
  const shown = Number(span.start.slice(0, 4));
  const [by, setBy] = useState<By>(span.by ?? "m");
  const [year, setYear] = useState(shown);
  const now = Number(today().slice(0, 4));
  // Back to the first year that a file holds, and never less than the last five.
  const first = Math.min(now - 4, shown, ...held.flatMap((of) => (of.months.length ? [Number(of.months[0].slice(0, 4))] : [])));
  const day = `${year}-01-01`;
  const periods =
    by === "y"
      ? Array.from({ length: now - first + 1 }, (_, at) => spanOf("y", `${now}-01-01`, -at))
      : Array.from({ length: by === "q" ? 4 : 12 }, (_, at) => spanOf(by, day, at));
  const short = ({ start }: Days) => {
    if (by === "y") return t("year", { year: start.slice(0, 4) });
    if (by === "q") return t("quarter", { quarter: quarterOf(start) });
    return format.dateTime(new Date(`${start}T00:00:00Z`), { month: "short" });
  };
  return (
    <Sheet title={t("choose")} onClose={onClose}>
      <div className="space-y-4">
        <div role="group" aria-label={t("length")} className="seg !flex [&>button]:flex-1">
          {KINDS.map((key) => (
            <button key={key} type="button" aria-pressed={by === key} onClick={() => setBy(key)}>
              {t(`by.${key}`)}
            </button>
          ))}
        </div>
        {by !== "y" && (
          <div className="flex items-center justify-between">
            <button type="button" aria-label={t("previousYear")} className={STEP} onClick={() => setYear(year - 1)}>
              <ChevronLeft aria-hidden="true" className="h-5 w-5" />
            </button>
            <span aria-live="polite" className="font-bold tabular-nums">
              {t("year", { year: String(year) })}
            </span>
            <button type="button" aria-label={t("nextYear")} className={STEP} disabled={year >= now} onClick={() => setYear(year + 1)}>
              <ChevronRight aria-hidden="true" className="h-5 w-5" />
            </button>
          </div>
        )}
        <section aria-label={t(`groups.${by}`)}>
          <ul className={`grid gap-2 ${by === "q" ? "grid-cols-2" : "grid-cols-3"}`}>
            {periods.map((of) => (
              <li key={of.start}>
                <button
                  type="button"
                  aria-pressed={!all?.on && span.by === by && span.start === of.start}
                  disabled={ahead(of)}
                  className="btn-secondary w-full flex-col py-2 text-sm aria-pressed:!border-accent aria-pressed:bg-accent-muted"
                  onClick={() => onChoose(of)}
                >
                  <span className="block">{short(of)}</span>
                  <span className="block text-xs text-content-muted">
                    {ahead(of) ? "—" : mark(stateOf(held, monthsBetween(of.start, of.end)))}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
        {all && (
          <button type="button" aria-pressed={all.on} className="btn-secondary w-full py-2 text-sm" onClick={all.choose}>
            {t("all")}
          </button>
        )}
      </div>
    </Sheet>
  );
}

interface Props {
  span: Span;
  onChange: (to: Days) => void;
  /** What the files cover. */
  held: Held[];
  all?: ChooserProps["all"];
}

/** The period of a page: one step of its grain back or forth, and a tap on it chooses another. */
export function PeriodStepper({ span, onChange, held, all }: Props) {
  const [choosing, setChoosing] = useState(false);
  const t = useTranslations("statements.period");
  const by: By = span.by ?? "m";
  const on = all?.on ?? false;
  const next = spanOf(by, span.start, 1);
  return (
    <div className="flex min-w-0 flex-1 items-center gap-0.5 sm:flex-none sm:gap-2">
      <button type="button" aria-label={t("previous")} disabled={on} className={STEP} onClick={() => onChange(spanOf(by, span.start, -1))}>
        <ChevronLeft aria-hidden="true" className="h-5 w-5" />
      </button>
      <button
        type="button"
        aria-haspopup="dialog"
        className="flex min-w-0 flex-1 items-center justify-center gap-1 whitespace-nowrap rounded-full border bg-surface-card px-3 py-1.5 text-sm font-bold hover:border-accent sm:min-w-44 sm:flex-none"
        onClick={() => setChoosing(true)}
      >
        {on ? t("all") : span.label}
        <ChevronDown aria-hidden="true" className="h-4 w-4 shrink-0 text-content-muted" />
      </button>
      <button type="button" aria-label={t("next")} disabled={on || ahead(next)} className={STEP} onClick={() => onChange(next)}>
        <ChevronRight aria-hidden="true" className="h-5 w-5" />
      </button>
      {choosing && (
        <Chooser
          span={span}
          held={held}
          all={
            all && {
              on,
              choose: () => {
                setChoosing(false);
                all.choose();
              },
            }
          }
          onChoose={(to) => {
            setChoosing(false);
            onChange(to);
          }}
          onClose={() => setChoosing(false)}
        />
      )}
    </div>
  );
}
