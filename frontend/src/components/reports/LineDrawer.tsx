// What a figure of a report is made of: its entries, the rows that they are from, and the files.

import Link from "next/link";
import { useTranslations } from "next-intl";

import type { Behind } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";

import { Sheet } from "../Sheet";
import { ErrorAlert, Loading } from "../ui";

type Source = Behind["items"][number]["sources"][number];

const LINK = "font-medium text-accent hover:underline";

/** The row and the file that an entry is from. A balance that a file prints and a list of holdings have no row. */
function From({ source, currency, held }: { source: Source; currency: string; held: boolean }) {
  const { row, file_id, file_name } = source;
  const address = `/api/files/${file_id}/content`;
  const t = useTranslations("statements.behind");
  const { day } = useDates();
  return (
    <li className="space-y-0.5">
      <p className="break-words text-content-muted">
        {row?.date && row.amount
          ? t("row", {
              day: day(row.date),
              direction: row.direction === "in" ? "in" : "out",
              amount: money(row.amount, row.currency ?? currency),
              text: row.text,
            })
          : held
            ? t("listed")
            : t("printed")}
      </p>
      <p className="flex flex-wrap gap-x-3">
        <a href={address} target="_blank" rel="noreferrer" className={`${LINK} min-w-0 break-all`}>
          {file_name}
        </a>
        <a href={address} download={file_name} aria-label={t("downloadNamed", { file: file_name })} className={LINK}>
          {t("download")}
        </a>
      </p>
    </li>
  );
}

interface Props {
  name: string;
  data?: Behind;
  error: Error | null;
  /** In a column of the page, not over it. */
  beside?: boolean;
  onClose: () => void;
  /** Ask the chat about this figure. */
  onAsk: () => void;
}

export function LineDrawer({ name, data, error, beside, onClose, onAsk }: Props) {
  const t = useTranslations("statements.behind");
  const { day } = useDates();
  return (
    <Sheet title={t("title", { name })} beside={beside} onClose={onClose}>
      {error && <ErrorAlert message={error.message} />}
      {!data && !error && <Loading label={t("loading")} />}
      {data && (
        <div className="space-y-3 text-sm">
          <p className="flex justify-between gap-3 font-semibold">
            <span>{t("entries", { count: data.items.length })}</span>
            <span className="tabular-nums">{money(data.total, data.currency)}</span>
          </p>
          <button type="button" className={`${LINK} text-xs`} onClick={onAsk}>
            {t("ask")}
          </button>
          <ul aria-label={t("list")} className="divide-y">
            {data.items.map((entry) => (
              <li key={entry.entry_id ?? entry.memo} className="space-y-1 py-3">
                <p className="flex items-start justify-between gap-3">
                  <span className="min-w-0 break-words">
                    {entry.entry_id ? (
                      <Link href={`/transactions/${entry.entry_id}`} className={LINK}>
                        {entry.memo}
                      </Link>
                    ) : (
                      <span className="font-medium">{entry.memo}</span>
                    )}
                    {entry.typed && <span className="badge-muted ml-2">{t("typed")}</span>}
                    <span className="block text-xs text-content-muted">{day(entry.day)}</span>
                  </span>
                  <span className="shrink-0 tabular-nums">{money(entry.amount, data.currency)}</span>
                </p>
                <ul aria-label={t("sources", { memo: entry.memo })} className="space-y-2 text-xs">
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
