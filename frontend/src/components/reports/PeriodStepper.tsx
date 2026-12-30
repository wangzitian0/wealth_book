import { type By, type Span, spanOf } from "@/lib/span";

const KINDS = [
  ["m", "月"],
  ["q", "季"],
  ["y", "年"],
] as const;

/** Month, quarter or year, one step back or forth. */
export function PeriodStepper({ span, onChange }: { span: Span; onChange: (to: Span) => void }) {
  const by: By = span.by ?? "m";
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
      <span className="min-w-28 text-center text-sm font-medium">{span.label}</span>
      <button type="button" aria-label="下一段" className="btn-secondary px-3 py-1.5 text-sm" onClick={() => onChange(spanOf(by, span.start, 1))}>
        ›
      </button>
    </div>
  );
}
