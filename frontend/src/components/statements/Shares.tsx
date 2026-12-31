// The lines of one side of the income statement as a tree under its fixed headings. A heading is opened when it is at
// least half of its side, or the only one. Below, a part that is at least half is opened, unless its largest part would
// be under a tenth of the whole, and parts under a twentieth stand together.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { add, bySize, share } from "@/lib/decimal";
import { money } from "@/lib/format";

export interface Part {
  id: string;
  parent: string | null;
  name: string;
  amount: string;
  note?: string;
  badge?: string;
  /** Never put among the small parts that stand together: it asks for something. */
  kept?: boolean;
  /** Of a heading: its place among the headings. It stands by itself, in this order. */
  rank?: number;
  onOpen?: () => void;
}

export function Shares({ title, parts, total, currency }: { title: string; parts: Part[]; total: string; currency: string }) {
  const [turned, setTurned] = useState<Set<string>>(new Set()); // what a person opened or closed
  const t = useTranslations("statements");
  const turn = (key: string) =>
    setTurned((all) => {
      const next = new Set(all);
      return next.delete(key) ? next : next.add(key);
    });
  const there = new Set(parts.map((of) => of.id));
  const under = (id: string | null) =>
    parts.filter((of) => (of.parent !== null && there.has(of.parent) ? of.parent : null) === id);
  const sum = (of: Part): string => add(of.amount, ...under(of.id).map(sum));

  function row(key: string, of: Part, depth: number): React.ReactNode {
    const children = under(of.id);
    const amount = sum(of);
    const large =
      of.rank === undefined
        ? share(amount, total) >= 0.5 && children.some((each) => share(sum(each), total) >= 0.1)
        : share(amount, total) >= 0.5 || parts.filter((each) => each.rank !== undefined).length === 1;
    const open = turned.has(key) !== (children.length > 0 && large);
    return (
      <li key={key}>
        <button
          type="button"
          aria-expanded={children.length > 0 ? open : undefined}
          className="flex w-full items-start justify-between gap-3 py-2.5 pr-4 text-left text-sm hover:bg-surface-muted"
          style={{ paddingLeft: `${1 + depth}rem` }}
          onClick={() => (children.length > 0 ? turn(key) : of.onOpen?.())}
        >
          <span className="min-w-0 break-words">
            {children.length > 0 && (
              <span aria-hidden="true" className="mr-1.5 inline-block w-3 text-content-muted">
                {open ? "▾" : "▸"}
              </span>
            )}
            {of.name}
            {of.badge && <span className="badge-warning ml-2">{of.badge}</span>}
            {of.note && <span className="block text-xs text-content-muted">{of.note}</span>}
          </span>
          <span className="shrink-0 tabular-nums">{money(amount, currency)}</span>
        </button>
        {open && children.length > 0 && (
          <ul>
            {level(of.id, depth + 1)}
            {bySize(of.amount, "0") !== 0 && row(`${key} own`, { ...of, id: `${of.id} own`, name: t("notBrokenDown") }, depth + 1)}
          </ul>
        )}
      </li>
    );
  }

  function level(id: string | null, depth: number): React.ReactNode {
    const beside = [...under(id)].sort(
      (a, b) => (a.rank ?? 9) - (b.rank ?? 9) || Number(a.kept) - Number(b.kept) || bySize(sum(a), sum(b)),
    );
    const small = beside.filter((of) => !of.kept && of.rank === undefined && share(sum(of), total) < 0.05);
    const merged = small.length > 1 ? small : [];
    const key = `${id} other`;
    return (
      <>
        {beside.filter((of) => !merged.includes(of)).map((of) => row(of.id, of, depth))}
        {merged.length > 0 && (
          <li key={key}>
            <button
              type="button"
              aria-expanded={turned.has(key)}
              className="flex w-full items-baseline justify-between gap-3 py-2.5 pr-4 text-left text-sm hover:bg-surface-muted"
              style={{ paddingLeft: `${1 + depth}rem` }}
              onClick={() => turn(key)}
            >
              <span>
                <span aria-hidden="true" className="mr-1.5 inline-block w-3 text-content-muted">
                  {turned.has(key) ? "▾" : "▸"}
                </span>
                {t("others", { count: merged.length })}
              </span>
              <span className="tabular-nums">{money(add(...merged.map(sum)), currency)}</span>
            </button>
            {turned.has(key) && <ul>{merged.map((of) => row(of.id, of, depth + 1))}</ul>}
          </li>
        )}
      </>
    );
  }

  return (
    <section aria-label={title} className="card">
      <h2 className="flex justify-between gap-3 border-b px-4 py-2.5 text-sm font-semibold">
        <span>{title}</span>
        <span className="tabular-nums">{money(total, currency)}</span>
      </h2>
      <ul className="divide-y">{parts.length === 0 ? <li className="px-4 py-2.5 text-sm text-content-muted">{t("none")}</li> : level(null, 0)}</ul>
    </section>
  );
}
