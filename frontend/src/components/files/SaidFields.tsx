import { useNames } from "@/lib/names";
import { useTranslations } from "next-intl";
import { useId } from "react";

import type { Said } from "@/lib/api/client";
import { useBanks, useFileTargets } from "@/lib/api/queries";

/** The choice that takes back what was said of the account before. */
const AS_THE_FILE_SAYS = "as-the-file-says";

/** What a person wrote in the fields, without the ones left empty. */
export function saidIn(form: HTMLFormElement): Said {
  const data = new FormData(form);
  const said: Said = {};
  for (const name of ["account_id", "currency", "institution", "note"] as const) {
    const value = String(data.get(name) ?? "").trim();
    if (value) said[name] = value === AS_THE_FILE_SAYS ? null : value;
  }
  const listed = (name: string) =>
    String(data.get(name) ?? "")
      .split(",")
      .map((each) => each.trim())
      .filter(Boolean);
  if (listed("keywords").length) said.keywords = listed("keywords");
  // What is no number goes as it is, and the server says what is wrong with it.
  if (listed("pages").length) said.pages = listed("pages").map(Number);
  return said;
}

/** The fields in which a person says what `of` is. `again`: of a file that may have been spoken of before. */
export function SaidFields({ of, again = false }: { of: string; again?: boolean }) {
  const names = useNames();
  const t = useTranslations("files.said");
  const accounts = useFileTargets();
  const banks = useBanks();
  const known = useId();
  return (
    <div className="flex flex-col gap-2 text-left">
      <select name="account_id" aria-label={t("account", { of })} className="input py-1 text-sm">
        <option value="">{again ? t("accountNoChange") : t("accountAsFile")}</option>
        {again && <option value={AS_THE_FILE_SAYS}>{t("accountAsFile")}</option>}
        {accounts.data?.map((account) => (
          <option key={account.id} value={account.id}>
            {names.account(account.name)}
          </option>
        ))}
      </select>
      <input
        name="currency"
        maxLength={3}
        aria-label={t("currency", { of })}
        placeholder={t("currencyHint")}
        className="input py-1 text-sm"
      />
      <input
        name="institution"
        maxLength={200}
        list={known}
        aria-label={t("bank", { of })}
        placeholder={t("bankHint")}
        className="input py-1 text-sm"
      />
      <datalist id={known}>
        {banks.map((bank) => (
          <option key={bank} value={bank} />
        ))}
      </datalist>
      {again && (
        <>
          <input
            name="keywords"
            aria-label={t("keywords", { of })}
            placeholder={t("keywordsHint")}
            className="input py-1 text-sm"
          />
          <input
            name="pages"
            inputMode="numeric"
            aria-label={t("pages", { of })}
            placeholder={t("pagesHint")}
            className="input py-1 text-sm"
          />
        </>
      )}
      <input
        name="note"
        maxLength={500}
        aria-label={t("note", { of })}
        placeholder={t("noteHint")}
        className="input py-1 text-sm"
      />
    </div>
  );
}
