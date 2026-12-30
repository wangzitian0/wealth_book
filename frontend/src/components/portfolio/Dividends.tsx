// The dividends of the books. A statement lists what arrived; what was withheld before is typed here, and which
// security paid where the statement does not say.

import { grouped, ungrouped } from "@/lib/amount";
import type { Account, Dividend, RecordedDividend, Withheld } from "@/lib/api/queries";
import { day, money } from "@/lib/format";

import { DividendForm } from "./DividendForm";

interface Props {
  items: Dividend[];
  securities: string[]; // that are held or were traded
  accounts: Account[];
  disabled: boolean;
  onRecord: (dividend: RecordedDividend, saved: () => void) => void;
  onSave: (withheld: Withheld) => void;
  // `of`: how the dividend is named. `recorded`: the person recorded the payment, so its money goes too.
  onDelete: (id: string, of: string, recorded: boolean) => void;
}

export function Dividends({ items, securities, accounts, disabled, onRecord, onSave, onDelete }: Props) {
  return (
    <section aria-label="Dividends" className="card">
      <h2 className="border-b px-4 py-2 text-sm font-semibold">Dividends</h2>
      {items.length === 0 && <p className="px-4 py-2 text-sm text-content-muted">There is no dividend yet.</p>}
      <ul className="divide-y">
        {items.map((of) => {
          const name = of.security || of.memo || "A dividend";
          const untaxed = Number(of.tax) === 0;
          return (
            <li key={of.id ?? `${of.day} ${of.memo} ${of.net}`} className="space-y-2 px-4 py-3 text-sm">
              <p className="flex items-start justify-between gap-3">
                <span className="min-w-0 break-words">
                  <span className="font-medium">{of.memo ?? name}</span>
                  <span className="block text-xs text-content-muted">
                    {day(of.day)}
                    {of.security ? ` · of ${of.security}` : ""}
                    {of.memo === null ? " · the books have no such payment" : ""}
                  </span>
                </span>
                <span className="shrink-0 tabular-nums">{money(of.net, of.currency)} arrived</span>
              </p>
              {of.id && (
                <p className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-content-muted">
                    {untaxed
                      ? "No tax is said of it."
                      : `Gross ${money(of.gross, of.currency)}, tax withheld ${money(of.tax, of.currency)}`}
                  </span>
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => onDelete(of.id!, `${name} of ${day(of.day)}`, of.recorded)}
                    aria-label={
                      of.recorded
                        ? `Delete the dividend of ${name} of ${day(of.day)}`
                        : `Remove what was said of ${name} of ${day(of.day)}`
                    }
                    className="text-status-error hover:underline"
                  >
                    {of.recorded ? "Delete" : "Remove"}
                  </button>
                </p>
              )}
              {(untaxed || !of.security) && (
                <form
                  className="flex flex-wrap items-center gap-2"
                  onSubmit={(event) => {
                    event.preventDefault();
                    const said = new FormData(event.currentTarget);
                    const tax = ungrouped(String(said.get("tax") ?? "")) || null;
                    const security = of.security || String(said.get("security") ?? "");
                    if (tax || security !== of.security)
                      onSave({ day: of.day, currency: of.currency, net: of.net, tax, security });
                  }}
                >
                  {!of.security && securities.length > 0 && (
                    <select
                      name="security"
                      required={!untaxed}
                      aria-label={`Security that paid ${name} of ${day(of.day)}`}
                      className="input w-44 py-1 text-sm"
                    >
                      <option value="">Which security?</option>
                      {securities.map((security) => (
                        <option key={security} value={security}>
                          {security}
                        </option>
                      ))}
                    </select>
                  )}
                  {untaxed && (
                    <input
                      name="tax"
                      inputMode="decimal"
                      pattern={grouped(4)}
                      aria-label={`Tax withheld from ${name} of ${day(of.day)}`}
                      placeholder={`Tax withheld (${of.currency})`}
                      className="input w-44 py-1 text-sm"
                    />
                  )}
                  <button type="submit" disabled={disabled} className="btn-secondary py-1 text-sm">
                    {!untaxed ? "Save security" : of.security ? "Save tax" : "Save tax or security"}
                  </button>
                </form>
              )}
            </li>
          );
        })}
      </ul>
      <DividendForm securities={securities} accounts={accounts} disabled={disabled} onRecord={onRecord} />
    </section>
  );
}
