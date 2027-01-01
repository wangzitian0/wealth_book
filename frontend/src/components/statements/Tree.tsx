"use client";

// A statement as a tree that opens in place, and only a leaf leads on. By default the larger amounts are open, to about
// ten rows, and the small ones stand together as other. What asks for something stands by itself. What a person opened
// or closed stays so, in this browser.

import { ChevronDown, ChevronRight } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { type ReactNode, useState } from "react";

import { add, bySize, isZero, share } from "@/lib/decimal";

import { useNextPath } from "../trail/column";

export interface Item {
  id: string;
  parent: string | null;
  name: string;
  /** Its own amount: what is under it counts into it. */
  amount: string;
  /** Said under the name. */
  note?: string;
  /** Said under the amount: what it is in its own currency. */
  native?: string;
  marks?: ReactNode;
  /** Shown under its row, whether it is open or not. */
  after?: ReactNode;
  /** Stands by itself after the others, never among the small ones: it asks for something. */
  alone?: boolean;
  /** An upper level of the accounting standard: it keeps its place in the order given. */
  ranked?: boolean;
  /** The page that a leaf leads to. */
  href?: string;
}

interface Branch extends Item {
  total: string;
  children: Branch[];
}

const ROWS = 10;

/** The mark of a row that opens in place. */
function Fold({ open }: { open: boolean }) {
  const Icon = open ? ChevronDown : ChevronRight;
  return <Icon aria-hidden="true" className="-ml-1 mr-1.5 inline-block h-4 w-4 align-[-3px] text-accent" />;
}

/** The items as branches, each with what counts into it. A branch with money of its own shows it as one of its parts. */
function grow(items: Item[], notBrokenDown: string): Branch[] {
  const there = new Set(items.map((of) => of.id));
  const above = (of: Item) => (of.parent !== null && there.has(of.parent) ? of.parent : null);
  const branch = (of: Item): Branch => {
    const children = items.filter((each) => above(each) === of.id).map(branch);
    const total = add(of.amount, ...children.map((each) => each.total));
    if (children.length === 0) return { ...of, total, children };
    if (!isZero(of.amount)) {
      const own = { ...of, id: `${of.id} own`, name: notBrokenDown, marks: undefined, after: undefined, ranked: false };
      children.push({ ...own, total: of.amount, children: [] });
    }
    return { ...of, total, children, native: undefined, href: undefined };
  };
  return items.filter((of) => above(of) === null).map(branch);
}

const size = (amount: string) => (amount.startsWith("-") ? amount.slice(1) : amount);

/** Those beside one another in the order that they stand in, and those among them that are too small to stand alone.
 * Small is small beside its own neighbours, not beside the whole statement; and what stands by itself because it asks
 * for something keeps no larger line out of sight. */
function beside(branches: Branch[]): { shown: Branch[]; small: Branch[] } {
  const rank = (of: Branch) => (of.ranked ? 0 : of.alone ? 2 : 1);
  const sorted = [...branches].sort((a, b) => rank(a) - rank(b) || (a.ranked ? 0 : bySize(a.total, b.total)));
  const plain = sorted.filter((of) => !of.ranked && !of.alone);
  const among = add("0", ...plain.map((of) => size(of.total)));
  const asking = sorted.filter((of) => of.alone).map((of) => size(of.total));
  const least = asking.sort(bySize).at(-1);
  const found = plain.filter(
    (of) => share(of.total, among) < 0.05 && (least === undefined || bySize(size(of.total), least) > 0),
  );
  const small = found.length > 1 ? found : [];
  return { shown: sorted.filter((of) => !small.includes(of)), small };
}

const rowsOf = (branches: Branch[]) => {
  const { shown, small } = beside(branches);
  return shown.length + (small.length > 0 ? 1 : 0);
};

/** What stands open before a person says: the largest first, while there is room, and what is half of all of it. Below
 * the upper levels, nothing opens whose largest part would be under a tenth of the whole. */
function opened(roots: Branch[], whole: string): Set<string> {
  const open = new Set<string>();
  const waiting = roots.filter((of) => of.children.length > 0);
  let rows = rowsOf(roots);
  while (waiting.length > 0) {
    waiting.sort((a, b) => bySize(a.total, b.total));
    const next = waiting.shift() as Branch;
    if (!next.ranked && !next.children.some((of) => share(of.total, whole) >= 0.1)) continue;
    const more = rowsOf(next.children);
    if (share(next.total, whole) < 0.5 && rows + more > ROWS) continue;
    open.add(next.id);
    rows += more;
    waiting.push(...beside(next.children).shown.filter((of) => of.children.length > 0));
  }
  return open;
}

/** What a person opened and closed in one statement. */
function useTurned(statement: string): [Record<string, boolean>, (id: string, open: boolean) => void] {
  const key = `opened:${statement}`;
  const [turned, setTurned] = useState<Record<string, boolean>>(() => {
    try {
      return JSON.parse(window.localStorage.getItem(key) ?? "{}");
    } catch {
      return {}; // not in a browser, or its storage is shut
    }
  });
  const turn = (id: string, open: boolean) =>
    setTurned((all) => {
      const next = { ...all, [id]: open };
      try {
        window.localStorage.setItem(key, JSON.stringify(next));
      } catch {
        // It stays for this visit only.
      }
      return next;
    });
  return [turned, turn];
}

interface Props {
  /** Under which name what a person opened is kept. */
  statement: string;
  items: Item[];
  format: (amount: string) => string;
}

export function Tree({ statement, items, format }: Props) {
  const t = useTranslations("statements");
  const [turned, turn] = useTurned(statement);
  const next = useNextPath();
  const roots = grow(items, t("notBrokenDown"));
  const whole = add(...roots.map((of) => size(of.total)));
  const byDefault = opened(roots, whole);

  function row(of: Branch, depth: number): ReactNode {
    const branch = of.children.length > 0;
    const expands = branch;
    const open = expands && (turned[of.id] ?? byDefault.has(of.id));
    const leads = !expands && of.href !== undefined;
    const shownBeside = leads && next !== undefined && of.href!.split("?")[0] === next;
    const look = `flex min-h-[46px] w-full items-center justify-between gap-3 py-2 pr-3.5 text-left ${
      shownBeside ? "bg-accent-muted shadow-[inset_3px_0_0_var(--accent)]" : `${depth > 0 ? "bg-surface-sunk" : "font-semibold"} hover:bg-surface-muted`
    }`;
    const inside = (
      <>
          <span className="min-w-0 break-words">
            {expands && <Fold open={open} />}
            {of.name}
            {of.marks}
            {of.note && <span className="block text-xs text-content-muted">{of.note}</span>}
          </span>
          <span className={`shrink-0 text-right font-semibold tabular-nums ${leads ? "relative pr-6" : ""}`}>
            {leads && (
              <ChevronRight aria-hidden="true" className="absolute right-0 top-1/2 h-4 w-4 -translate-y-1/2 text-content-faint" />
            )}
            {format(of.total)}
            {of.native && <span className="block whitespace-pre-line text-xs text-content-muted">{of.native}</span>}
          </span>
      </>
    );
    return (
      <li key={of.id}>
        {leads ? (
          <Link href={of.href!} aria-current={shownBeside ? "true" : undefined} className={look} style={{ paddingLeft: `${1 + depth}rem` }}>
            {inside}
          </Link>
        ) : (
          <button
            type="button"
            aria-expanded={expands ? open : undefined}
            className={look}
            style={{ paddingLeft: `${1 + depth}rem` }}
            onClick={() => expands && turn(of.id, !open)}
          >
            {inside}
          </button>
        )}
        {of.after}
        {open && <ul>{level(of.children, depth + 1, of.id)}</ul>}
      </li>
    );
  }

  function level(branches: Branch[], depth: number, id: string): ReactNode {
    const { shown, small } = beside(branches);
    const key = `${id} other`;
    const open = turned[key] ?? false;
    const alone = shown.filter((of) => of.alone);
    return (
      <>
        {shown.filter((of) => !of.alone).map((of) => row(of, depth))}
        {small.length > 0 && (
          <li key={key}>
            <button
              type="button"
              aria-expanded={open}
              className={`flex min-h-[46px] w-full items-center justify-between gap-3 py-2 pr-3.5 text-left text-content-muted hover:bg-surface-muted ${depth > 0 ? "bg-surface-sunk" : ""}`}
              style={{ paddingLeft: `${1 + depth}rem` }}
              onClick={() => turn(key, !open)}
            >
              <span>
                <Fold open={open} />
                {t("others", { count: small.length })}
              </span>
              <span className="tabular-nums">{format(add(...small.map((of) => of.total)))}</span>
            </button>
            {open && <ul>{small.map((of) => row(of, depth + 1))}</ul>}
          </li>
        )}
        {alone.map((of) => row(of, depth))}
      </>
    );
  }

  return <ul className="divide-y">{level(roots, 0, "top")}</ul>;
}

/** One part of a statement: what it adds up to, and the tree of what it is made of. */
export function Part({ title, total, ...tree }: Props & { title: string; total: string }) {
  const t = useTranslations("statements");
  return (
    <section aria-label={title} className="card overflow-hidden">
      <h2 className="flex min-h-12 items-center justify-between gap-3 border-b bg-surface-sect px-3.5 py-2 font-bold">
        <span>{title}</span>
        <span className="tabular-nums">{tree.format(total)}</span>
      </h2>
      {tree.items.length > 0 ? <Tree {...tree} /> : <p className="px-4 py-2.5 text-sm text-content-muted">{t("none")}</p>}
    </section>
  );
}
