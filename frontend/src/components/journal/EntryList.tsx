import Link from "next/link";
import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";

import type { Account, JournalEntry } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";

import { useAccountLabel } from "./accountLabel";
import { useMemoWords } from "@/lib/server-words";

interface Props {
  entries: JournalEntry[];
  accounts: Account[];
  busy: boolean;
  onVoid: (id: string, reason: string) => void;
  onPost: (id: string) => void;
  onDelete: (id: string) => void;
  onRestore: (id: string) => void;
}

/** Ask why before an entry that a person typed leaves the books. */
function Voiding({ memo, busy, onVoid }: { memo: string; busy: boolean; onVoid: (reason: string) => void }) {
  const t = useTranslations("transactions");
  const [asking, setAsking] = useState(false);
  const [reason, setReason] = useState("");
  if (!asking) {
    return (
      <button
        type="button"
        className="btn-danger py-1 text-xs"
        aria-label={t("journal.entry.strikeNamed", { memo })}
        onClick={() => setAsking(true)}
      >
        {t("journal.entry.strike")}
      </button>
    );
  }
  return (
    <form
      className="flex flex-wrap gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        onVoid(reason);
      }}
    >
      <input
        required
        autoFocus
        maxLength={500}
        aria-label={t("journal.entry.whyStruck", { memo })}
        placeholder={t("journal.entry.why")}
        className="input py-1 text-xs"
        value={reason}
        onChange={(event) => setReason(event.target.value)}
      />
      <button type="submit" disabled={busy} className="btn-danger py-1 text-xs">
        {t("journal.entry.strikeEntry")}
      </button>
      <button type="button" className="btn-secondary py-1 text-xs" onClick={() => setAsking(false)}>
        {t("journal.entry.keep")}
      </button>
    </form>
  );
}

export function EntryList({ entries, accounts, busy, onVoid, onPost, onDelete, onRestore }: Props) {
  const accountLabel = useAccountLabel();
  const words = useMemoWords();
  const t = useTranslations("transactions");
  const dates = useDates();
  const format = useFormatter();
  const known = new Map(accounts.map((account) => [account.id, account]));
  if (entries.length === 0) return <p className="card p-4 text-sm text-content-muted">{t("journal.entry.none")}</p>;
  const named = (id: string) => {
    const account = known.get(id);
    return account ? accountLabel(account) : t("journal.goneAccount");
  };
  return (
    <ul className="space-y-2">
      {entries.map((entry) => (
        <li key={`${entry.id} ${entry.day} ${entry.source_id}`} aria-label={entry.memo} className="card space-y-2 p-3 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-content-muted">{entry.month_only ? dates.month(entry.day) : dates.day(entry.day)}</span>
            <span className="min-w-0 flex-1 break-words font-medium">{words(entry.memo)}</span>
            {entry.typed && <span className="badge-muted">{t("journal.entry.typed")}</span>}
            {entry.void_reason && <span className="badge-warning">{t("journal.entry.struckFor", { reason: entry.void_reason })}</span>}
            {entry.draft && (
              <>
                <span className="badge-warning">{t("journal.entry.draft")}</span>
                <button
                  type="button"
                  disabled={busy}
                  className="btn-danger py-1 text-xs"
                  aria-label={t("journal.entry.deleteNamed", { memo: entry.memo })}
                  onClick={() => window.confirm(t("journal.entry.confirmDelete", { memo: entry.memo })) && onDelete(entry.id)}
                >
                  {t("journal.entry.delete")}
                </button>
                <button
                  type="button"
                  disabled={busy}
                  className="btn-primary py-1 text-xs"
                  aria-label={t("journal.entry.postNamed", { memo: entry.memo })}
                  onClick={() => onPost(entry.id)}
                >
                  {t("journal.entry.post")}
                </button>
              </>
            )}
            {entry.typed && !entry.draft && !entry.void_reason && (
              <Voiding memo={entry.memo} busy={busy} onVoid={(reason) => onVoid(entry.id, reason)} />
            )}
            {entry.typed && entry.void_reason && (
              <button
                type="button"
                disabled={busy}
                className="btn-secondary py-1 text-xs"
                aria-label={t("journal.entry.restoreNamed", { memo: entry.memo })}
                onClick={() => onRestore(entry.id)}
              >
                {t("journal.entry.restore")}
              </button>
            )}
          </div>
          <table className="w-full">
            <thead className="sr-only">
              <tr>
                <th>{t("journal.form.account")}</th>
                <th>{t("journal.form.debit")}</th>
                <th>{t("journal.form.credit")}</th>
              </tr>
            </thead>
            <tbody>
              {entry.lines.map((line, at) => (
                <tr key={at}>
                  <td className="break-words pr-2">
                    {named(line.account_id)}
                  </td>
                  <td className="w-32 text-right tabular-nums">
                    {line.direction === "debit" ? money(line.amount, line.currency) : ""}
                  </td>
                  <td className="w-32 text-right tabular-nums">
                    {line.direction === "credit" ? money(line.amount, line.currency) : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {entry.files.length > 0 && (
            <p className="text-xs text-content-muted">
              {t("journal.entry.from")}{" "}
              {format.list(
                entry.files.map((file) => (
                  <Link key={file.id} href={`/files/${file.id}`} className="break-all text-accent hover:underline">
                    {file.name}
                  </Link>
                )),
                { type: "conjunction", style: "narrow" },
              )}
            </p>
          )}
        </li>
      ))}
    </ul>
  );
}
