"use client";

// Sending files: the drop area, and the latest uploads with how each one goes.

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useCallback, useState } from "react";

import { DocSheet } from "@/components/files/DocSheet";
import { FileQuestions } from "@/components/files/FileQuestions";
import { FileUploader } from "@/components/files/FileUploader";
import { RecordRow } from "@/components/files/RecordRow";
import { ErrorAlert, PageHeader } from "@/components/ui";
import { useDeleteFile, useFiles, useUploads } from "@/lib/api/queries";
import { useRecords } from "@/lib/api/records";

import { ReadFiles } from "./Read";

const RECENT = 10;

export default function UploadPage() {
  const t = useTranslations("files.records");
  const files = useFiles();
  const records = useRecords("added", files.data);
  const { uploads, add, resend, remove } = useUploads();
  const [open, setOpen] = useState<string>();
  const close = useCallback(() => setOpen(undefined), []);
  const recent = (records.data ?? []).filter((of) => of.kind === "file").slice(0, RECENT);
  const deletion = useDeleteFile();
  const doc = useTranslations("files.doc");
  function asked(id: string) {
    const asks = files.data?.find((of) => of.id === id)?.asks;
    return asks?.length ? asks : undefined;
  }
  // The files that were not there when the page opened were sent from it.
  const [before, setBefore] = useState<Set<string>>();
  if (!before && records.data) setBefore(new Set(records.data.map((of) => of.id)));
  const read = before
    ? (records.data ?? []).filter((of) => of.kind === "file" && !before.has(of.id) && (of.status === "done" || of.status === "gap"))
    : [];
  const failed = files.error ?? records.error ?? deletion.error;
  function discard(id: string, name: string) {
    const file = files.data?.find((of) => of.id === id);
    if (file && window.confirm(doc("confirmDelete", { name }))) deletion.mutate(file);
  }
  return (
    <div className="space-y-3">
      <PageHeader title={t("uploadTitle")} />
      <FileUploader uploads={uploads} onFiles={add} onResend={resend} onRemove={remove} />
      {failed && <ErrorAlert message={failed.message} />}
      {read.length > 0 && <ReadFiles files={read} />}
      <div className="flex items-center justify-between gap-3">
        <h2 className="mx-1 text-[13px] font-semibold text-content-muted">{t("recent")}</h2>
        <Link href="/files" className="flex min-h-11 items-center text-sm text-accent hover:underline">
          {t("all")} ›
        </Link>
      </div>
      <div role="list" aria-label={t("recent")} className="card divide-y overflow-hidden">
        {recent.length === 0 && <p className="px-3.5 py-3 text-sm text-content-muted">{t("noUpload")}</p>}
        {recent.map((of) => (
          <div key={of.id}>
            <RecordRow of={of} onOpen={setOpen} />
            {asked(of.id) && <FileQuestions fileId={of.id} name={of.title} asks={asked(of.id)!} quick />}
            {of.status === "fail" && (
              <div className="flex justify-end px-3 pb-2">
                <button
                  type="button"
                  disabled={deletion.isPending}
                  aria-label={t("removeOf", { name: of.title })}
                  className="chip"
                  onClick={() => discard(of.id, of.title)}
                >
                  {t("remove")}
                </button>
              </div>
            )}
          </div>
        ))}
      </div>
      {open && <DocSheet fileId={open} onClose={close} />}
    </div>
  );
}
