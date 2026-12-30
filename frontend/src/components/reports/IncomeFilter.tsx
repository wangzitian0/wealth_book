/** One side of the income statement and some of its categories: what a line is tagged with. */
export interface IncomeFilters {
  account_type?: "income" | "expense";
  tags: string[];
}

const SIDES = [
  ["", "All types"],
  ["income", "Income only"],
  ["expense", "Expenses only"],
] as const;

interface Props {
  chosen: IncomeFilters;
  /** The categories of the period, each with the word for it. */
  categories: { code: string; label: string }[];
  onChange: (chosen: IncomeFilters) => void;
}

export function IncomeFilter({ chosen, categories, onChange }: Props) {
  const { account_type, tags } = chosen;
  const toggle = (code: string) =>
    onChange({ account_type, tags: tags.includes(code) ? tags.filter((each) => each !== code) : [...tags, code] });
  return (
    <div className="space-y-2 text-sm print:hidden">
      <label className="flex items-center gap-2">
        Account type
        <select
          value={account_type ?? ""}
          onChange={(event) => onChange({ account_type: (event.target.value || undefined) as IncomeFilters["account_type"], tags })}
          className="input w-auto py-1"
        >
          {SIDES.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      {categories.length > 0 && (
        <div role="group" aria-label="Categories" className="flex flex-wrap items-center gap-2">
          {categories.map(({ code, label }) => (
            <button
              key={code}
              type="button"
              aria-pressed={tags.includes(code)}
              onClick={() => toggle(code)}
              className={`rounded-full px-3 py-1 text-xs font-medium ${
                tags.includes(code) ? "bg-accent text-content-inverse" : "bg-surface-muted text-content-muted"
              }`}
            >
              {label}
            </button>
          ))}
          {tags.length > 0 && (
            <button type="button" onClick={() => onChange({ account_type, tags: [] })} className="text-xs text-accent hover:underline">
              Clear all
            </button>
          )}
        </div>
      )}
    </div>
  );
}
