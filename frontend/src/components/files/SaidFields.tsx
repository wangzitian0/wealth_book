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
  const accounts = useFileTargets();
  const banks = useBanks();
  const known = useId();
  return (
    <div className="flex flex-col gap-2 text-left">
      <select name="account_id" aria-label={`Account of ${of}`} className="input py-1 text-sm">
        <option value="">{again ? "Account: no change" : "Account: as the file says"}</option>
        {again && <option value={AS_THE_FILE_SAYS}>Account: as the file says</option>}
        {accounts.data?.map((account) => (
          <option key={account.id} value={account.id}>
            {account.name}
          </option>
        ))}
      </select>
      <input
        name="currency"
        maxLength={3}
        aria-label={`Currency of ${of}`}
        placeholder="Currency, when the file names none"
        className="input py-1 text-sm"
      />
      <input
        name="institution"
        maxLength={200}
        list={known}
        aria-label={`Bank of ${of}`}
        placeholder="Bank or institution"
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
            aria-label={`Keywords in ${of}`}
            placeholder="Words that it prints, separated by commas"
            className="input py-1 text-sm"
          />
          <input
            name="pages"
            inputMode="numeric"
            aria-label={`Pages of ${of} to look at closely`}
            placeholder="Pages to look at closely, e.g. 2, 3"
            className="input py-1 text-sm"
          />
        </>
      )}
      <input
        name="note"
        maxLength={500}
        aria-label={`Note on ${of}`}
        placeholder="A note that helps to read it"
        className="input py-1 text-sm"
      />
    </div>
  );
}
