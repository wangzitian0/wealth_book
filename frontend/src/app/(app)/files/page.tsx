"use client";

import { Coverage } from "@/components/files/Coverage";
import { FileList } from "@/components/files/FileList";
import { FileUploader } from "@/components/files/FileUploader";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  type FileState,
  useCoverage,
  useDeleteFile,
  useFileHeaders,
  useFiles,
  useReadFileAgain,
  useSettings,
  useUnlockFile,
  useUploads,
} from "@/lib/api/queries";

export default function FilesPage() {
  const files = useFiles();
  const coverage = useCoverage();
  const headers = useFileHeaders(files.data);
  const base = useSettings().data?.base_currency;
  const { uploads, add, resend, remove } = useUploads();
  const deletion = useDeleteFile();
  const reading = useReadFileAgain();
  const unlocking = useUnlockFile();
  const failed = deletion.error ?? reading.error ?? headers.error;

  function confirmDelete(file: FileState) {
    if (window.confirm(`Delete ${file.name}? What it brought leaves your books and reports.`)) deletion.mutate(file);
  }
  return (
    <div className="space-y-6">
      <PageHeader title="Files" description="Statements of your banks and cards. Each one is read and booked by itself." />
      <FileUploader uploads={uploads} onFiles={add} onResend={resend} onRemove={remove} />
      {files.error && <ErrorAlert message={files.error.message} />}
      {coverage.error && <ErrorAlert message={coverage.error.message} />}
      {failed && <ErrorAlert message={failed.message} />}
      {files.data ? (
        <FileList
          files={files.data}
          headers={headers.data}
          base={base}
          onUnlock={unlocking.mutate}
          refused={unlocking.error ? { id: unlocking.variables.file.id, reason: unlocking.error.message } : undefined}
          onReadAgain={reading.mutate}
          onDelete={confirmDelete}
        />
      ) : (
        !files.error && <Loading label="Loading files" />
      )}
      {coverage.data && <Coverage report={coverage.data} />}
    </div>
  );
}
