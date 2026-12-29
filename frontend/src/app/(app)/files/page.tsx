"use client";

import { FileList } from "@/components/files/FileList";
import { FileUploader } from "@/components/files/FileUploader";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { type FileState, useDeleteFile, useFiles, useReadFileAgain, useUploads } from "@/lib/api/queries";

export default function FilesPage() {
  const files = useFiles();
  const { uploads, add, resend, remove } = useUploads();
  const deletion = useDeleteFile();
  const reading = useReadFileAgain();
  const failed = deletion.error ?? reading.error;

  function confirmDelete(file: FileState) {
    if (window.confirm(`Delete ${file.name}? What it brought leaves your books and reports.`)) deletion.mutate(file);
  }
  return (
    <div className="space-y-6">
      <PageHeader title="Files" description="Statements of your banks and cards. Each one is read and booked by itself." />
      <FileUploader uploads={uploads} onFiles={add} onResend={resend} onRemove={remove} />
      {files.error && <ErrorAlert message={files.error.message} />}
      {failed && <ErrorAlert message={failed.message} />}
      {files.data ? (
        <FileList files={files.data} onReadAgain={reading.mutate} onDelete={confirmDelete} />
      ) : (
        !files.error && <Loading label="Loading files" />
      )}
    </div>
  );
}
