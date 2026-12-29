import type { FileState } from "@/lib/api/queries";
import { moment } from "@/lib/format";

/** The stage that the server names. A file that is read is not yet in the reports until the books have it. */
function stage({ stage, booked }: FileState) {
  if (stage === "failed") return { label: "Failed", tone: "badge-error" };
  if (stage === "uploaded") return { label: "Waiting to be read", tone: "badge-muted" };
  if (stage === "reading") return { label: "Reading", tone: "badge-warning" };
  return booked ? { label: "In the books", tone: "badge-success" } : { label: "Booking", tone: "badge-warning" };
}

export function FileList({ files }: { files: FileState[] }) {
  if (files.length === 0) return <p className="card p-8 text-center text-sm text-content-muted">No files yet.</p>;
  return (
    <ul aria-label="Files" className="card divide-y">
      {files.map((file) => (
        <li key={file.id} className="flex items-start gap-3 px-4 py-3">
          <div className="min-w-0 flex-1">
            <p className="break-words text-sm font-medium">{file.name}</p>
            <p className="text-xs text-content-muted">since {moment(file.stage_at)}</p>
            {file.reason && <p className="mt-1 break-words text-xs text-status-error">{file.reason}</p>}
          </div>
          <span className={stage(file).tone}>{stage(file).label}</span>
        </li>
      ))}
    </ul>
  );
}
