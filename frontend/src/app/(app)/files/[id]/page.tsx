"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useTranslations } from "next-intl";

import { FileList } from "@/components/files/FileList";
import { Attempts } from "@/components/files/Attempts";
import { Pages } from "@/components/files/Pages";
import { Reading } from "@/components/files/Reading";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  type FileState,
  useBookRows,
  useCategories,
  useDeleteFile,
  useFile,
  useAttempts,
  useFileReading,
  usePages,
  useReadFileAgain,
  useSay,
  useSettings,
  useUnlockFile,
} from "@/lib/api/queries";
import { useAskAbout } from "@/lib/ask";

export default function FilePage() {
  const t = useTranslations("files");
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const file = useFile(id);
  const reading = useFileReading(file.data);
  const attempts = useAttempts(file.data);
  const pages = usePages(file.data);
  const books = useBookRows(file.data);
  const categories = useCategories();
  const say = useSay();
  const ask = useAskAbout();
  const settings = useSettings();
  const deletion = useDeleteFile();
  const again = useReadFileAgain();
  const unlocking = useUnlockFile();
  const error = file.error ?? reading.error ?? books.error ?? categories.error ?? settings.error;
  const failed = deletion.error ?? again.error ?? say.error;

  function confirmDelete(of: FileState) {
    if (window.confirm(t("page.confirmDelete", { name: of.name }))) {
      deletion.mutate(of, { onSuccess: () => router.push("/files") });
    }
  }
  return (
    <div className="space-y-4">
      <Link href="/files" className="text-sm text-accent hover:underline">
        {t("detail.all")}
      </Link>
      <PageHeader title={file.data?.name ?? t("detail.title")} description={t("detail.description")} />
      {error && <ErrorAlert message={error.message} />}
      {failed && <ErrorAlert message={failed.message} />}
      {file.data ? (
        <>
          <FileList
            files={[file.data]}
            onUnlock={unlocking.mutate}
            refused={unlocking.error ? { id: unlocking.variables.file.id, reason: unlocking.error.message } : undefined}
            onReadAgain={again.mutate}
            onDelete={confirmDelete}
          />
          <div className={pages.data?.shown ? "grid items-start gap-4 xl:grid-cols-[2fr_3fr]" : undefined}>
            {pages.data && pages.data.shown > 0 && <Pages fileId={file.data.id} {...pages.data} />}
            <div className="min-w-0 space-y-4">
              {reading.data && settings.data && (
                <Reading
                  headers={reading.data.headers}
                  rows={reading.data.rows}
                  books={books.data ?? []}
                  categories={categories.data ?? []}
                  disabled={say.isPending}
                  onSay={say.mutate}
                  onAsk={ask}
                  base={settings.data.base_currency}
                  stage={file.data.stage}
                />
              )}
              {attempts.data && attempts.data.length > 0 && <Attempts attempts={attempts.data} />}
            </div>
          </div>
        </>
      ) : (
        !error && <Loading label={t("detail.loading")} />
      )}
    </div>
  );
}
