// The files that were deleted: each can be restored, or purged for good, its original included.

import { useTranslations } from "next-intl";

import { ErrorAlert } from "@/components/ui";
import { useDeletedFiles, usePurgeFile, useRestoreFile } from "@/lib/api/queries";

export function DeletedFiles() {
  const t = useTranslations("files.deleted");
  const files = useDeletedFiles();
  const restoring = useRestoreFile();
  const purging = usePurgeFile();
  const failed = files.error ?? restoring.error ?? purging.error;
  const busy = restoring.isPending || purging.isPending;
  if (!failed && !files.data?.length) return null;
  return (
    <section aria-label={t("title")} className="space-y-2">
      <h2 className="text-sm font-medium text-content-muted">{t("title")}</h2>
      <p className="text-xs text-content-muted">{t("note")}</p>
      {failed && <ErrorAlert message={failed.message} />}
      <ul className="card divide-y">
        {(files.data ?? []).map((file) => (
          <li key={file.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
            <span className="min-w-0 break-words text-sm">{file.name}</span>
            <span className="flex gap-2">
              <button
                type="button"
                disabled={busy}
                className="btn-secondary py-1 text-xs"
                aria-label={t("restoreOf", { name: file.name })}
                onClick={() => restoring.mutate(file)}
              >
                {t("restore")}
              </button>
              <button
                type="button"
                disabled={busy}
                className="btn-secondary py-1 text-xs text-status-error"
                aria-label={t("purgeOf", { name: file.name })}
                onClick={() => window.confirm(t("confirmPurge", { name: file.name })) && purging.mutate(file)}
              >
                {t("purge")}
              </button>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
