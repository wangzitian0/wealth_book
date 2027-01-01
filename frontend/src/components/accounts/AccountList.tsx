import { useNames } from "@/lib/names";
import { useTranslations } from "next-intl";
import { useState } from "react";

import type { Account, AccountChanges } from "@/lib/api/queries";
import { money } from "@/lib/format";
import { nested } from "@/lib/nested";

import { EditAccountForm } from "./AccountForm";
import { AccountSheet } from "./AccountSheet";
import { MergeSheet } from "./MergeSheet";

const GROUPS = ["asset", "liability", "equity", "income", "expense"] as const;

interface Props {
  accounts: Account[];
  saving: boolean;
  /** True when what was said is in the books. */
  onChange: (id: string, changes: AccountChanges) => Promise<boolean>;
  onDelete: (account: Account) => void;
  onMerge: (id: string, into: string) => Promise<boolean>;
  onUnmerge: (mergedId: string) => void;
  /** Open an account on this side. */
  onAdd: (type: Account["type"]) => void;
  /** The account whose sheet is open when the page is reached: a link from elsewhere names it. */
  open?: string;
}

/** The sides that a person opens accounts on: each has its own way to do so, also while it holds none. */
const SIDES: readonly string[] = ["asset", "liability"];

/** A bank account or card that files are of: two of them, of one type and currency, can be said to be one. */
const ofStatements = (of: Account) =>
  of.file_ids.length > 0 &&
  (of.type === "asset" || of.type === "liability") &&
  (of.nature === null || of.nature === "bank" || of.nature === "card");

/** The accounts by their type, each under the one that it is part of. */
export function AccountList({ accounts, saving, onChange, onDelete, onMerge, onUnmerge, onAdd, open }: Props) {
  const names = useNames();
  const t = useTranslations("wealth.accountList");
  const titles = useTranslations("wealth.accounts.group");
  const [editing, setEditing] = useState<string>();
  const [opened, setOpened] = useState(open);
  const [merging, setMerging] = useState<string>();
  const shown = accounts.find((of) => of.id === opened);
  const merged = accounts.find((of) => of.id === merging);
  // The other balances of its account number: the likeliest to be the same one.
  const siblingsOf = (one: Account) =>
    one.holder_id ? accounts.filter((of) => of.id !== one.id && of.holder_id === one.holder_id) : [];
  const sameAs = (one: Account) =>
    ofStatements(one)
      ? accounts
          .filter((of) => of.id !== one.id && ofStatements(of) && of.type === one.type && of.currency === one.currency)
          .sort((a, b) => Number(b.holder_id === one.holder_id) - Number(a.holder_id === one.holder_id))
      : [];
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
        if (listed.length === 0 && !SIDES.includes(type)) return null;
        const title = titles(type);
        return (
          <section key={type} aria-label={title} className="card">
            <div className="flex items-center justify-between gap-3 border-b px-4 py-2">
              <h2 className="text-sm font-semibold">{title}</h2>
              {SIDES.includes(type) && (
                <button type="button" className="btn-secondary py-1 text-xs" onClick={() => onAdd(type)}>
                  ＋ {t("openOne")}
                </button>
              )}
            </div>
            <ul>
              {listed.map(([account, depth]) => (
                <li
                  key={account.id}
                  aria-label={names.account(account.name)}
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
                          aria-label={t("open", { name: names.account(account.name) })}
                          onClick={() => setOpened(account.id)}
                        >
                          {names.account(account.name)}
                        </button>
                        {/* Two of one name, of one investment account in two currencies, are told by the currency. */}
                        {accounts.some((of) => of.id !== account.id && of.name === account.name) && (
                          <span className="ml-2 text-xs text-content-muted">{account.currency}</span>
                        )}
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
                          aria-label={t("editOf", { name: names.account(account.name) })}
                          onClick={() => setEditing(account.id)}
                        >
                          {t("edit")}
                        </button>
                        {account.made && (
                          <button
                            type="button"
                            className="btn-danger py-1 text-xs"
                            aria-label={t("deleteOf", { name: names.account(account.name) })}
                            onClick={() => onDelete(account)}
                          >
                            {t("delete")}
                          </button>
                        )}
                        {sameAs(account).length > 0 && (
                          <button
                            type="button"
                            className="btn-secondary py-1 text-xs"
                            aria-label={t("mergeOf", { name: names.account(account.name) })}
                            onClick={() => setMerging(account.id)}
                          >
                            {t("merge")}
                          </button>
                        )}
                        {account.merged_ids.map((id, at) => {
                          const which = { many: account.merged_ids.length > 1 ? "yes" : "no", n: at + 1 };
                          return (
                            <button
                              key={id}
                              type="button"
                              disabled={saving}
                              className="btn-secondary py-1 text-xs"
                              aria-label={t("unmergeOf", { ...which, name: names.account(account.name) })}
                              onClick={() => onUnmerge(id)}
                            >
                              {t("unmerge", which)}
                            </button>
                          );
                        })}
                      </span>
                    </>
                  )}
                </li>
              ))}
            </ul>
          </section>
        );
      })}
      {shown && (
        <AccountSheet
          key={shown.id}
          account={shown}
          siblings={siblingsOf(shown)}
          onOpen={setOpened}
          onClose={() => setOpened(undefined)}
        />
      )}
      {merged && (
        <MergeSheet
          account={merged}
          targets={sameAs(merged)}
          saving={saving}
          onMerge={(into) => onMerge(merged.id, into)}
          onClose={() => setMerging(undefined)}
        />
      )}
    </div>
  );
}
