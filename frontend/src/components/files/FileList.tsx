import Link from "next/link";

import { FileQuestions } from "@/components/files/FileQuestions";
import { SaidFields, saidIn } from "@/components/files/SaidFields";
import type { Said } from "@/lib/api/client";
import type { FileHeader, FileState } from "@/lib/api/queries";
import { money, moment } from "@/lib/format";

/** The stage that the server names. A file that is read is not yet in the reports until the books have it. */
function stage({ stage, booked }: FileState) {
  if (stage === "failed") return { label: "Failed", tone: "badge-error" };
  if (stage === "uploaded") return { label: "Waiting to be read", tone: "badge-muted" };
  if (stage === "reading") return { label: "Reading", tone: "badge-warning" };
  return booked ? { label: "In the books", tone: "badge-success" } : { label: "Booking", tone: "badge-warning" };
}

/** A file can be read again once a worker is done with it. */
const settled = (file: FileState) => file.stage === "read" || file.stage === "failed";

interface PasswordProps {
  file: FileState;
  /** Why the password that was given did not do. */
  refused?: string;
  onUnlock: (password: string) => void;
}

function PasswordForm({ file, refused, onUnlock }: PasswordProps) {
  return (
    <form
      className="mt-2 flex flex-wrap gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        onUnlock(String(new FormData(event.currentTarget).get("password")));
      }}
    >
      <input
        type="password"
        name="password"
        required
        autoComplete="off"
        aria-label={`Password of ${file.name}`}
        className="input min-w-0 flex-1 py-1 text-sm"
      />
      <button type="submit" className="btn-secondary py-1 text-xs">
        Open
      </button>
      {refused && (
        <p role="alert" className="basis-full text-xs text-status-error">
          {refused}
        </p>
      )}
    </form>
  );
}

function HintForm({ file, onRead }: { file: FileState; onRead: (said: Said) => void }) {
  return (
    <details className="mt-2">
      <summary className="cursor-pointer text-xs text-content-muted">Read with a hint</summary>
      <form
        aria-label={`Hint on ${file.name}`}
        className="mt-2 space-y-2"
        onSubmit={(event) => {
          event.preventDefault();
          onRead(saidIn(event.currentTarget));
        }}
      >
        <SaidFields of={file.name} again />
        <button type="submit" className="btn-secondary py-1 text-xs">
          Read with this hint
        </button>
      </form>
    </details>
  );
}

/** The balances of one account of a file in one currency, and whether its rows lead from the one to the other. */
function balancesOf(header: FileHeader, base: string) {
  const printed = header.balances.filter((of) => of.kind === "opening" || of.kind === "closing");
  const named = [...printed, ...header.checks].map((of) => of.currency ?? base);
  // An account that prints neither is listed too: nothing checks its rows.
  const currencies = named.length ? [...new Set(named)] : [base];
  return currencies.map((currency) => {
    const of = printed.filter((balance) => (balance.currency ?? base) === currency);
    const check = header.checks.find((each) => (each.currency ?? base) === currency);
    return {
      currency,
      opening: of.find((balance) => balance.kind === "opening")?.amount,
      closing: of.findLast((balance) => balance.kind === "closing")?.amount,
      adds: check === undefined ? undefined : Number(check.difference) === 0,
    };
  });
}

function Balances({ headers, base }: { headers: FileHeader[]; base: string }) {
  const lines = headers.flatMap((header) => balancesOf(header, base).map((of) => ({ header, ...of })));
  return lines.map(({ header, currency, opening, closing, adds }) => (
    <p key={`${header.account_id} ${currency}`} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
      {lines.length > 1 && (
        <span className="font-medium">
          {[header.institution, header.account, currency].filter(Boolean).join(" · ")}
        </span>
      )}
      <span>
        <span className="text-content-muted">Opening:</span> {opening ? money(opening, currency) : "Not printed"}
      </span>
      <span>
        <span className="text-content-muted">Closing:</span> {closing ? money(closing, currency) : "Not printed"}
      </span>
      {adds === undefined ? (
        <span className="badge-muted">Not checked</span>
      ) : (
        <span className={adds ? "badge-success" : "badge-warning"}>{adds ? "Adds up" : "Does not add up"}</span>
      )}
    </p>
  ));
}

/** The file as it was uploaded: of every file, read or not, in the books or not. */
function Original({ file }: { file: FileState }) {
  const address = `/api/files/${file.id}/content`;
  const link = "text-accent hover:underline";
  return (
    <p className="flex flex-wrap gap-x-3 text-xs">
      <a href={address} target="_blank" rel="noreferrer" aria-label={`Open the original of ${file.name}`} className={link}>
        Open original
      </a>
      <a href={address} download={file.name} aria-label={`Download ${file.name}`} className={link}>
        Download
      </a>
    </p>
  );
}

interface Props {
  files: FileState[];
  /** What the files print, with the base currency of the person: without them no balance is said. */
  headers?: FileHeader[];
  base?: string;
  onUnlock: (given: { file: FileState; password: string }) => void;
  /** The last password that did not open its file, and why. */
  refused?: { id: string; reason: string };
  onReadAgain: (given: { file: FileState; said?: Said }) => void;
  onDelete: (file: FileState) => void;
}

export function FileList({ files, headers, base, onUnlock, refused, onReadAgain, onDelete }: Props) {
  if (files.length === 0) return <p className="card p-8 text-center text-sm text-content-muted">No files yet.</p>;
  return (
    <ul aria-label="Files" className="card divide-y">
      {files.map((file) => (
        <li key={file.id} className="flex items-start gap-3 px-4 py-3">
          <div className="min-w-0 flex-1">
            <p className="break-words text-sm font-medium">
              <Link href={`/files/${file.id}`} className="hover:underline">
                {file.name}
              </Link>
            </p>
            <p className="text-xs text-content-muted">since {moment(file.stage_at)}</p>
            <Original file={file} />
            {file.stage === "read" && base && (
              <Balances headers={headers?.filter((of) => of.file_id === file.id) ?? []} base={base} />
            )}
            {file.reason && <p className="mt-1 break-words text-xs text-status-error">{file.reason}</p>}
            {file.locked && (
              <PasswordForm
                file={file}
                refused={refused?.id === file.id ? refused.reason : undefined}
                onUnlock={(password) => onUnlock({ file, password })}
              />
            )}
            {file.asks && file.asks.length > 0 && <FileQuestions fileId={file.id} name={file.name} asks={file.asks} />}
            {settled(file) && <HintForm file={file} onRead={(said) => onReadAgain({ file, said })} />}
          </div>
          <div className="flex flex-col items-end gap-2">
            <span className={stage(file).tone}>{stage(file).label}</span>
            {settled(file) && (
              <button
                type="button"
                onClick={() => onReadAgain({ file })}
                aria-label={`Read ${file.name} again`}
                className="btn-secondary py-1 text-xs"
              >
                Read again
              </button>
            )}
            <button
              type="button"
              onClick={() => onDelete(file)}
              aria-label={`Delete ${file.name}`}
              className="btn-secondary py-1 text-xs"
            >
              Delete
            </button>
          </div>
        </li>
      ))}
    </ul>
  );
}
