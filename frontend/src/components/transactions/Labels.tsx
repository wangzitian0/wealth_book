// The labels of one transaction: one button for each group, which opens the labels of that group.

import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";

import { Sheet } from "@/components/Sheet";
import { placed } from "@/components/tags/tree";
import type { ChangeSaid, Filed, Tag } from "@/lib/api/queries";
import { useNames } from "@/lib/names";

interface Props {
  tags: Tag[];
  filed: Filed[];
  busy: boolean;
  onSay: (said: ChangeSaid) => Promise<boolean>;
}

export function Labels({ tags, filed, busy, onSay }: Props) {
  const t = useTranslations("transactions");
  const words = useTranslations("words");
  const format = useFormatter();
  const { label } = useNames();
  const [open, setOpen] = useState<string | null>(null);
  const names = new Map(tags.map((tag) => [tag.id, label(tag.name)]));
  const of = filed.find((each) => each.group_id === open);

  async function choose(said: { tag_id?: string | null; reset?: boolean }) {
    if (open && (await onSay({ aspect: "tag", group_id: open, reset: false, ...said }))) setOpen(null);
  }

  return (
    <section aria-label={t("labels.title")} className="flex flex-wrap gap-2">
      {filed.map((each) => (
        <button key={each.group_id} type="button" className="btn-secondary py-1 text-sm" onClick={() => setOpen(each.group_id)}>
          {t.rich("labels.group", {
            group: names.get(each.group_id) ?? "",
            value:
              format.list(
                each.tag_ids.map((id) => names.get(id) ?? ""),
                { type: "conjunction", style: "narrow" },
              ) || words("label.none"),
            muted: (chunks) => <span className="text-content-muted">{chunks}</span>,
          })}
          {each.by === "model" && <span className="ml-1 text-xs text-content-muted">{t("labels.model")}</span>}
        </button>
      ))}
      {open && of && (
        <Sheet title={names.get(open) ?? ""} onClose={() => setOpen(null)}>
          <ul className="card divide-y">
            {placed(tags, open).map(({ tag, depth }) => (
              <li key={tag.id}>
                <button
                  type="button"
                  disabled={busy}
                  aria-pressed={of.tag_ids.includes(tag.id)}
                  className="flex w-full justify-between gap-3 px-3 py-2 text-left text-sm"
                  style={{ paddingLeft: `${0.75 + depth}rem` }}
                  onClick={() => void choose({ tag_id: tag.id })}
                >
                  <span>{label(tag.name)}</span>
                  {of.tag_ids.includes(tag.id) && <span aria-hidden="true">✓</span>}
                </button>
              </li>
            ))}
          </ul>
          <div className="mt-3 flex gap-2">
            <button type="button" disabled={busy} className="btn-secondary py-1 text-sm" onClick={() => void choose({ tag_id: null })}>
              {t("labels.clear")}
            </button>
            {of.by === "person" && (
              <button type="button" disabled={busy} className="btn-secondary py-1 text-sm" onClick={() => void choose({ reset: true })}>
                {t("labels.reset")}
              </button>
            )}
          </div>
        </Sheet>
      )}
    </section>
  );
}
