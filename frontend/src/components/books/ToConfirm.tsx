import type { Point } from "@/lib/api/queries";
import { day, money } from "@/lib/format";

/** What is open about one thing, in words. */
function says(point: Point) {
  if (point.kind === "file") return point.reason;
  if (point.kind === "difference") {
    if (point.gap_from && point.gap_to) return `No file covers ${day(point.gap_from)} to ${day(point.gap_to)}.`;
    return point.day ? `The rows do not reach the balance printed for ${day(point.day)}.` : null;
  }
  const times = point.movements.length;
  return `${point.money_in ? "Received" : "Paid"} ${times === 1 ? "once" : `${times} times`}, and no file says what for.`;
}

export function ToConfirmList({ points }: { points: Point[] }) {
  if (points.length === 0) return <p className="card p-8 text-center text-sm text-content-muted">Nothing is open.</p>;
  return (
    <ul aria-label="To confirm" className="card divide-y">
      {points.map((point) => (
        <li
          key={[point.kind, point.file_id, point.name, point.money_in, point.currency, point.day].join(" ")}
          className="space-y-1 px-4 py-3 text-sm"
        >
          <div className="flex items-start justify-between gap-3">
            <p className="min-w-0 break-words font-medium">{point.name}</p>
            {point.amount && point.currency && (
              <span className="shrink-0 tabular-nums">{money(point.amount, point.currency)}</span>
            )}
          </div>
          <p className="break-words text-xs text-content-muted">{says(point)}</p>
          {point.movements.length > 0 && (
            <details>
              <summary className="cursor-pointer text-xs text-accent">The payments</summary>
              <ul aria-label={`Payments of ${point.name}`} className="mt-1 space-y-1">
                {point.movements.map((movement) => (
                  <li key={movement.row_id} className="flex items-start justify-between gap-3 text-xs">
                    <span className="min-w-0 break-words">
                      {day(movement.day)} · {movement.text}
                    </span>
                    <span className="shrink-0 tabular-nums">{money(movement.amount, point.currency!)}</span>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </li>
      ))}
    </ul>
  );
}
