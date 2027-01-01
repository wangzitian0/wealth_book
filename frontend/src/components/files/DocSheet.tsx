"use client";

// One file over the page that names it: where it stands and what can be done with it, and what was read from it as a
// paper, account by account, each line leading to its transaction. Over the evidence of one line it is the paper
// alone: a file is deleted or read again from its list and its page.

import Link from "next/link";
import { useTranslations } from "next-intl";

import { FileList } from "@/components/files/FileList";
import { Sheet } from "@/components/Sheet";
import { ErrorAlert, Loading } from "@/components/ui";
import {
  type BookRow,
  type FileHeader,
  type SourceRow,
  useBookRows,
  useDeleteFile,
  useFile,
  useFileReading,
  useReadFileAgain,
  useSettings,
  useUnlockFile,
} from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, signed } from "@/lib/format";
import { useNames } from "@/lib/names";

function Line({ row, book, base, lit }: { row: SourceRow; book?: BookRow; base: string; lit: boolean }) {
  const t = useTranslations("files.doc");
  const dates = useDates();
  const amount = row.amount && row.direction ? (row.direction === "in" ? row.amount : `-${row.amount}`) : undefined;
  return (
    <li
      aria-current={lit ? "true" : undefined}
      ref={lit ? (node) => node?.scrollIntoView({ block: "center" }) : undefined}
      className={`grid grid-cols-[4.5rem_1fr_auto] items-center gap-2 border-t px-3 py-1.5 ${lit ? "bg-accent-muted shadow-[inset_3px_0_0_var(--accent)]" : ""}`}
    >
      <span className="text-content-muted">{row.date && dates.day(row.date)}</span>
      <span className="min-w-0 break-words">
        {row.text}
        {book && book.state !== "counted" && <span className="badge-muted ml-1">{t(`state.${book.state}`)}</span>}
        {book && (
          <Link href={`/transactions/${book.transaction_id}`} className="block text-xs text-accent hover:underline">
            {t("transaction")} ›
          </Link>
        )}
      </span>
      <span className="shrink-0 tabular-nums">{amount && signed(amount, row.currency ?? base)}</span>
    </li>
  );
}

function Paper({ header, rows, books, base, row: asked }: { header: FileHeader; rows: SourceRow[]; books: BookRow[]; base: string; row?: string }) {
  const t = useTranslations("files.doc");
  const names = useNames();
  const dates = useDates();
  const known = new Map(books.map((of) => [of.row_id, of]));
  const name = [header.institution, names.account(header.account ?? "")].filter(Boolean).join(" · ") || t("noAccount");
  const span = header.start && header.end ? Object.values(dates.span(header.start, header.end)).join(" – ") : undefined;
  const balance = (kind: "opening" | "closing") =>
    header.balances
      .filter((of) => of.kind === kind)
      .map((of) => (
        <p key={`${kind} ${of.currency}`} className="flex justify-between border-t bg-surface-muted px-3 py-1.5">
          <span className="text-content-muted">{t(kind)}</span>
          <span className="font-semibold tabular-nums">{money(of.amount, of.currency ?? base)}</span>
        </p>
      ));
  return (
    <section aria-label={name} className="card overflow-hidden text-sm">
      <header className="border-b-2 border-content px-3 py-2">
        <h3 className="font-semibold">{name}</h3>
        {span && <p className="text-xs text-content-muted">{t("period", { span })}</p>}
      </header>
      {balance("opening")}
      <ul>
        {rows.map((row) => (
          <Line key={row.id} row={row} book={known.get(row.id)} base={base} lit={row.id === asked} />
        ))}
      </ul>
      {balance("closing")}
    </section>
  );
}

interface Props {
  fileId: string;
  /** The row that was asked about: it is marked, and brought into sight. */
  row?: string;
  onClose: () => void;
}

export function DocSheet({ fileId, row: asked, onClose }: Props) {
  const t = useTranslations("files.doc");
  const file = useFile(fileId);
  const reading = useFileReading(file.data);
  const books = useBookRows(file.data);
  const settings = useSettings();
  const deletion = useDeleteFile();
  const again = useReadFileAgain();
  const unlocking = useUnlockFile();
  const failed = file.error ?? reading.error ?? books.error ?? deletion.error ?? again.error;
  const base = settings.data?.base_currency;
  const headers = reading.data?.headers ?? [];
  const papers = base
    ? headers.map((header) => (
        <Paper
          key={header.account_id}
          header={header}
          rows={reading.data!.rows.filter((row) => row.account_id === header.account_id)}
          books={books.data ?? []}
          base={base}
          row={asked}
        />
      ))
    : null;
  const card = file.data && (
    <FileList
      label={t("list")}
      files={[file.data]}
      headers={headers}
      base={base}
      onUnlock={unlocking.mutate}
      refused={unlocking.error ? { id: unlocking.variables.file.id, reason: unlocking.error.message } : undefined}
      onReadAgain={again.mutate}
      onDelete={(of) => {
        if (window.confirm(t("confirmDelete", { name: of.name }))) deletion.mutate(of, { onSuccess: onClose });
      }}
    />
  );
  // A file that asks for something shows that first; one that was read shows what it says first.
  const asks = !file.data || file.data.stage !== "read" || !!file.data.asks?.length;
  return (
    <Sheet title={file.data ? t("title", { name: file.data.name }) : t("loading")} onClose={onClose}>
      <div className="space-y-3">
        {failed && <ErrorAlert message={failed.message} />}
        {!file.data && !failed && <Loading label={t("loading")} />}
        {asked === undefined && asks && card}
        {papers}
        {asked === undefined && !asks && card}
        {asked !== undefined && (
          <Link href={`/files/${fileId}`} className="btn-secondary w-full justify-center">
            {t("page")}
          </Link>
        )}
      </div>
    </Sheet>
  );
}
