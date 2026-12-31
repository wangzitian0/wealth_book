import { useTranslations } from "next-intl";

interface Props {
  current: string;
  saving: boolean;
  onSave: (currency: string) => void;
}

/** The currency that the reports add up in, by its ISO 4217 code. */
export function BaseCurrencyForm({ current, saving, onSave }: Props) {
  const t = useTranslations("app.settings");
  return (
    <form
      className="card space-y-3 p-4 text-sm"
      onSubmit={(event) => {
        event.preventDefault();
        onSave(String(new FormData(event.currentTarget).get("currency")).trim().toUpperCase());
      }}
    >
      <label className="block font-medium">
        {t("baseCurrency")}
        <input name="currency" required maxLength={3} defaultValue={current} className="input mt-2 block w-32 uppercase" />
      </label>
      <p className="text-content-muted">{t("baseCurrencyHelp")}</p>
      <button type="submit" className="btn-primary" disabled={saving}>
        {saving ? t("saving") : t("save")}
      </button>
    </form>
  );
}
