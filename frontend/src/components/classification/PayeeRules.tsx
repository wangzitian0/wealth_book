// What a person said every movement of a payee is. It labels the payments of later statements too.

import { useTranslations } from "next-intl";

import { ErrorAlert } from "@/components/ui";
import { useForgetRule, usePayeeRules } from "@/lib/api/queries";
import { useNames } from "@/lib/names";

export function PayeeRules() {
  const t = useTranslations("transactions.classification");
  const { category } = useNames();
  const rules = usePayeeRules();
  const forget = useForgetRule();
  const failed = rules.error ?? forget.error;
  const found = rules.data ?? [];
  if (!failed && found.length === 0) return null;
  return (
    <section aria-label={t("rules")} className="card">
      {failed && <ErrorAlert message={failed.message} />}
      <details>
        <summary className="cursor-pointer px-3 py-2 font-medium">{t("remembered", { count: found.length })}</summary>
        <ul className="divide-y border-t">
          {found.map((rule) => (
            <li key={rule.id} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
              <span className="min-w-0 break-words">
                {t("rule", {
                  way: rule.money_in ? "in" : "out",
                  name: rule.payee,
                  category: rule.account ?? category(rule.category),
                })}
              </span>
              <button
                type="button"
                disabled={forget.isPending}
                className="btn-secondary py-1 text-xs"
                aria-label={t("undoRule", { name: rule.payee })}
                onClick={() => forget.mutate(rule.id)}
              >
                {t("undo")}
              </button>
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}
