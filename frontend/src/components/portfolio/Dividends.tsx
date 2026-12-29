// The dividends of the books. A statement lists what arrived; what was withheld before is typed here.

import type { Dividend, Withheld } from "@/lib/api/queries";
import { day, money } from "@/lib/format";

interface Props {
  items: Dividend[];
  disabled: boolean;
  onSave: (withheld: Withheld) => void;
  onDelete: (id: string) => void;
}

export function Dividends({ items, disabled, onSave, onDelete }: Props) {
  return (
    <section aria-label="Dividends" className="card">
      <h2 className="border-b px-4 py-2 text-sm font-semibold">Dividends</h2>
      {items.length === 0 && <p className="px-4 py-2 text-sm text-content-muted">No file lists a dividend yet.</p>}
      <ul className="divide-y">
        {items.map((of) => {
          const name = of.security || of.memo || "A dividend";
          return (
            <li key={of.id ?? `${of.day} ${of.memo} ${of.net}`} className="space-y-2 px-4 py-3 text-sm">
              <p className="flex items-start justify-between gap-3">
                <span className="min-w-0 break-words">
                  <span className="font-medium">{of.memo ?? name}</span>
                  <span className="block text-xs text-content-muted">
                    {day(of.day)}
                    {of.memo === null ? " · the books have no such payment" : ""}
                  </span>
                </span>
                <span className="shrink-0 tabular-nums">{money(of.net, of.currency)} arrived</span>
              </p>
              {of.id ? (
                <p className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-content-muted">
                    Gross {money(of.gross, of.currency)}, tax withheld {money(of.tax, of.currency)}
                  </span>
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => onDelete(of.id!)}
                    aria-label={`Remove the tax of ${name} of ${day(of.day)}`}
                    className="text-status-error hover:underline"
                  >
                    Remove
                  </button>
                </p>
              ) : (
                <form
                  className="flex flex-wrap items-center gap-2"
                  onSubmit={(event) => {
                    event.preventDefault();
                    const tax = String(new FormData(event.currentTarget).get("tax"));
                    onSave({ day: of.day, currency: of.currency, net: of.net, tax, security: "" });
                  }}
                >
                  <input
                    name="tax"
                    required
                    inputMode="decimal"
                    pattern="\d+(\.\d{1,4})?"
                    aria-label={`Tax withheld from ${name} of ${day(of.day)}`}
                    placeholder={`Tax withheld (${of.currency})`}
                    className="input w-44 py-1 text-sm"
                  />
                  <button type="submit" disabled={disabled} className="btn-secondary py-1 text-sm">
                    Save tax
                  </button>
                </form>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
