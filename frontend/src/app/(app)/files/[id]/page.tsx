"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";

import { FileList } from "@/components/files/FileList";
import { Reading } from "@/components/files/Reading";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  type FileState,
  useDeleteFile,
  useFile,
  useFileReading,
  useReadFileAgain,
  useSettings,
  useUnlockFile,
} from "@/lib/api/queries";

export default function FilePage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const file = useFile(id);
  const reading = useFileReading(file.data);
  const settings = useSettings();
  const deletion = useDeleteFile();
  const again = useReadFileAgain();
  const unlocking = useUnlockFile();
  const error = file.error ?? reading.error ?? settings.error;
  const failed = deletion.error ?? again.error ?? unlocking.error;

  function confirmDelete(of: FileState) {
    if (window.confirm(`Delete ${of.name}? What it brought leaves your books and reports.`)) {
      deletion.mutate(of, { onSuccess: () => router.push("/files") });
    }
  }
  return (
    <div className="space-y-4">
      <Link href="/files" className="text-sm text-accent hover:underline">
        All files
      </Link>
      <PageHeader title={file.data?.name ?? "File"} description="What was read from this file." />
      {error && <ErrorAlert message={error.message} />}
      {failed && <ErrorAlert message={failed.message} />}
      {file.data ? (
        <>
          <FileList
            files={[file.data]}
            onUnlock={unlocking.mutate}
            onReadAgain={again.mutate}
            onDelete={confirmDelete}
          />
          {reading.data && settings.data && (
            <Reading
              headers={reading.data.headers}
              rows={reading.data.rows}
              base={settings.data.base_currency}
              stage={file.data.stage}
            />
          )}
        </>
      ) : (
        !error && <Loading label="Loading the file" />
      )}
    </div>
  );
}
