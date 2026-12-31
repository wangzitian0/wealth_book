"use client";

// Money by label: a label opens to those under it, and the last one to what it is made of.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { signed } from "@/lib/format";
import { useNames } from "@/lib/names";

export interface Amount {
  tag_id: string | null;
  parent_id: string | null;
  name: string;
  total: string;
  own: string;
}

/** A label that is at least half of what is beside it stands open. The numbers only order: the text is the server's. */
function large(of: Amount, beside: Amount[]): boolean {
  const all = beside.reduce((sum, each) => sum + Math.abs(Number(each.total)), 0);
  return all > 0 && Math.abs(Number(of.total)) * 2 >= all;
}

interface Props {
  labels: Amount[];
  currency: string;
  /** What one label by itself is made of. */
  madeOf: (tagId: string | null) => React.ReactNode;
}

export function LabelTree({ labels, currency, madeOf }: Props) {
  const [turned, setTurned] = useState<Set<string>>(new Set()); // those that a person opened or closed
  const t = useTranslations("statements");
  const { label } = useNames();
  const turn = (key: string) =>
    setTurned((all) => {
      const next = new Set(all);
      return next.delete(key) ? next : next.add(key);
    });

  function row(key: string, name: string, amount: string, depth: number, open: boolean, under: () => React.ReactNode) {
    return (
      <li key={key}>
        <button
          type="button"
          aria-expanded={open}
          className="flex w-full items-baseline justify-between gap-3 py-2.5 pr-4 text-left text-sm hover:bg-surface-muted"
          style={{ paddingLeft: `${1 + depth}rem` }}
          onClick={() => turn(key)}
        >
          <span className="min-w-0 break-words">
            <span aria-hidden="true" className="mr-1.5 inline-block w-3 text-content-muted">
              {open ? "▾" : "▸"}
            </span>
            {name}
          </span>
          <span className="shrink-0 tabular-nums">{signed(amount, currency)}</span>
        </button>
        {open && under()}
      </li>
    );
  }

  function level(parentId: string | null, depth: number): React.ReactNode {
    const beside = labels.filter((of) => of.parent_id === parentId);
    return beside.map((of) => {
      const key = of.tag_id ?? "none";
      const children = labels.filter((each) => each.tag_id !== null && each.parent_id === of.tag_id);
      const branch = of.tag_id !== null && children.length > 0;
      const open = turned.has(key) !== (branch && large(of, beside));
      return row(key, label(of.name), of.total, depth, open, () =>
        branch ? (
          <ul>
            {level(of.tag_id, depth + 1)}
            {/* What is filed under a label that has labels under it, but under none of those. */}
            {Number(of.own) !== 0 &&
              row(`${key} own`, t("notBrokenDown"), of.own, depth + 1, turned.has(`${key} own`), () => madeOf(of.tag_id))}
          </ul>
        ) : (
          madeOf(of.tag_id)
        ),
      );
    });
  }

  return <ul className="card divide-y overflow-hidden">{level(null, 0)}</ul>;
}
