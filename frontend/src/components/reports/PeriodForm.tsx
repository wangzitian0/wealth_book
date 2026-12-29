interface Props {
  /** The first day. A report of one day has none. */
  from?: string;
  to: string;
  onShow: (days: { from?: string; to: string }) => void;
}

export function PeriodForm({ from, to, onShow }: Props) {
  return (
    <form
      className="flex flex-wrap items-end gap-3 text-sm"
      onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        onShow({ from: form.get("from")?.toString(), to: String(form.get("to")) });
      }}
    >
      {from !== undefined && (
        <label className="min-w-36 flex-1 sm:flex-none">
          From
          <input type="date" name="from" required defaultValue={from} className="input mt-1 block w-full" />
        </label>
      )}
      <label className="min-w-36 flex-1 sm:flex-none">
        {from === undefined ? "As of" : "To"}
        <input type="date" name="to" required defaultValue={to} className="input mt-1 block w-full" />
      </label>
      <button type="submit" className="btn-secondary">
        Show
      </button>
    </form>
  );
}
