"use client";

// Everything that was put in, files and what was typed: by the months that it is of or by when it came, and by what it
// needs. A file opens over the list; what was typed opens the page that lists it.

import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useState } from "react";

import { Notices } from "@/components/books/Notices";
import { DeletedFiles } from "@/components/files/DeletedFiles";
import { DocSheet } from "@/components/files/DocSheet";
import { FileUploader } from "@/components/files/FileUploader";
import { RecordRow, useShortMonth } from "@/components/files/RecordRow";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useFileHeaders, useFiles, useUploads } from "@/lib/api/queries";
import { type FileRecord, useRecords } from "@/lib/api/records";
import { dayText } from "@/lib/dates";
import { useNames } from "@/lib/names";

const ORDERS = ["period", "added", "account", "institution", "status"] as const;
const STATES = ["all", "working", "to_do", "done"] as const;

type Shown = (typeof STATES)[number];
type Order = (typeof ORDERS)[number];

// What needs the person stands first.
const BY_STATE = ["to_do", "working", "done"] as const;

/** The records under the period, the day of upload, the account, the institution or the state of each. The last three
 * are sorted here: a group of names by its name, one that nobody named last. */
function useGroups(records: FileRecord[], order: Order, institutions: Map<string, string>) {
  const t = useTranslations("files.records");
  const locale = useLocale() as "en" | "zh";
  const month = useShortMonth();
  const names = useNames();
  const account = (name: string) => (name === "Investments" ? t("investments") : names.account(name));
  function name(of: FileRecord): string {
    if (order === "added") {
      return of.added_at ? t("uploadedOn", { day: dayText(of.added_at.slice(0, 10), locale) }) : t("noTime");
    }
    if (order === "account") return of.accounts.map(account).join(t("separator")) || t("noAccount");
    if (order === "institution") return institutions.get(of.id) || t("noInstitution");
    if (order === "status") return t(`groupOfState.${of.state}`);
    return of.last_day ? t("periodGroup", { month: month(of.last_day) }) : t("noPeriod");
  }
  const groups = new Map<string, FileRecord[]>();
  for (const of of records) groups.set(name(of), [...(groups.get(name(of)) ?? []), of]);
  const listed = [...groups];
  if (order === "account" || order === "institution") {
    const none = order === "account" ? t("noAccount") : t("noInstitution");
    listed.sort(([a], [b]) => Number(a === none) - Number(b === none) || a.localeCompare(b));
  }
  if (order === "status") listed.sort(([, [a]], [, [b]]) => BY_STATE.indexOf(a.state) - BY_STATE.indexOf(b.state));
  return listed;
}

export default function FilesPage() {
  const t = useTranslations("files.records");
  const coverage = useTranslations("pages.coverage");
  const files = useFiles();
  const [order, setOrder] = useState<Order>("period");
  const [shown, setShown] = useState<Shown>("all");
  const records = useRecords(order === "added" ? "added" : "period", files.data);
  const headers = useFileHeaders(files.data).data;
  const institutions = new Map(
    (headers ?? []).flatMap((of) => (of.institution ? [[of.file_id, of.institution] as const] : [])),
  );
  const all = records.data ?? [];
  const chosen = shown === "all" ? all : all.filter((of) => of.state === shown);
  // What was uploaded and what was typed by hand are two lists.
  const groups = useGroups(chosen.filter((of) => of.kind === "file"), order, institutions);
  const typed = chosen.filter((of) => of.kind !== "file");
  const { uploads, add, resend, remove } = useUploads();
  const [open, setOpen] = useState<string>();
  const close = useCallback(() => setOpen(undefined), []);
  // Where nothing was put in yet, the files are sent from here; the area stays while they arrive.
  const [first, setFirst] = useState(false);
  if (!first && records.data?.length === 0) setFirst(true);
  const failed = files.error ?? records.error;
  const count = (state: Shown) => (state === "all" ? all.length : all.filter((of) => of.state === state).length);
  return (
    <div className="space-y-3">
      <PageHeader title={t("title")} />
      {(first || uploads.length > 0) && <FileUploader uploads={uploads} onFiles={add} onResend={resend} onRemove={remove} />}
      {failed && <ErrorAlert message={failed.message} />}
      {all.length > 0 && (
        <>
          <div role="group" aria-label={t("order")} className="flex flex-wrap gap-2">
            {ORDERS.map((of) => (
              <button key={of} type="button" aria-pressed={order === of} className="chip" onClick={() => setOrder(of)}>
                {t(`orders.${of}`)}
              </button>
            ))}
          </div>
          <div role="group" aria-label={t("show")} className="flex flex-wrap gap-2">
            {STATES.map((of) => (
              <button key={of} type="button" aria-pressed={shown === of} className="chip" onClick={() => setShown(of)}>
                {t(`states.${of}`, { count: count(of) })}
              </button>
            ))}
          </div>
        </>
      )}
      {!records.data ? (
        !failed && <Loading label={t("loading")} />
      ) : (
        <>
          {chosen.length === 0 && (
            <p className="card p-8 text-center text-sm text-content-muted">{t(all.length > 0 ? "noneShown" : "empty")}</p>
          )}
          <div role="list" aria-label={t("label")} className="space-y-1">
            {groups.map(([name, of]) => (
              <div key={name}>
                <h2 className="mx-1 mb-1 mt-2 text-[13px] font-semibold text-content-muted">{name}</h2>
                <div className="card divide-y overflow-hidden">
                  {of.map((record) => (
                    <RecordRow key={record.id} of={record} onOpen={setOpen} />
                  ))}
                </div>
              </div>
            ))}
          </div>
          {typed.length > 0 && (
            <section aria-label={t("typed")}>
              <h2 className="mx-1 mb-1 mt-4 text-sm font-semibold">{t("typed")}</h2>
              <div role="list" aria-label={t("typed")} className="card divide-y overflow-hidden">
                {typed.map((record) => (
                  <RecordRow key={record.id} of={record} onOpen={setOpen} />
                ))}
              </div>
            </section>
          )}
        </>
      )}
      <DeletedFiles />
      <Notices />
      <div className="flex flex-wrap gap-x-4">
        <Link href="/coverage" className="flex min-h-11 items-center text-sm text-accent hover:underline">
          {coverage("see")} ›
        </Link>
      </div>
      {open && <DocSheet fileId={open} onClose={close} />}
    </div>
  );
}
