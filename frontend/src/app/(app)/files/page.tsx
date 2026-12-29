"use client";

import { FileList } from "@/components/files/FileList";
import { FileUploader } from "@/components/files/FileUploader";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useFiles, useUploads } from "@/lib/api/queries";

export default function FilesPage() {
  const files = useFiles();
  const { uploads, add, resend, remove } = useUploads();
  return (
    <div className="space-y-6">
      <PageHeader title="Files" description="Statements of your banks and cards. Each one is read and booked by itself." />
      <FileUploader uploads={uploads} onFiles={add} onResend={resend} onRemove={remove} />
      {files.error && <ErrorAlert message={files.error.message} />}
      {files.data ? <FileList files={files.data} /> : !files.error && <Loading label="Loading files" />}
    </div>
  );
}
