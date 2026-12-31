"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { DeletedFiles } from "@/components/files/DeletedFiles";
import { type FileGroup, FileList, groupOf, lastDayOf } from "@/components/files/FileList";
import { FileUploader } from "@/components/files/FileUploader";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  type FileHeader,
  type FileState,
  useDeleteFile,
  useFileHeaders,
  useFiles,
  useReadFileAgain,
  useSettings,
  useUnlockFile,
  useUploads,
} from "@/lib/api/queries";

const GROUPS = ["all", "reading", "act", "done"] as const;
const ORDERS = ["upload", "period"] as const;

type Shown = "all" | FileGroup;
type Order = (typeof ORDERS)[number];

interface ShowProps {
  files: FileState[];
  headers: FileHeader[];
  shown: Shown;
  order: Order;
  onShow: (shown: Shown) => void;
  onOrder: (order: Order) => void;
}

/** Which of the files are listed, and in which order. */
function Show({ files, headers, shown, order, onShow, onOrder }: ShowProps) {
  const t = useTranslations("files.page");
  const count = (group: Shown) =>
    group === "all" ? files.length : files.filter((file) => groupOf(file, headers) === group).length;
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div role="group" aria-label={t("show")} className="flex flex-wrap gap-2">
        {GROUPS.map((group) => (
          <button
            key={group}
            type="button"
            aria-pressed={shown === group}
            className={`${shown === group ? "btn-primary" : "btn-secondary"} py-1 text-xs`}
            onClick={() => onShow(group)}
          >
            {t(`groups.${group}`, { count: count(group) })}
          </button>
        ))}
      </div>
      <label className="flex items-center gap-1.5 text-xs text-content-muted">
        {t("sort")}
        <select className="input py-1 text-xs" value={order} onChange={(e) => onOrder(e.target.value as Order)}>
          {ORDERS.map((of) => (
            <option key={of} value={of}>
              {t(`orders.${of}`)}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}

export default function FilesPage() {
  const t = useTranslations("files.page");
  const coverage = useTranslations("pages.coverage");
  const files = useFiles();
  const headers = useFileHeaders(files.data);
  const base = useSettings().data?.base_currency;
  const { uploads, add, resend, remove } = useUploads();
  const deletion = useDeleteFile();
  const reading = useReadFileAgain();
  const unlocking = useUnlockFile();
  const failed = deletion.error ?? reading.error ?? headers.error;
  const [shown, setShown] = useState<Shown>("all");
  const [order, setOrder] = useState<Order>("upload");
  const known = headers.data ?? [];
  const chosen = (files.data ?? []).filter((file) => shown === "all" || groupOf(file, known) === shown);
  // The server lists the newest upload first; by period, the file that reaches the latest day is first.
  const listed =
    order === "upload" ? chosen : chosen.toSorted((a, b) => lastDayOf(b, known).localeCompare(lastDayOf(a, known)));

  function confirmDelete(file: FileState) {
    if (window.confirm(t("confirmDelete", { name: file.name }))) deletion.mutate(file);
  }
  return (
    <div className="space-y-6">
      <PageHeader title={t("title")} description={t("description")} />
      <FileUploader uploads={uploads} onFiles={add} onResend={resend} onRemove={remove} />
      {files.error && <ErrorAlert message={files.error.message} />}
      {failed && <ErrorAlert message={failed.message} />}
      {!!files.data?.length && (
        <Show files={files.data} headers={known} shown={shown} order={order} onShow={setShown} onOrder={setOrder} />
      )}
      {files.data && files.data.length > 0 && listed.length === 0 ? (
        <p className="card p-8 text-center text-sm text-content-muted">{t("noneShown")}</p>
      ) : files.data ? (
        <FileList
          files={listed}
          headers={headers.data}
          base={base}
          onUnlock={unlocking.mutate}
          refused={unlocking.error ? { id: unlocking.variables.file.id, reason: unlocking.error.message } : undefined}
          onReadAgain={reading.mutate}
          onDelete={confirmDelete}
        />
      ) : (
        !files.error && <Loading label={t("loading")} />
      )}
      <DeletedFiles />
      <Link href="/coverage" className="block text-sm text-accent hover:underline">
        {coverage("see")} ›
      </Link>
    </div>
  );
}
