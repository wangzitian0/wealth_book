import { useTranslations } from "next-intl";

import { grouped, ungrouped } from "@/lib/amount";
import type { AiSettings } from "@/lib/api/queries";

interface Props {
  current: { ai_classification: boolean; look_budget_tokens: number };
  saving: boolean;
  onSave: (changes: AiSettings) => void;
}

/** What the AI does after the reports are there. */
export function AiForm({ current, saving, onSave }: Props) {
  const t = useTranslations("app.settings");
  return (
    <form
      aria-label={t("ai")}
      className="card space-y-3 p-4 text-sm"
      onSubmit={(event) => {
        event.preventDefault();
        const given = new FormData(event.currentTarget);
        onSave({ ai_classification: given.has("classify"), look_budget_tokens: Number(ungrouped(String(given.get("budget")))) });
      }}
    >
      <label className="flex items-center gap-2 font-medium">
        <input name="classify" type="checkbox" defaultChecked={current.ai_classification} />
        {t("classify")}
      </label>
      <p className="text-content-muted">{t("classifyHelp")}</p>
      <label className="block font-medium">
        {t("budget")}
        <input
          name="budget"
          required
          inputMode="numeric"
          pattern={grouped(0)}
          defaultValue={current.look_budget_tokens}
          className="input mt-2 block w-40"
        />
      </label>
      <p className="text-content-muted">{t("budgetHelp")}</p>
      <button type="submit" className="btn-primary" disabled={saving}>
        {saving ? t("saving") : t("saveAi")}
      </button>
    </form>
  );
}
