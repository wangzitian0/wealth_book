import { useTranslations } from "next-intl";

const STANDARDS = ["HK", "US"] as const;

interface Props {
  current: (typeof STANDARDS)[number];
  saving: boolean;
  onSave: (standard: (typeof STANDARDS)[number]) => void;
}

/** Whose upper levels the statements stand under. */
export function StandardForm({ current, saving, onSave }: Props) {
  const t = useTranslations("app.settings");
  return (
    <fieldset className="card space-y-2 p-4 text-sm">
      <legend className="sr-only">{t("standard")}</legend>
      <p className="font-medium">{t("standard")}</p>
      {STANDARDS.map((of) => (
        <label key={of} className="flex items-center gap-2">
          <input type="radio" name="standard" checked={current === of} disabled={saving} onChange={() => onSave(of)} />
          {t(`standards.${of}`)}
        </label>
      ))}
      <p className="text-content-muted">{t("standardHelp")}</p>
    </fieldset>
  );
}
