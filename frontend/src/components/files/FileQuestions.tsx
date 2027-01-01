// What a file does not say and a person is asked: the currency of its amounts, and which account it is. The answer
// books the file anew; nothing is read again.

import { useNames } from "@/lib/names";
import { useTranslations } from "next-intl";
import { type FormEvent, useId, useState } from "react";

import { NEW_ACCOUNT, newAccountIn, NewAccountFields } from "@/components/files/NewAccount";
import { saidIn } from "@/components/files/SaidFields";
import { useAnswerFile, useBanks, useCreateAccount, useFileTargets, useSettings } from "@/lib/api/queries";

const CURRENCIES = ["SGD", "USD", "EUR", "GBP", "JPY", "CNY", "HKD"];

interface Props {
  fileId: string;
  name: string;
  asks: string[];
  /** Where only the account is asked, offer the accounts to tap first: one tap answers. */
  quick?: boolean;
}

export function FileQuestions({ fileId, name, asks, quick }: Props) {
  const names = useNames();
  const t = useTranslations("files.questions");
  const base = useSettings().data?.base_currency;
  const accounts = useFileTargets();
  const banks = useBanks();
  const answer = useAnswerFile();
  const create = useCreateAccount();
  const [picked, setPicked] = useState<string | null>(null); // null: the person has chosen no account
  const known = useId();
  const [full, setFull] = useState(false);
  const now = accounts.data?.find((of) => of.file_ids.includes(fileId));
  if (!base || !accounts.data) return null;
  // What its amounts are booked in: the base currency at its upload, which the person may have changed since.
  const taken = now?.currency ?? base;

  // With another currency it can be another account, so nothing is chosen while that is asked too.
  const chosen = picked ?? (asks.includes("currency") ? "" : (now?.id ?? ""));

  if (quick && !full && asks.length === 1 && asks[0] === "which_account") {
    const offered = accounts.data.filter(
      (of) =>
        of.id !== now?.id &&
        (of.nature === null || of.nature === "bank" || of.nature === "card") &&
        (!now || of.currency === now.currency),
    );
    return (
      <div role="group" aria-label={t("form", { name })} className="flex flex-wrap items-center gap-2 px-3.5 pb-3 text-sm">
        <span>{t("which")}</span>
        {offered.map((of) => (
          <button
            key={of.id}
            type="button"
            className="chip"
            disabled={answer.isPending}
            onClick={() => answer.mutate({ fileId, said: { account_id: of.id } })}
          >
            {names.account(of.name)}
          </button>
        ))}
        <button type="button" className="chip" onClick={() => setFull(true)}>
          {t("otherAccount")}
        </button>
        {answer.error && <p role="alert">{answer.error.message}</p>}
      </div>
    );
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const said = saidIn(form);
    if (said.account_id === NEW_ACCOUNT) {
      const account = newAccountIn(form, said.currency ?? now?.currency ?? base!);
      const made = await create.mutateAsync(account).catch(() => null); // the form says what was wrong
      if (!made) return;
      setPicked(made.id); // it is there now: a second try makes no other one
      said.account_id = made.id;
    }
    if (Object.keys(said).length) answer.mutate({ fileId, said });
  }
  return (
    <form aria-label={t("form", { name })} onSubmit={submit} className="alert-warning mt-2 space-y-2 text-xs">
      {asks.includes("currency") && (
        <label className="flex flex-wrap items-center gap-2">
          {t("noCurrency", { taken })}
          <select name="currency" defaultValue={taken} className="input py-1 text-xs">
            {[...new Set([taken, base, ...CURRENCIES])].map((code) => (
              <option key={code} value={code}>
                {code}
              </option>
            ))}
          </select>
        </label>
      )}
      {asks.includes("which_account") && (
        <div className="flex flex-wrap items-center gap-2">
          <span>{t("noAccount")}</span>
          <select
            name="account_id"
            value={chosen}
            onChange={(event) => setPicked(event.target.value)}
            aria-label={t("whichAccount", { name })}
            className="input max-w-full py-1 text-xs"
          >
            <option value="">{t("choose")}</option>
            {accounts.data
              // An account that the person made takes a file of its own currency only.
              .filter((of) => !of.made || asks.includes("currency") || !now || of.currency === now.currency)
              .map((of) => (
                <option key={of.id} value={of.id}>
                  {names.account(of.name)} · {of.currency}
                </option>
              ))}
            <option value={NEW_ACCOUNT}>{t("addNew")}</option>
          </select>
          {chosen === NEW_ACCOUNT && <NewAccountFields of={name} />}
          <input
            name="institution"
            maxLength={200}
            list={known}
            aria-label={t("bank", { name })}
            placeholder={t("bankHint")}
            className="input min-w-0 py-1 text-xs"
          />
          <datalist id={known}>
            {banks.map((bank) => (
              <option key={bank} value={bank} />
            ))}
          </datalist>
        </div>
      )}
      <button type="submit" disabled={create.isPending || answer.isPending} className="btn-primary py-1 text-xs">
        {t("confirm")}
      </button>
      {(create.error ?? answer.error) && <p role="alert">{(create.error ?? answer.error)!.message}</p>}
    </form>
  );
}
