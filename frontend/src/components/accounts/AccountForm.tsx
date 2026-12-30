import { useState } from "react";

import { accountLabel } from "@/components/journal/accountLabel";
import { ErrorAlert } from "@/components/ui";
import type { Account, AccountChanges, NewAccount } from "@/lib/api/queries";

const TYPES = [
  ["asset", "Asset: what you have"],
  ["liability", "Liability: what you owe"],
  ["equity", "Equity"],
  ["income", "Income"],
  ["expense", "Expense"],
] as const;

/** What a person can say an account is, by its type. */
const KINDS: Record<string, [Kind, string][]> = {
  asset: [
    ["bank", "Bank account or cash"],
    ["investment", "Shares, ETFs or bonds"],
    ["fund", "Investment fund"],
    ["restricted_compensation", "Shares or options from your employer"],
    ["property", "Property you use yourself"],
    ["investment_property", "Property you rent out or hold to sell"],
    ["retirement_and_insurance", "Retirement savings or insurance with cash value"],
    ["receivable", "Money someone owes you"],
    ["other_asset", "Something else you own"],
    ["tax_receivable", "Tax refund due to you"],
  ],
  liability: [
    ["card", "Credit card"],
    ["loan", "Loan, not for a home"],
    ["mortgage", "Home loan (mortgage)"],
    ["tax_payable", "Tax you owe"],
    ["other_liability", "Something else you owe"],
  ],
  equity: [["owner_equity", "Your own capital"]],
  income: [
    ["operating_income", "Salary and other everyday income"],
    ["interest_income", "Interest earned"],
    ["dividend_income", "Dividends"],
    ["investment_gain", "Gains on investments"],
    ["fx_gain", "Gains from currency exchange"],
  ],
  expense: [
    ["operating_expense", "Everyday spending"],
    ["interest_expense", "Interest paid"],
    ["investment_fee", "Investment fees"],
    ["withholding_tax", "Tax withheld from investment income"],
    ["investment_loss", "Losses on investments"],
    ["fx_loss", "Losses from currency exchange"],
  ],
};

type Kind = NonNullable<NewAccount["kind"]>;

/** The account itself and everything that is part of it: none of them can hold it. */
function within(accounts: Account[], id: string): Set<string> {
  const found = new Set([id]);
  for (let grew = true; grew; ) {
    grew = false;
    for (const of of accounts) {
      if (of.parent_id && found.has(of.parent_id) && !found.has(of.id)) {
        found.add(of.id);
        grew = true;
      }
    }
  }
  return found;
}

/** A short label of one's own chart of accounts, and a sentence about the account. Both may stay empty. */
function Details(props: {
  code: string;
  onCode: (code: string) => void;
  description: string;
  onDescription: (description: string) => void;
}) {
  return (
    <>
      <label className="flex w-28 flex-col gap-1 text-xs text-content-muted">
        Code
        <input
          maxLength={50}
          className="input py-1 text-sm"
          value={props.code}
          onChange={(e) => props.onCode(e.target.value)}
        />
      </label>
      <label className="flex min-w-48 flex-1 flex-col gap-1 text-xs text-content-muted">
        Description
        <input
          maxLength={500}
          className="input py-1 text-sm"
          value={props.description}
          onChange={(e) => props.onDescription(e.target.value)}
        />
      </label>
    </>
  );
}

interface FieldsProps {
  type: string;
  kind: string;
  onKind: (kind: string) => void;
  parent: string;
  onParent: (parent: string) => void;
  holders: Account[];
}

/** What a person says of any account: what it is, and what it is part of. */
function Fields({ type, kind, onKind, parent, onParent, holders }: FieldsProps) {
  return (
    <>
      {KINDS[type] && (
        <label className="flex min-w-0 max-w-full flex-col gap-1 text-xs text-content-muted">
          What is this account?
          <select className="input w-full py-1 text-sm" value={kind} onChange={(e) => onKind(e.target.value)}>
            <option value="">Not sure yet</option>
            {KINDS[type].map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
      )}
      <label className="flex min-w-40 flex-col gap-1 text-xs text-content-muted">
        Part of
        <select className="input py-1 text-sm" value={parent} onChange={(e) => onParent(e.target.value)}>
          <option value="">No other account</option>
          {holders.map((account) => (
            <option key={account.id} value={account.id}>
              {accountLabel(account)}
            </option>
          ))}
        </select>
      </label>
    </>
  );
}

interface NewProps {
  accounts: Account[];
  base: string;
  saving: boolean;
  error: Error | null;
  /** True when the account is there. */
  onCreate: (account: NewAccount) => Promise<boolean>;
}

export function NewAccountForm({ accounts, base, saving, error, onCreate }: NewProps) {
  const [name, setName] = useState("");
  const [type, setType] = useState<NewAccount["type"]>("asset");
  const [currency, setCurrency] = useState(base);
  const [kind, setKind] = useState("");
  const [parent, setParent] = useState("");
  const [code, setCode] = useState("");
  const [description, setDescription] = useState("");

  async function save(event: React.FormEvent) {
    event.preventDefault();
    const account = {
      name,
      type,
      currency,
      kind: (kind || null) as Kind | null,
      parent_id: parent || null,
      code: code.trim() || null,
      description: description.trim() || null,
    };
    if (await onCreate(account)) {
      setName("");
      setCode("");
      setDescription("");
    }
  }

  return (
    <form onSubmit={save} aria-label="New account" className="card space-y-3 p-4">
      <h2 className="text-sm font-semibold">New account</h2>
      <div className="flex flex-wrap gap-2">
        <label className="flex min-w-48 flex-1 flex-col gap-1 text-xs text-content-muted">
          Name
          <input
            required
            maxLength={200}
            className="input py-1 text-sm"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs text-content-muted">
          Type
          <select
            className="input py-1 text-sm"
            value={type}
            onChange={(e) => {
              setType(e.target.value as NewAccount["type"]);
              setKind("");
            }}
          >
            {TYPES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex w-24 flex-col gap-1 text-xs text-content-muted">
          Currency
          <input
            required
            maxLength={3}
            pattern="[A-Za-z]{3}"
            className="input py-1 text-sm uppercase"
            value={currency}
            onChange={(e) => setCurrency(e.target.value)}
          />
        </label>
        <Fields
          type={type}
          kind={kind}
          onKind={setKind}
          parent={parent}
          onParent={setParent}
          holders={accounts.filter((of) => of.active)}
        />
        <Details code={code} onCode={setCode} description={description} onDescription={setDescription} />
      </div>
      {error && <ErrorAlert message={error.message} />}
      <button type="submit" disabled={saving} className="btn-primary py-1 text-sm">
        Add account
      </button>
    </form>
  );
}

interface EditProps {
  account: Account;
  accounts: Account[];
  saving: boolean;
  onSave: (changes: AccountChanges) => void;
  onCancel: () => void;
}

export function EditAccountForm({ account, accounts, saving, onSave, onCancel }: EditProps) {
  const [name, setName] = useState(account.name);
  const was = account.nature && KINDS[account.type]?.some(([value]) => value === account.nature) ? account.nature : "";
  const [kind, setKind] = useState<string>(was);
  const [parent, setParent] = useState(account.parent_id ?? "");
  const [code, setCode] = useState(account.code ?? "");
  const [description, setDescription] = useState(account.description ?? "");
  const [active, setActive] = useState(account.active);
  const its = within(accounts, account.id);

  function save(event: React.FormEvent) {
    event.preventDefault();
    // Only what was changed is said: the rest stays as the files say it.
    const changes: AccountChanges = {};
    if (name !== account.name) changes.name = name;
    if (kind !== was) changes.kind = (kind || null) as Kind | null;
    if (parent !== (account.parent_id ?? "")) changes.parent_id = parent || null;
    if (code.trim() !== (account.code ?? "")) changes.code = code.trim() || null;
    if (description.trim() !== (account.description ?? "")) changes.description = description.trim() || null;
    if (active !== account.active) changes.active = active;
    onSave(changes);
  }

  return (
    <form onSubmit={save} aria-label={`Edit ${account.name}`} className="flex w-full flex-wrap items-end gap-2">
      <label className="flex min-w-48 flex-1 flex-col gap-1 text-xs text-content-muted">
        Name
        <input
          required
          maxLength={200}
          className="input py-1 text-sm"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
      </label>
      <Fields
        type={account.type}
        kind={kind}
        onKind={setKind}
        parent={parent}
        onParent={setParent}
        holders={accounts.filter((of) => !its.has(of.id) && (of.active || of.id === account.parent_id))}
      />
      <Details code={code} onCode={setCode} description={description} onDescription={setDescription} />
      <label className="flex items-center gap-2 py-1 text-sm">
        <input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} />
        Active
      </label>
      <button type="submit" disabled={saving} className="btn-primary py-1 text-sm">
        Save
      </button>
      <button type="button" className="btn-secondary py-1 text-sm" onClick={onCancel}>
        Cancel
      </button>
    </form>
  );
}
