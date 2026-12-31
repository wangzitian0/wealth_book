import { useTranslations } from "next-intl";

interface Props {
  current: string;
  /** Of a file that prints none; null: the base currency. */
  byDefault: string | null;
  saving: boolean;
  onSave: (said: { base_currency: string; default_currency: string | null }) => void;
}

/** The currency that the reports add up in, and the one of files that print none, by their ISO 4217 codes. */
export function BaseCurrencyForm({ current, byDefault, saving, onSave }: Props) {
  const t = useTranslations("app.settings");
  return (
    <form
      className="card space-y-3 p-4 text-sm"
      onSubmit={(event) => {
        event.preventDefault();
        const said = new FormData(event.currentTarget);
        const code = (name: string) => String(said.get(name)).trim().toUpperCase();
        onSave({ base_currency: code("currency"), default_currency: code("default_currency") || null });
      }}
    >
      <label className="block font-medium">
        {t("baseCurrency")}
        <input name="currency" required maxLength={3} defaultValue={current} className="input mt-2 block w-32 uppercase" />
      </label>
      <p className="text-content-muted">{t("baseCurrencyHelp")}</p>
      <label className="block font-medium">
        {t("defaultCurrency")}
        <input
          name="default_currency"
          maxLength={3}
          defaultValue={byDefault ?? ""}
          placeholder={current}
          className="input mt-2 block w-32 uppercase"
        />
      </label>
      <p className="text-content-muted">{t("defaultCurrencyHelp")}</p>
      <button type="submit" className="btn-primary" disabled={saving}>
        {saving ? t("saving") : t("save")}
      </button>
    </form>
  );
}
