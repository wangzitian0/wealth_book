// The line of Home: how much is open and what comes first, how many files are being read or wait, and, to a person who
// has no file yet, where the first one goes.

import Link from "next/link";

import type { FileState, Point } from "@/lib/api/queries";

import { says } from "./ToConfirm";

/** "2 being read · 1 waiting to be read": the files that are not done with, without the counts of none. */
function unfinished(files: FileState[]) {
  const reading = (file: FileState) => file.stage === "reading" || file.stage === "uploaded";
  const asks = (file: FileState) => !reading(file) && (file.locked || (file.asks?.length ?? 0) > 0);
  const counts: [number, string][] = [
    // One that is read and not booked yet is on its way still.
    [files.filter((file) => file.stage === "reading" || (file.stage === "read" && !file.booked && !asks(file))).length, "being read"],
    [files.filter((file) => file.stage === "uploaded").length, "waiting to be read"],
    [files.filter(asks).length, "waiting for your answer"],
  ];
  return counts
    .filter(([count]) => count > 0)
    .map(([count, words]) => `${count} ${words}`)
    .join(" · ");
}

interface Props {
  points: Point[];
  /** Every file of the person; undefined while they are asked for. */
  files?: FileState[];
}

export function OpenLine({ points, files }: Props) {
  const [first] = points;
  const waiting = unfinished(files ?? []);
  const counted = waiting && (
    <Link href="/files" className="underline">
      Your files: {waiting}
    </Link>
  );
  if (first) {
    const count = points.length === 1 ? "1 point is open" : `${points.length} points are open`;
    return (
      <div role="note" aria-label="What is open" className="alert-warning break-words">
        <p>
          <Link href="/to-confirm" className="font-semibold underline">
            {count}
          </Link>
          . First: {first.name}: {says(first)}
        </p>
        {counted && <p>{counted}</p>}
      </div>
    );
  }
  if (!waiting && files?.length !== 0) return null;
  return (
    <div role="note" aria-label="Your files" className="card flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
      <div className="min-w-0">
        <p className="font-semibold">{waiting ? `Your files: ${waiting}` : "Upload your first statement"}</p>
        <p className="text-content-muted">
          {waiting
            ? "The three statements fill in as your files are read."
            : "The three statements fill in once a bank statement that you upload is read."}
        </p>
      </div>
      <Link href="/files" className="btn-primary">
        {waiting ? "See your files" : "Upload statements"}
      </Link>
    </div>
  );
}
