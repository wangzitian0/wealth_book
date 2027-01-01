import Link from "next/link";
import { useTranslations } from "next-intl";

import { FileQuestions } from "@/components/files/FileQuestions";
import { SaidFields, saidIn } from "@/components/files/SaidFields";
import type { Said } from "@/lib/api/client";
import type { FileHeader, FileState } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { useSaid } from "@/lib/said";
import { money } from "@/lib/format";

/** The amount by which something does not add up: how far, not which way. */
const apart = (difference: string, currency: string) => money(difference.replace(/^-/, ""), currency);

const isOff = (check: { difference: string }) => Number(check.difference) !== 0;

export type FileGroup = "reading" | "act" | "done";

/** Where a file stands: the books do not have it yet, it asks for something of a person, or there is nothing to do. */
export function groupOf(file: FileState, headers: FileHeader[]): FileGroup {
  const off = headers.some((of) => of.file_id === file.id && [...of.checks, ...of.holding_checks].some(isOff));
  if (file.stage === "failed" || file.locked || file.asks?.length || off) return "act";
  return file.stage === "read" && file.booked ? "done" : "reading";
}

/** The last day that the file says anything of; none: it was not read, or it prints no day. */
export function lastDayOf(file: FileState, headers: FileHeader[]): string {
  const days = headers.filter((of) => of.file_id === file.id).flatMap((of) => [of.end, of.listed?.on ?? null]);
  return days.filter(Boolean).sort().at(-1) ?? "";
}

/** What was read out of the file, and the days that it is of. */
function Read({ file, headers }: { file: FileState; headers: FileHeader[] }) {
  const t = useTranslations("files.list");
  const dates = useDates();
  const holdings = headers.reduce((sum, of) => sum + (of.listed?.holdings.length ?? 0), 0);
  const starts = headers.flatMap((of) => of.start ?? []).sort();
  const end = lastDayOf(file, headers);
  const said = [
    (file.rows > 0 || holdings === 0) && t("rows", { count: file.rows }),
    holdings > 0 && t("holdings", { count: holdings }),
    end && (starts[0] && starts[0] !== end ? Object.values(dates.span(starts[0], end)).join(" – ") : dates.day(end)),
  ];
  return <p className="text-xs text-content-muted">{said.filter(Boolean).join(" · ")}</p>;
}

/** The stage that the server names. A file that is read is not yet in the reports until the books have it. */
function stage({ stage, booked }: FileState) {
  if (stage === "failed") return { name: "failed", tone: "badge-error" } as const;
  if (stage === "uploaded") return { name: "uploaded", tone: "badge-muted" } as const;
  if (stage === "reading") return { name: "reading", tone: "badge-warning" } as const;
  return booked
    ? ({ name: "booked", tone: "badge-success" } as const)
    : ({ name: "booking", tone: "badge-warning" } as const);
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
  const t = useTranslations("files.list");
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
        aria-label={t("password", { name: file.name })}
        className="input min-w-0 flex-1 py-1 text-sm"
      />
      <button type="submit" className="btn-secondary py-1 text-xs">
        {t("open")}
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
  const t = useTranslations("files.list");
  return (
    <details className="mt-2">
      <summary className="cursor-pointer text-xs text-content-muted">{t("hintToggle")}</summary>
      <form
        aria-label={t("hintForm", { name: file.name })}
        className="mt-2 space-y-2"
        onSubmit={(event) => {
          event.preventDefault();
          onRead(saidIn(event.currentTarget));
        }}
      >
        <SaidFields of={file.name} again />
        <button type="submit" className="btn-secondary py-1 text-xs">
          {t("hintSubmit")}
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
      adds: check === undefined ? undefined : !isOff(check),
      off: check !== undefined && isOff(check) ? check.difference : undefined,
    };
  });
}

function Balances({ headers, base }: { headers: FileHeader[]; base: string }) {
  const t = useTranslations("files.list");
  // A list of holdings alone has no balances and no rows to check.
  const lines = headers
    .filter((header) => !header.listed || header.checks.length > 0 || header.balances.length > 0)
    .flatMap((header) => balancesOf(header, base).map((of) => ({ header, ...of })));
  return lines.map(({ header, currency, opening, closing, adds, off }) => (
    <p key={`${header.account_id} ${currency}`} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
      {lines.length > 1 && (
        <span className="font-medium">
          {[header.institution, header.account, currency].filter(Boolean).join(" · ")}
        </span>
      )}
      {/* A file that prints neither balance says nothing of them. */}
      {(opening || closing) && (
        <>
          <span>
            <span className="text-content-muted">{t("opening")}</span>{" "}
            {opening ? money(opening, currency) : t("notPrinted")}
          </span>
          <span>
            <span className="text-content-muted">{t("closing")}</span>{" "}
            {closing ? money(closing, currency) : t("notPrinted")}
          </span>
        </>
      )}
      {adds === undefined ? (
        <span className="badge-muted">{t("notChecked")}</span>
      ) : (
        <span className={adds ? "badge-success" : "badge-warning"}>{adds ? t("addsUp") : t("doesNotAddUp")}</span>
      )}
      {off !== undefined && <span className="text-status-warning">{t("off", { amount: apart(off, currency) })}</span>}
    </p>
  ));
}

/** The file as it was uploaded: of every file, read or not, in the books or not. */
function Original({ file }: { file: FileState }) {
  const t = useTranslations("files.list");
  const address = `/api/files/${file.id}/content`;
  const link = "tap text-accent hover:underline";
  return (
    <p className="flex flex-wrap gap-x-3 text-xs">
      <a
        href={address}
        target="_blank"
        rel="noreferrer"
        aria-label={t("openOriginalOf", { name: file.name })}
        className={link}
      >
        {t("openOriginal")}
      </a>
      <a href={address} download={file.name} aria-label={t("downloadOf", { name: file.name })} className={link}>
        {t("download")}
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
  /** What the list is called, where the page has another list of files. */
  label?: string;
}

export function FileList({ files, headers, base, onUnlock, refused, onReadAgain, onDelete, label }: Props) {
  const t = useTranslations("files.list");
  const dates = useDates();
  const said = useSaid();
  if (files.length === 0) return <p className="card p-8 text-center text-sm text-content-muted">{t("empty")}</p>;
  const of = (file: FileState) => headers?.filter((each) => each.file_id === file.id) ?? [];
  return (
    <ul aria-label={label ?? t("label")} className="card divide-y">
      {files.map((file) => (
        <li key={file.id} className="flex items-start gap-3 px-4 py-3">
          <div className="min-w-0 flex-1">
            <p className="break-words text-sm font-medium">
              <Link href={`/files/${file.id}`} className="hover:underline">
                {file.name}
              </Link>
            </p>
            <p className="text-xs text-content-muted">{t("since", { moment: dates.moment(file.stage_at) })}</p>
            <Original file={file} />
            {file.stage === "read" && headers && <Read file={file} headers={of(file)} />}
            {file.stage === "read" && base && <Balances headers={of(file)} base={base} />}
            {base &&
              of(file)
                .flatMap((header) => header.holding_checks.filter(isOff))
                .map((check) => (
                  <p key={check.currency ?? base} className="text-xs text-status-warning">
                    {t("holdingsOff", { amount: apart(check.difference, check.currency ?? base) })}
                  </p>
                ))}
            {file.reason && <p className="mt-1 break-words text-xs text-status-error">{said(file.reason)}</p>}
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
            <span className={stage(file).tone}>{t(`stage.${stage(file).name}`)}</span>
            {settled(file) && (
              <button
                type="button"
                onClick={() => onReadAgain({ file })}
                aria-label={t("readAgainOf", { name: file.name })}
                className="btn-secondary py-1 text-xs"
              >
                {t("readAgain")}
              </button>
            )}
            <button
              type="button"
              onClick={() => onDelete(file)}
              aria-label={t("deleteOf", { name: file.name })}
              className="btn-danger py-1 text-xs"
            >
              {t("delete")}
            </button>
          </div>
        </li>
      ))}
    </ul>
  );
}
