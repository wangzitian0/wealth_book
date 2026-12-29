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
const KINDS: Record<string, [string, string][]> = {
  asset: [
    ["bank", "Bank account or cash"],
    ["investment", "Investments"],
  ],
  liability: [
    ["card", "Credit card"],
    ["loan", "Loan or mortgage"],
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
        <label className="flex flex-col gap-1 text-xs text-content-muted">
          What is this account?
          <select className="input py-1 text-sm" value={kind} onChange={(e) => onKind(e.target.value)}>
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

  async function save(event: React.FormEvent) {
    event.preventDefault();
    const account = { name, type, currency, kind: (kind || null) as Kind | null, parent_id: parent || null };
    if (await onCreate(account)) setName("");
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
        <Fields type={type} kind={kind} onKind={setKind} parent={parent} onParent={setParent} holders={accounts} />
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
  const its = within(accounts, account.id);

  function save(event: React.FormEvent) {
    event.preventDefault();
    // Only what was changed is said: the rest stays as the files say it.
    const changes: AccountChanges = {};
    if (name !== account.name) changes.name = name;
    if (kind !== was) changes.kind = (kind || null) as Kind | null;
    if (parent !== (account.parent_id ?? "")) changes.parent_id = parent || null;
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
        holders={accounts.filter((of) => !its.has(of.id))}
      />
      <button type="submit" disabled={saving} className="btn-primary py-1 text-sm">
        Save
      </button>
      <button type="button" className="btn-secondary py-1 text-sm" onClick={onCancel}>
        Cancel
      </button>
    </form>
  );
}
