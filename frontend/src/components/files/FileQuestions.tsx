// What a file does not say and a person is asked: the currency of its amounts, and which account it is. The answer
// books the file anew; nothing is read again.

import { type FormEvent, useId, useState } from "react";

import { NEW_ACCOUNT, newAccountIn, NewAccountFields } from "@/components/files/NewAccount";
import { saidIn } from "@/components/files/SaidFields";
import { useAnswerFile, useBanks, useCreateAccount, useFileTargets, useSettings } from "@/lib/api/queries";

const CURRENCIES = ["SGD", "USD", "EUR", "GBP", "JPY", "CNY", "HKD"];

interface Props {
  fileId: string;
  name: string;
  asks: string[];
}

export function FileQuestions({ fileId, name, asks }: Props) {
  const base = useSettings().data?.base_currency;
  const accounts = useFileTargets();
  const banks = useBanks();
  const answer = useAnswerFile();
  const create = useCreateAccount();
  const [picked, setPicked] = useState<string | null>(null); // null: the person has chosen no account
  const known = useId();
  const now = accounts.data?.find((of) => of.file_ids.includes(fileId));
  if (!base || !accounts.data) return null;
  // What its amounts are booked in: the base currency at its upload, which the person may have changed since.
  const taken = now?.currency ?? base;

  // With another currency it can be another account, so nothing is chosen while that is asked too.
  const chosen = picked ?? (asks.includes("currency") ? "" : (now?.id ?? ""));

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
    <form aria-label={`Questions on ${name}`} onSubmit={submit} className="alert-warning mt-2 space-y-2 text-xs">
      {asks.includes("currency") && (
        <label className="flex flex-wrap items-center gap-2">
          It names no currency. Its amounts were taken as {taken}:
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
          <span>It names no account. Which one is it?</span>
          <select
            name="account_id"
            value={chosen}
            onChange={(event) => setPicked(event.target.value)}
            aria-label={`Which account ${name} is of`}
            className="input max-w-full py-1 text-xs"
          >
            <option value="">Choose an account</option>
            {accounts.data
              // An account that the person made takes a file of its own currency only.
              .filter((of) => !of.made || asks.includes("currency") || !now || of.currency === now.currency)
              .map((of) => (
                <option key={of.id} value={of.id}>
                  {of.name} · {of.currency}
                </option>
              ))}
            <option value={NEW_ACCOUNT}>Add a new account…</option>
          </select>
          {chosen === NEW_ACCOUNT && <NewAccountFields of={name} />}
          <input
            name="institution"
            maxLength={200}
            list={known}
            aria-label={`Bank that ${name} is from`}
            placeholder="Or name its bank"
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
        Confirm
      </button>
      {(create.error ?? answer.error) && <p role="alert">{(create.error ?? answer.error)!.message}</p>}
    </form>
  );
}
