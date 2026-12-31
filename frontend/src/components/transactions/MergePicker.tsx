// Which other transaction to put into this one: one of the days around it, found by its words.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Sheet } from "@/components/Sheet";
import { ErrorAlert, Loading } from "@/components/ui";
import { type ChangeSaid, type Transaction, useTransactions } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, signed } from "@/lib/format";

/** How far from the day of this one another is looked for. */
const AROUND = 31 * 24 * 60 * 60 * 1000;

export function MergePicker({
  into,
  busy,
  onSay,
  onClose,
}: {
  into: Transaction;
  busy: boolean;
  onSay: (said: ChangeSaid) => Promise<boolean>;
  onClose: () => void;
}) {
  const t = useTranslations("transactions");
  const dates = useDates();
  const all = useTransactions();
  const [text, setText] = useState("");
  const away = (day: string) => Math.abs(Date.parse(day) - Date.parse(into.day));
  // One of rows or of notes: one that is struck out holds nothing to put in, and one that waits is counted nowhere.
  const found = (all.data ?? [])
    .filter((of) => of.id !== into.id && (of.rows > 0 || of.how === "typed") && of.lines.length > 0 && !of.waiting)
    .filter((of) => away(of.day) <= AROUND && of.memo.toLowerCase().includes(text.trim().toLowerCase()))
    .sort((one, other) => away(one.day) - away(other.day));
  return (
    <Sheet title={t("merge.title")} onClose={onClose}>
      <div className="space-y-3 text-sm">
        <p className="text-content-muted">{t("merge.explain")}</p>
        <input
          aria-label={t("merge.search")}
          type="search"
          className="input w-full"
          placeholder={t("merge.search")}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        {all.error && <ErrorAlert message={all.error.message} />}
        {!all.data ? (
          !all.error && <Loading label={t("common.loading")} />
        ) : found.length === 0 ? (
          <p className="text-content-muted">{t("merge.none")}</p>
        ) : (
          <ul className="card divide-y">
            {found.slice(0, 50).map((of) => (
              <li key={of.id}>
                <button
                  type="button"
                  disabled={busy}
                  className="flex w-full items-baseline justify-between gap-3 px-3 py-2.5 text-left hover:bg-surface-muted"
                  // A refusal is said on the page, under this panel: it closes either way.
                  onClick={() => void onSay({ aspect: "merge", other_id: of.id }).then(onClose)}
                >
                  <span className="min-w-0 break-words">
                    <span className="font-medium">{of.memo}</span>
                    <span className="block text-xs text-content-muted">{dates.day(of.day)}</span>
                  </span>
                  <span className="shrink-0 tabular-nums">
                    {of.moved.map(({ currency, amount }) => (
                      <span key={currency} className="ml-2">
                        {of.transfer ? money(amount, currency) : signed(amount, currency)}
                      </span>
                    ))}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Sheet>
  );
}
