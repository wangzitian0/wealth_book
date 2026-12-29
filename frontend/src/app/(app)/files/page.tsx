"use client";

import { FileList } from "@/components/files/FileList";
import { FileUploader } from "@/components/files/FileUploader";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { type FileState, useDeleteFile, useFiles, useUploads } from "@/lib/api/queries";

export default function FilesPage() {
  const files = useFiles();
  const { uploads, add, resend, remove } = useUploads();
  const deletion = useDeleteFile();

  function confirmDelete(file: FileState) {
    if (window.confirm(`Delete ${file.name}? What it brought leaves your books and reports.`)) deletion.mutate(file);
  }
  return (
    <div className="space-y-6">
      <PageHeader title="Files" description="Statements of your banks and cards. Each one is read and booked by itself." />
      <FileUploader uploads={uploads} onFiles={add} onResend={resend} onRemove={remove} />
      {files.error && <ErrorAlert message={files.error.message} />}
      {deletion.error && <ErrorAlert message={deletion.error.message} />}
      {files.data ? (
        <FileList files={files.data} onDelete={confirmDelete} />
      ) : (
        !files.error && <Loading label="Loading files" />
      )}
    </div>
  );
}
