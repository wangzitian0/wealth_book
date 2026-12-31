// The account that a person adds where they are asked which account a file is of: its name and what it is.

import { useTranslations } from "next-intl";

import type { NewAccount } from "@/lib/api/queries";

/** The choice that makes the account first. */
export const NEW_ACCOUNT = "new";

export function NewAccountFields({ of }: { of: string }) {
  const t = useTranslations("files.newAccount");
  return (
    <>
      <input
        name="new_name"
        required
        maxLength={200}
        aria-label={t("name", { of })}
        placeholder={t("nameHint")}
        className="input min-w-0 py-1 text-xs"
      />
      <select name="new_kind" aria-label={t("kind", { of })} className="input py-1 text-xs">
        <option value="bank">{t("bank")}</option>
        <option value="card">{t("card")}</option>
      </select>
    </>
  );
}

/** What was written in `NewAccountFields`, as an account of one currency. */
export function newAccountIn(form: HTMLFormElement, currency: string): NewAccount {
  const data = new FormData(form);
  const kind = data.get("new_kind") === "card" ? "card" : "bank";
  return { name: String(data.get("new_name")), type: kind === "card" ? "liability" : "asset", currency, kind };
}
