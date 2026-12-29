"use client";

import { ToConfirmList } from "@/components/books/ToConfirm";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { inProgress, useFiles, useToConfirm } from "@/lib/api/queries";

export default function ToConfirmPage() {
  const files = useFiles();
  const points = useToConfirm();
  return (
    <div className="space-y-4">
      <PageHeader title="To confirm" description="What your files do not say, the most money first." />
      {files.data?.some(inProgress) && (
        <p role="status" className="alert-warning">
          Some files are still being read. This list can still change.
        </p>
      )}
      {points.error && <ErrorAlert message={points.error.message} />}
      {points.data ? <ToConfirmList points={points.data} /> : !points.error && <Loading label="Loading the list" />}
    </div>
  );
}
