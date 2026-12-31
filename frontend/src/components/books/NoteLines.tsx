// The lines of statements that a note which waits may be, the one that is asked about first, each with the answer that
// it is that line.

import { useTranslations } from "next-intl";

import type { ChangeSaid, Point } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";

interface Props {
  point: Point;
  busy: boolean;
  onSay: (said: ChangeSaid) => void;
}

export function NoteLines({ point, busy, onSay }: Props) {
  const t = useTranslations("transactions.waiting");
  const { day } = useDates();
  if (point.movements.length === 0) return null;
  return (
    <div className="space-y-1">
      <p className="text-content-muted">{t("lines", { count: point.movements.length })}</p>
      <ul className="divide-y rounded-md border">
        {point.movements.map((line, at) => {
          const about = `${day(line.day)} ${line.text} ${money(line.amount, point.currency!)}`;
          return (
            <li key={line.row_id} className="space-y-1 p-2">
              <p className="break-words">{about}</p>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy}
                  aria-label={t("sameAs", { line: about })}
                  className={at === 0 ? "btn-primary py-1" : "btn-secondary py-1"}
                  onClick={() => onSay({ aspect: "pair", row_id: line.row_id, same: true })}
                >
                  {t("same")}
                </button>
                {at === 0 && (
                  <button
                    type="button"
                    disabled={busy}
                    className="btn-secondary py-1"
                    onClick={() => onSay({ aspect: "pair", row_id: line.row_id, same: false })}
                  >
                    {t("different")}
                  </button>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
