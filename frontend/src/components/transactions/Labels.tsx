// The labels of one transaction: one button for each group, which opens the labels of that group.

import { useState } from "react";

import { Sheet } from "@/components/Sheet";
import { placed } from "@/components/tags/tree";
import type { ChangeSaid, Filed, Tag } from "@/lib/api/queries";

interface Props {
  tags: Tag[];
  filed: Filed[];
  busy: boolean;
  onSay: (said: ChangeSaid) => Promise<boolean>;
}

export function Labels({ tags, filed, busy, onSay }: Props) {
  const [open, setOpen] = useState<string | null>(null);
  const names = new Map(tags.map((tag) => [tag.id, tag.name]));
  const of = filed.find((each) => each.group_id === open);

  async function choose(said: { tag_id?: string | null; reset?: boolean }) {
    if (open && (await onSay({ aspect: "tag", group_id: open, reset: false, ...said }))) setOpen(null);
  }

  return (
    <section aria-label="标签" className="flex flex-wrap gap-2">
      {filed.map((each) => (
        <button key={each.group_id} type="button" className="btn-secondary py-1 text-sm" onClick={() => setOpen(each.group_id)}>
          <span className="text-content-muted">{names.get(each.group_id)}：</span>
          {each.tag_ids.map((id) => names.get(id)).join("、") || "未打标"}
          {each.by === "model" && <span className="ml-1 text-xs text-content-muted">模型</span>}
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
                  <span>{tag.name}</span>
                  {of.tag_ids.includes(tag.id) && <span aria-hidden="true">✓</span>}
                </button>
              </li>
            ))}
          </ul>
          <div className="mt-3 flex gap-2">
            <button type="button" disabled={busy} className="btn-secondary py-1 text-sm" onClick={() => void choose({ tag_id: null })}>
              不打标
            </button>
            {of.by === "person" && (
              <button type="button" disabled={busy} className="btn-secondary py-1 text-sm" onClick={() => void choose({ reset: true })}>
                按默认
              </button>
            )}
          </div>
        </Sheet>
      )}
    </section>
  );
}
