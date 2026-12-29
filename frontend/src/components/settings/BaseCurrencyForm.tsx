interface Props {
  current: string;
  saving: boolean;
  onSave: (currency: string) => void;
}

/** The currency that the reports add up in, by its ISO 4217 code. */
export function BaseCurrencyForm({ current, saving, onSave }: Props) {
  return (
    <form
      className="card space-y-3 p-4 text-sm"
      onSubmit={(event) => {
        event.preventDefault();
        onSave(String(new FormData(event.currentTarget).get("currency")).trim().toUpperCase());
      }}
    >
      <label className="block font-medium">
        Base currency
        <input name="currency" required maxLength={3} defaultValue={current} className="input mt-2 block w-32 uppercase" />
      </label>
      <p className="text-content-muted">The currency of your reports, such as SGD, USD or EUR.</p>
      <button type="submit" className="btn-primary" disabled={saving}>
        {saving ? "Saving…" : "Save"}
      </button>
    </form>
  );
}
