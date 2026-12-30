// What a file does not say and a person is asked: the currency of its amounts, and which account it is. The answer
// books the file anew; nothing is read again.

import { type FormEvent, useId } from "react";

import { saidIn } from "@/components/files/SaidFields";
import { useAnswerFile, useBanks, useOwnAccounts, useSettings } from "@/lib/api/queries";

const CURRENCIES = ["SGD", "USD", "EUR", "GBP", "JPY", "CNY", "HKD"];

interface Props {
  fileId: string;
  name: string;
  asks: string[];
}

export function FileQuestions({ fileId, name, asks }: Props) {
  const base = useSettings().data?.base_currency;
  const accounts = useOwnAccounts();
  const banks = useBanks();
  const answer = useAnswerFile();
  const known = useId();
  const now = accounts.data?.find((of) => of.file_ids.includes(fileId));
  if (!base || !accounts.data) return null;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const said = saidIn(event.currentTarget);
    if (Object.keys(said).length) answer.mutate({ fileId, said });
  }
  return (
    <form aria-label={`Questions on ${name}`} onSubmit={submit} className="alert-warning mt-2 space-y-2 text-xs">
      {asks.includes("currency") && (
        <label className="flex flex-wrap items-center gap-2">
          It names no currency. Its amounts were taken as {base}:
          <select name="currency" defaultValue={base} className="input py-1 text-xs">
            {[...new Set([base, ...CURRENCIES])].map((code) => (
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
            // With another currency it can be another account, so nothing is chosen while that is asked too.
            defaultValue={asks.includes("currency") ? "" : (now?.id ?? "")}
            aria-label={`Which account ${name} is of`}
            className="input max-w-full py-1 text-xs"
          >
            <option value="">Choose an account</option>
            {accounts.data.map((of) => (
              <option key={of.id} value={of.id}>
                {of.name} · {of.currency}
              </option>
            ))}
          </select>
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
      <button type="submit" disabled={answer.isPending} className="btn-primary py-1 text-xs">
        Confirm
      </button>
      {answer.isError && <p role="alert">{answer.error.message}</p>}
    </form>
  );
}
