import { useTranslations } from "next-intl";
import { useState } from "react";

import { useAccountLabel } from "@/components/journal/accountLabel";
import { ErrorAlert } from "@/components/ui";
import type { Account, AccountChanges, NewAccount } from "@/lib/api/queries";

const TYPES = ["asset", "liability", "equity", "income", "expense"] as const;

type Kind = NonNullable<NewAccount["kind"]>;

/** What a person can say an account is, by its type. */
const KINDS = {
  asset: [
    "bank",
    "investment",
    "fund",
    "restricted_compensation",
    "property",
    "investment_property",
    "retirement_and_insurance",
    "receivable",
    "other_asset",
    "tax_receivable",
  ],
  liability: ["card", "loan", "mortgage", "tax_payable", "other_liability"],
  equity: ["owner_equity"],
  income: ["operating_income", "interest_income", "dividend_income", "investment_gain", "fx_gain"],
  expense: [
    "operating_expense",
    "interest_expense",
    "investment_fee",
    "withholding_tax",
    "investment_loss",
    "fx_loss",
  ],
} as const satisfies Record<(typeof TYPES)[number], readonly Kind[]>;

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
  const t = useTranslations("wealth.accountForm");
  return (
    <>
      <label className="flex w-28 flex-col gap-1 text-xs text-content-muted">
        {t("code")}
        <input
          maxLength={50}
          className="input py-1 text-sm"
          value={props.code}
          onChange={(e) => props.onCode(e.target.value)}
        />
      </label>
      <label className="flex min-w-48 flex-1 flex-col gap-1 text-xs text-content-muted">
        {t("description")}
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
  type: Account["type"];
  kind: string;
  onKind: (kind: string) => void;
  parent: string;
  onParent: (parent: string) => void;
  holders: Account[];
}

/** What a person says of any account: what it is, and what it is part of. */
function Fields({ type, kind, onKind, parent, onParent, holders }: FieldsProps) {
  const accountLabel = useAccountLabel();
  const t = useTranslations("wealth.accountForm");
  const accounts = useTranslations("wealth.accounts");
  return (
    <>
      {KINDS[type] && (
        <label className="flex min-w-0 max-w-full flex-col gap-1 text-xs text-content-muted">
          {t("what")}
          <select className="input w-full py-1 text-sm" value={kind} onChange={(e) => onKind(e.target.value)}>
            <option value="">{t("notSure")}</option>
            {KINDS[type].map((value) => (
              <option key={value} value={value}>
                {accounts(`kind.${value}`)}
              </option>
            ))}
          </select>
        </label>
      )}
      <label className="flex min-w-40 flex-col gap-1 text-xs text-content-muted">
        {t("partOf")}
        <select className="input py-1 text-sm" value={parent} onChange={(e) => onParent(e.target.value)}>
          <option value="">{t("noParent")}</option>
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
  /** What the form starts from: the side that it was opened on, and the kind where the place says one. */
  of?: Pick<NewAccount, "type" | "kind">;
  /** True when the account is there. */
  onCreate: (account: NewAccount) => Promise<boolean>;
}

export function NewAccountForm({ accounts, base, saving, error, of, onCreate }: NewProps) {
  const t = useTranslations("wealth.accountForm");
  const types = useTranslations("wealth.accounts.type");
  const [name, setName] = useState("");
  const [type, setType] = useState<NewAccount["type"]>(of?.type ?? "asset");
  const [currency, setCurrency] = useState(base);
  const [kind, setKind] = useState<string>(of?.kind ?? "");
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
    await onCreate(account);
  }

  return (
    <form onSubmit={save} aria-label={t("newTitle")} className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <label className="flex min-w-48 flex-1 flex-col gap-1 text-xs text-content-muted">
          {t("name")}
          <input
            required
            maxLength={200}
            className="input py-1 text-sm"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs text-content-muted">
          {t("type")}
          <select
            className="input py-1 text-sm"
            value={type}
            onChange={(e) => {
              setType(e.target.value as NewAccount["type"]);
              setKind("");
            }}
          >
            {TYPES.map((value) => (
              <option key={value} value={value}>
                {types(value)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex w-24 flex-col gap-1 text-xs text-content-muted">
          {t("currency")}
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
        {t("add")}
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
  const t = useTranslations("wealth.accountForm");
  const [name, setName] = useState(account.name);
  const was = account.nature && KINDS[account.type]?.some((value) => value === account.nature) ? account.nature : "";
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
    <form onSubmit={save} aria-label={t("edit", { name: account.name })} className="flex w-full flex-wrap items-end gap-2">
      <label className="flex min-w-48 flex-1 flex-col gap-1 text-xs text-content-muted">
        {t("name")}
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
        {t("active")}
      </label>
      <button type="submit" disabled={saving} className="btn-primary py-1 text-sm">
        {t("save")}
      </button>
      <button type="button" className="btn-secondary py-1 text-sm" onClick={onCancel}>
        {t("cancel")}
      </button>
    </form>
  );
}
