import Link from "next/link";
import { useState } from "react";

import type { Account, JournalEntry } from "@/lib/api/queries";
import { day, money } from "@/lib/format";

import { accountLabel } from "./accountLabel";
import { cashFlowTypeName } from "./cashFlowTypes";

interface Props {
  entries: JournalEntry[];
  accounts: Account[];
  busy: boolean;
  onVoid: (id: string, reason: string) => void;
  onPost: (id: string) => void;
  onDelete: (id: string) => void;
}

/** Ask why before an entry that a person typed leaves the books. */
function Voiding({ memo, busy, onVoid }: { memo: string; busy: boolean; onVoid: (reason: string) => void }) {
  const [asking, setAsking] = useState(false);
  const [reason, setReason] = useState("");
  if (!asking) {
    return (
      <button type="button" className="btn-secondary py-1 text-xs" aria-label={`Void ${memo}`} onClick={() => setAsking(true)}>
        Void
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
        aria-label={`Why ${memo} is voided`}
        placeholder="Why"
        className="input py-1 text-xs"
        value={reason}
        onChange={(event) => setReason(event.target.value)}
      />
      <button type="submit" disabled={busy} className="btn-primary py-1 text-xs">
        Void entry
      </button>
      <button type="button" className="btn-secondary py-1 text-xs" onClick={() => setAsking(false)}>
        Keep
      </button>
    </form>
  );
}

export function EntryList({ entries, accounts, busy, onVoid, onPost, onDelete }: Props) {
  const known = new Map(accounts.map((account) => [account.id, account]));
  if (entries.length === 0) return <p className="card p-4 text-sm text-content-muted">No entries</p>;
  return (
    <ul className="space-y-2">
      {entries.map((entry) => (
        <li key={`${entry.id} ${entry.day} ${entry.source_id}`} aria-label={entry.memo} className="card space-y-2 p-3 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-content-muted">{day(entry.day)}</span>
            <span className="min-w-0 flex-1 break-words font-medium">{entry.memo}</span>
            {entry.typed && <span className="badge-muted">Typed</span>}
            {entry.void_reason && <span className="badge-warning">Voided: {entry.void_reason}</span>}
            {entry.draft && (
              <>
                <span className="badge-warning">Draft</span>
                <button
                  type="button"
                  disabled={busy}
                  className="btn-secondary py-1 text-xs"
                  aria-label={`Delete ${entry.memo}`}
                  onClick={() => window.confirm(`Delete the draft ${entry.memo}?`) && onDelete(entry.id)}
                >
                  Delete
                </button>
                <button
                  type="button"
                  disabled={busy}
                  className="btn-primary py-1 text-xs"
                  aria-label={`Post ${entry.memo}`}
                  onClick={() => onPost(entry.id)}
                >
                  Post
                </button>
              </>
            )}
            {entry.typed && !entry.draft && !entry.void_reason && (
              <Voiding memo={entry.memo} busy={busy} onVoid={(reason) => onVoid(entry.id, reason)} />
            )}
          </div>
          <table className="w-full">
            <thead className="sr-only">
              <tr>
                <th>Account</th>
                <th>Debit</th>
                <th>Credit</th>
              </tr>
            </thead>
            <tbody>
              {entry.lines.map((line, at) => (
                <tr key={at}>
                  <td className="break-words pr-2">
                    {accountLabel(known.get(line.account_id))}
                    {line.cash_flow_type && (
                      <span className="block text-xs text-content-muted">
                        {cashFlowTypeName(known.get(line.account_id)?.type, line.cash_flow_type)}
                      </span>
                    )}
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
              From{" "}
              {entry.files.map((file, at) => (
                <span key={file.id}>
                  {at > 0 && ", "}
                  <Link href={`/files/${file.id}`} className="break-all text-accent hover:underline">
                    {file.name}
                  </Link>
                </span>
              ))}
            </p>
          )}
        </li>
      ))}
    </ul>
  );
}
