import type { Valuations } from "@/lib/api/queries";
import { day, money } from "@/lib/format";

interface Props {
  items: Valuations["items"];
  kinds: Valuations["kinds"];
  disabled: boolean;
  onDelete: (value: Valuations["items"][number]) => void;
}

/** Every value that was typed, the newest day first. */
export function ValueList({ items, kinds, disabled, onDelete }: Props) {
  if (items.length === 0) return <p className="card p-8 text-center text-sm text-content-muted">No values typed yet.</p>;
  const labels = new Map(kinds.map((of) => [of.kind, of.label]));
  return (
    <ul aria-label="Typed values" className="card divide-y">
      {items.map((of) => (
        <li key={of.id} className="flex items-center justify-between gap-3 px-4 py-2 text-sm">
          <span className="min-w-0 break-words">
            <span className="font-medium">{of.name}</span>
            <span className="block text-xs text-content-muted">
              {labels.get(of.kind)} · {day(of.day)}
              {of.source ? ` · from ${of.source}` : ""}
              {of.note ? ` · ${of.note}` : ""}
            </span>
            {of.evidence_sha256 && (
              <span className="block break-all font-mono text-xs text-content-muted">SHA-256 {of.evidence_sha256}</span>
            )}
          </span>
          <span className="flex shrink-0 items-center gap-3">
            <span className="tabular-nums">{money(of.value, of.currency)}</span>
            <button
              type="button"
              disabled={disabled}
              onClick={() => onDelete(of)}
              aria-label={`Delete ${of.name} of ${day(of.day)}`}
              className="text-status-error hover:underline"
            >
              Delete
            </button>
          </span>
        </li>
      ))}
    </ul>
  );
}
