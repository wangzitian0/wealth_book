// The labels of one transaction, or of one share of a split: one button for each group, which opens the labels of that
// group. A group that takes several keeps the sheet open, and each tap is one more or one less.

import { ChevronRight } from "lucide-react";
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
  /** Of a split: the share whose labels these are. Without it, they are those of the transaction. */
  share?: { posting: string; name: string };
}

export function Labels({ tags, filed, busy, onSay, share }: Props) {
  const t = useTranslations("transactions");
  const words = useTranslations("words");
  const format = useFormatter();
  const { label } = useNames();
  const [open, setOpen] = useState<string | null>(null);
  const names = new Map(tags.map((tag) => [tag.id, label(tag.name)]));
  const of = filed.find((each) => each.group_id === open);
  const several = Boolean(tags.find((tag) => tag.id === open)?.several);

  async function say(said: { tag_ids?: string[]; reset?: boolean }) {
    if (!open) return false;
    const posting = share?.posting ?? null;
    return onSay({ aspect: "tag", group_id: open, posting, tag_ids: [], reset: false, ...said });
  }

  async function sayAndClose(said: { tag_ids?: string[]; reset?: boolean }) {
    if (await say(said)) setOpen(null);
  }

  function choose(tagId: string) {
    if (!several) return void sayAndClose({ tag_ids: [tagId] });
    const chosen = of?.tag_ids ?? [];
    void say({ tag_ids: chosen.includes(tagId) ? chosen.filter((id) => id !== tagId) : [...chosen, tagId] });
  }

  return (
    <section
      aria-label={share ? t("labels.ofPosting", { name: share.name }) : t("labels.title")}
      // Of the transaction: a row for each group. Of a share of a split: small buttons beside each other.
      className={share ? "flex flex-wrap gap-2" : "divide-y"}
    >
      {filed.map((each) => (
        <button
          key={each.group_id}
          type="button"
          className={share ? "btn-secondary py-0.5 text-xs" : "flex min-h-11 w-full items-center gap-3 px-3.5 py-2 text-left text-sm"}
          onClick={() => setOpen(each.group_id)}
        >
          {/* Inline, so that the name of the button reads "Group: value". */}
          <span className={share ? "" : "min-w-0 grow break-words"}>
            {t.rich("labels.group", {
              group: names.get(each.group_id) ?? "",
              value:
                format.list(
                  each.tag_ids.map((id) => names.get(id) ?? ""),
                  { type: "conjunction", style: "narrow" },
                ) || words("label.none"),
              muted: (chunks) => <span className="text-content-muted">{chunks}</span>,
              colon: (chunks) => <span className={share ? "" : "mr-3 text-[0px]"}>{chunks}</span>,
              strong: (chunks) => <span className={share ? "" : "font-semibold"}>{chunks}</span>,
            })}
          </span>
          {each.by === "model" && <span className="ml-1 text-xs text-content-muted">{t("labels.model")}</span>}
          {!share && <ChevronRight aria-hidden="true" className="h-4 w-4 shrink-0 text-content-faint" />}
        </button>
      ))}
      {open && of && (
        <Sheet title={[names.get(open), share?.name].filter(Boolean).join(" · ")} onClose={() => setOpen(null)}>
          <ul className="card divide-y">
            {placed(tags, open).map(({ tag, depth }) => (
              <li key={tag.id}>
                <button
                  type="button"
                  disabled={busy}
                  aria-pressed={of.tag_ids.includes(tag.id)}
                  className="flex w-full justify-between gap-3 px-3 py-2 text-left text-sm"
                  style={{ paddingLeft: `${0.75 + depth}rem` }}
                  onClick={() => choose(tag.id)}
                >
                  <span>{label(tag.name)}</span>
                  {of.tag_ids.includes(tag.id) && <span aria-hidden="true">✓</span>}
                </button>
              </li>
            ))}
          </ul>
          <div className="mt-3 flex gap-2">
            <button type="button" disabled={busy} className="btn-secondary py-1 text-sm" onClick={() => void sayAndClose({ tag_ids: [] })}>
              {t("labels.clear")}
            </button>
            {of.own && (
              <button type="button" disabled={busy} className="btn-secondary py-1 text-sm" onClick={() => void sayAndClose({ reset: true })}>
                {t("labels.reset")}
              </button>
            )}
          </div>
        </Sheet>
      )}
    </section>
  );
}
