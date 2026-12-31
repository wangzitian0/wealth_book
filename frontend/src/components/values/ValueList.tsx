import { useTranslations } from "next-intl";

import type { Valuations } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";
import { useNames } from "@/lib/names";

interface Props {
  items: Valuations["items"];
  disabled: boolean;
  onDelete: (value: Valuations["items"][number]) => void;
}

/** Every value that was typed, the newest day first. */
export function ValueList({ items, disabled, onDelete }: Props) {
  const t = useTranslations("wealth.values");
  const names = useNames();
  const dates = useDates();
  if (items.length === 0) return <p className="card p-8 text-center text-sm text-content-muted">{t("none")}</p>;
  return (
    <ul aria-label={t("typed")} className="card divide-y">
      {items.map((of) => (
        <li key={of.id} className="flex items-center justify-between gap-3 px-4 py-2 text-sm">
          <span className="min-w-0 break-words">
            <span className="font-medium">{of.name}</span>
            <span className="block text-xs text-content-muted">
              {names.kind(of.kind)} · {dates.day(of.day)}
              {of.source ? ` · ${t("from", { source: of.source })}` : ""}
              {of.note ? ` · ${of.note}` : ""}
            </span>
            {of.evidence_sha256 && (
              <span className="block break-all font-mono text-xs text-content-muted">
                {t("shaListed", { hash: of.evidence_sha256 })}
              </span>
            )}
          </span>
          <span className="flex shrink-0 items-center gap-3">
            <span className="tabular-nums">{money(of.value, of.currency)}</span>
            <button
              type="button"
              disabled={disabled}
              onClick={() => onDelete(of)}
              aria-label={t("deleteOf", { name: of.name, day: dates.day(of.day) })}
              className="text-status-error hover:underline"
            >
              {t("delete")}
            </button>
          </span>
        </li>
      ))}
    </ul>
  );
}
