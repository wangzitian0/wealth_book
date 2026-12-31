import { useTranslations } from "next-intl";

/** Whether the server asks the market for prices and rates by itself. */
export function MarketForm({ on, saving, onSave }: { on: boolean; saving: boolean; onSave: (on: boolean) => void }) {
  const t = useTranslations("pages.market");
  return (
    <section aria-label={t("title")} className="card space-y-3 p-4 text-sm">
      <label className="flex items-center gap-2 font-medium">
        <input type="checkbox" role="switch" checked={on} disabled={saving} onChange={(e) => onSave(e.target.checked)} />
        {t("fetch")}
      </label>
      <p className="text-content-muted">{t("help")}</p>
    </section>
  );
}
