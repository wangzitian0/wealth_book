import type { Valuations, Valuation } from "@/lib/api/queries";

const BASES: [NonNullable<Valuation["basis"]>, string][] = [
  ["market_appraisal", "Market appraisal"],
  ["broker_statement", "Broker statement"],
  ["employer_grant_document", "Employer grant document"],
  ["bank_statement", "Bank statement"],
  ["government_statement", "Government statement"],
  ["insurer_statement", "Insurer statement"],
  ["self_estimate", "Own estimate"],
];

interface Props {
  kinds: Valuations["kinds"];
  /** The currency of the reports: what a value is in unless another one is typed. */
  base: string;
  disabled: boolean;
  onSave: (typed: Omit<Valuation, "id">, saved: () => void) => void;
}

/** What a thing is worth on a day, as a person types it. */
export function ValueForm({ kinds, base, disabled, onSave }: Props) {
  return (
    <form
      aria-label="Add a value"
      className="card grid grid-cols-1 gap-3 p-4 text-sm sm:grid-cols-2"
      onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const said = Object.fromEntries(new FormData(form)) as Record<string, string>;
        const typed = {
          ...(said as unknown as Omit<Valuation, "id">),
          value: said.value.replaceAll(",", ""), // the pattern lets commas group the thousands, and only that
          currency: said.currency.toUpperCase(),
          basis: (said.basis || null) as Valuation["basis"],
          note: said.note || null,
        };
        onSave(typed, () => form.reset());
      }}
    >
      {/* Locked while it is saved: the reset that follows must not clear what is typed meanwhile. */}
      <fieldset disabled={disabled} className="contents">
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Kind</span>
          <select name="kind" required className="input">
            {kinds.map((of) => (
              <option key={of.kind} value={of.kind}>
                {of.label}
                {of.liquidity === "restricted" ? " (restricted)" : of.liquidity === "liability" ? " (owed)" : ""}
              </option>
            ))}
          </select>
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Name</span>
          <input name="name" required maxLength={200} placeholder="Which thing it is" className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Worth on</span>
          <input type="date" name="day" required className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Value or amount owed (0: it is gone)</span>
          <span className="flex gap-2">
            <input
              name="value"
              required
              inputMode="decimal"
              pattern="(\d+|\d{1,3}(,\d{3})+)(\.\d{1,4})?"
              className="input min-w-0 flex-1"
            />
            <input
              name="currency"
              required
              maxLength={3}
              aria-label="Currency"
              defaultValue={base}
              className="input w-20 uppercase"
            />
          </span>
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Worked out from</span>
          <select name="basis" className="input">
            <option value="">Not said</option>
            {BASES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Note</span>
          <input name="note" maxLength={500} className="input" />
        </label>
        <button type="submit" className="btn-primary sm:col-span-2">
          Save value
        </button>
      </fieldset>
    </form>
  );
}
