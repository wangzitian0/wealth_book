import { grouped, ungrouped } from "@/lib/amount";
import type { AiSettings } from "@/lib/api/queries";

interface Props {
  current: { ai_classification: boolean; look_budget_tokens: number };
  saving: boolean;
  onSave: (changes: AiSettings) => void;
}

/** What the AI does after the reports are there. */
export function AiForm({ current, saving, onSave }: Props) {
  return (
    <form
      aria-label="AI"
      className="card space-y-3 p-4 text-sm"
      onSubmit={(event) => {
        event.preventDefault();
        const given = new FormData(event.currentTarget);
        onSave({ ai_classification: given.has("classify"), look_budget_tokens: Number(ungrouped(String(given.get("budget")))) });
      }}
    >
      <label className="flex items-center gap-2 font-medium">
        <input name="classify" type="checkbox" defaultChecked={current.ai_classification} />
        Enable AI classification
      </label>
      <p className="text-content-muted">
        The AI says what the money of each new payer was. Turn this off to name every payer yourself.
      </p>
      <label className="block font-medium">
        Tokens for the pictures of one upload
        <input
          name="budget"
          required
          inputMode="numeric"
          pattern={grouped(0)}
          defaultValue={current.look_budget_tokens}
          className="input mt-2 block w-40"
        />
      </label>
      <p className="text-content-muted">
        After the reports are there, the AI looks at pictures of cheques and slips in your files to name money that is to
        confirm. More tokens name more. 0 turns this off.
      </p>
      <button type="submit" className="btn-primary" disabled={saving}>
        {saving ? "Saving…" : "Save AI settings"}
      </button>
    </form>
  );
}
