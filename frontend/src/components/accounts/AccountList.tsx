import { useTranslations } from "next-intl";
import { useState } from "react";

import type { Account, AccountChanges } from "@/lib/api/queries";
import { money } from "@/lib/format";
import { nested } from "@/lib/nested";

import { EditAccountForm } from "./AccountForm";
import { AccountSheet } from "./AccountSheet";

const GROUPS = ["asset", "liability", "equity", "income", "expense"] as const;

interface Props {
  accounts: Account[];
  saving: boolean;
  /** True when what was said is in the books. */
  onChange: (id: string, changes: AccountChanges) => Promise<boolean>;
  onDelete: (account: Account) => void;
}

/** The accounts by their type, each under the one that it is part of. */
export function AccountList({ accounts, saving, onChange, onDelete }: Props) {
  const t = useTranslations("wealth.accountList");
  const titles = useTranslations("wealth.accounts.group");
  const [editing, setEditing] = useState<string>();
  const [opened, setOpened] = useState<string>();
  const shown = accounts.find((of) => of.id === opened);
  const rows = nested(
    accounts,
    (of) => of.id,
    (of) => of.parent_id,
  );
  // What is part of an account of another type is listed with its holder.
  const groupOf = new Map<string, string>();
  let group = "";
  for (const [account, depth] of rows) {
    if (depth === 0) group = account.type;
    groupOf.set(account.id, group);
  }
  return (
    <div className="space-y-4">
      {GROUPS.map((type) => {
        const listed = rows.filter(([account]) => groupOf.get(account.id) === type);
        if (listed.length === 0) return null;
        const title = titles(type);
        return (
          <section key={type} aria-label={title} className="card">
            <h2 className="border-b px-4 py-2 text-sm font-semibold">{title}</h2>
            <ul>
              {listed.map(([account, depth]) => (
                <li
                  key={account.id}
                  aria-label={account.name}
                  className="flex flex-wrap items-center gap-2 px-4 py-2 text-sm"
                >
                  {editing === account.id ? (
                    <EditAccountForm
                      account={account}
                      accounts={accounts}
                      saving={saving}
                      onCancel={() => setEditing(undefined)}
                      onSave={(changes) =>
                        void onChange(account.id, changes).then((done) => done && setEditing(undefined))
                      }
                    />
                  ) : (
                    <>
                      {/* Where the line is narrow, what is beside the name goes below it: the name is not squeezed. */}
                      <span className="min-w-0 flex-[1_1_12rem] break-words" style={{ paddingLeft: `${depth * 1.25}rem` }}>
                        <button
                          type="button"
                          className="text-left hover:underline"
                          aria-label={t("open", { name: account.name })}
                          onClick={() => setOpened(account.id)}
                        >
                          {account.name}
                        </button>
                        {account.code && <span className="ml-2 font-mono text-xs text-content-muted">{account.code}</span>}
                        {!account.active && <span className="badge-muted ml-2">{t("inactive")}</span>}
                        {!account.confirmed && <span className="badge-warning ml-2">{t("toConfirm")}</span>}
                        {account.kind_guessed && <span className="badge-muted ml-2">{t("guessed")}</span>}
                        {account.description && (
                          <span className="block text-xs text-content-muted">{account.description}</span>
                        )}
                      </span>
                      <span className="ml-auto flex min-w-0 flex-wrap items-center justify-end gap-2">
                        <span className="text-right tabular-nums">
                          {account.balances.length === 0
                            ? money("0", account.currency)
                            : account.balances.map((of) => money(of.amount, of.currency)).join(", ")}
                        </span>
                        <button
                          type="button"
                          className="btn-secondary py-1 text-xs"
                          aria-label={t("editOf", { name: account.name })}
                          onClick={() => setEditing(account.id)}
                        >
                          {t("edit")}
                        </button>
                        {account.made && (
                          <button
                            type="button"
                            className="btn-secondary py-1 text-xs"
                            aria-label={t("deleteOf", { name: account.name })}
                            onClick={() => onDelete(account)}
                          >
                            {t("delete")}
                          </button>
                        )}
                      </span>
                    </>
                  )}
                </li>
              ))}
            </ul>
          </section>
        );
      })}
      {shown && <AccountSheet account={shown} onClose={() => setOpened(undefined)} />}
    </div>
  );
}
