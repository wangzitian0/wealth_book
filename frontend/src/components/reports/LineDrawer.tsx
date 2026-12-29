// What a figure of a report is made of: its entries, the rows that they are from, and the files.

import type { Behind } from "@/lib/api/queries";
import { day, money } from "@/lib/format";

import { Sheet } from "../Sheet";
import { ErrorAlert, Loading } from "../ui";

type Source = Behind["items"][number]["sources"][number];

const LINK = "font-medium text-accent hover:underline";

/** The row and the file that an entry is from. A balance that a file prints and a list of holdings have no row. */
function From({ source, currency, held }: { source: Source; currency: string; held: boolean }) {
  const { row, file_id, file_name } = source;
  const address = `/api/files/${file_id}/content`;
  return (
    <li className="space-y-0.5">
      <p className="break-words text-content-muted">
        {row?.date && row.amount
          ? `${day(row.date)} · ${row.direction === "in" ? "In" : "Out"} ${money(row.amount, row.currency ?? currency)} · ${row.text}`
          : held
            ? "The holdings that this file lists"
            : "The balance that this file prints"}
      </p>
      <p className="flex flex-wrap gap-x-3">
        <a href={address} target="_blank" rel="noreferrer" className={`${LINK} min-w-0 break-all`}>
          {file_name}
        </a>
        <a href={address} download={file_name} aria-label={`Download ${file_name}`} className={LINK}>
          Download
        </a>
      </p>
    </li>
  );
}

interface Props {
  name: string;
  data?: Behind;
  error: Error | null;
  onClose: () => void;
  /** Ask the chat about this figure. */
  onAsk: () => void;
}

export function LineDrawer({ name, data, error, onClose, onAsk }: Props) {
  return (
    <Sheet title={`Behind ${name}`} onClose={onClose}>
      {error && <ErrorAlert message={error.message} />}
      {!data && !error && <Loading label="Loading the entries" />}
      {data && (
        <div className="space-y-3 text-sm">
          <p className="flex justify-between gap-3 font-semibold">
            <span>{data.items.length === 1 ? "1 entry" : `${data.items.length} entries`}, adding up to</span>
            <span className="tabular-nums">{money(data.total, data.currency)}</span>
          </p>
          <button type="button" className={`${LINK} text-xs`} onClick={onAsk}>
            Ask about this figure
          </button>
          <ul aria-label="Entries behind the figure" className="divide-y">
            {data.items.map((entry) => (
              <li key={entry.entry_id ?? entry.memo} className="space-y-1 py-3">
                <p className="flex items-start justify-between gap-3">
                  <span className="min-w-0 break-words">
                    <span className="font-medium">{entry.memo}</span>
                    {entry.typed && <span className="badge-muted ml-2">Typed</span>}
                    <span className="block text-xs text-content-muted">{day(entry.day)}</span>
                  </span>
                  <span className="shrink-0 tabular-nums">{money(entry.amount, data.currency)}</span>
                </p>
                <ul aria-label={`Sources of ${entry.memo}`} className="space-y-2 text-xs">
                  {entry.sources.map((source) => (
                    <From
                      key={source.row?.id ?? source.file_id}
                      source={source}
                      currency={data.currency}
                      held={entry.entry_id === null}
                    />
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Sheet>
  );
}
