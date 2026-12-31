import { useState } from "react";

import { Sheet } from "@/components/Sheet";
import { type Held, MARKS, monthsBetween, stateOf } from "@/lib/coverage";
import { type By, type Span, spanOf } from "@/lib/span";

const KINDS = [
  ["m", "月"],
  ["q", "季"],
  ["y", "年"],
] as const;

/** Every period of one year, each with what the files cover of it. */
function Periods({ year, held, onChoose }: { year: number; held: Held[]; onChoose: (to: Span) => void }) {
  const first = `${year}-01-01`;
  const groups = [
    ["按月", Array.from({ length: 12 }, (_, at) => spanOf("m", first, at))],
    ["按季", Array.from({ length: 4 }, (_, at) => spanOf("q", first, at))],
    ["按年", [spanOf("y", first)]],
  ] as const;
  return (
    <div className="space-y-4">
      {groups.map(([title, spans]) => (
        <section key={title} aria-label={title}>
          <h3 className="mb-2 text-sm font-semibold">{title}</h3>
          <ul className="grid grid-cols-4 gap-2">
            {spans.map((of) => (
              <li key={of.start}>
                <button type="button" className="btn-secondary w-full flex-col py-2 text-sm" onClick={() => onChoose(of)}>
                  <span className="block">{of.by === "y" ? "全年" : of.label.replace(`${year}年`, "")}</span>
                  <span className="block text-xs text-content-muted">
                    {MARKS[stateOf(held, monthsBetween(of.start, of.end))]}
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
  onChange: (to: Span) => void;
  /** What the files cover; with it the period opens a list to choose from. */
  held?: Held[];
}

/** Month, quarter or year, one step back or forth. */
export function PeriodStepper({ span, onChange, held }: Props) {
  const [choosing, setChoosing] = useState(false);
  const by: By = span.by ?? "m";
  const year = Number(span.start.slice(0, 4));
  return (
    <div className="flex flex-wrap items-center gap-2">
      <div role="group" aria-label="时间粒度" className="inline-flex gap-0.5 rounded-md bg-surface-muted p-0.5">
        {KINDS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            aria-pressed={span.by === key}
            className={`rounded px-3 py-1.5 text-sm ${span.by === key ? "bg-surface-card font-medium shadow-sm" : "text-content-muted"}`}
            onClick={() => onChange(spanOf(key, span.end))}
          >
            {label}
          </button>
        ))}
      </div>
      <button type="button" aria-label="上一段" className="btn-secondary px-3 py-1.5 text-sm" onClick={() => onChange(spanOf(by, span.start, -1))}>
        ‹
      </button>
      {held ? (
        <button type="button" className="min-w-28 text-center text-sm font-medium underline-offset-4 hover:underline" onClick={() => setChoosing(true)}>
          {span.label}
        </button>
      ) : (
        <span className="min-w-28 text-center text-sm font-medium">{span.label}</span>
      )}
      <button type="button" aria-label="下一段" className="btn-secondary px-3 py-1.5 text-sm" onClick={() => onChange(spanOf(by, span.start, 1))}>
        ›
      </button>
      {choosing && held && (
        <Sheet title={`选时间 · ${year}`} onClose={() => setChoosing(false)}>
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
