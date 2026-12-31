// What the audit is narrowed to: a status, and any number of the categories and labels, each tree in its own list.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Sheet } from "@/components/Sheet";
import { useNodeName } from "@/components/statements/Frame";
import { useCategoryTree, useTags } from "@/lib/api/queries";
import { useNames } from "@/lib/names";

export const SHOWN = ["all", "look", "changed", "paired"] as const;

export type Shown = (typeof SHOWN)[number];

/** What the list is asked for, of each thing that can be shown. */
export const STATUS = { look: "to_look", changed: "changed", paired: "paired" } as const;

export interface Option {
  id: string;
  name: string;
  depth: number;
}

export interface Tree {
  id: string;
  name: string;
  options: Option[];
}

/** The trees that a movement can stand in: the categories of income and spending, and each group of labels. */
export function useTrees(): Tree[] {
  const t = useTranslations("transactions");
  const nodes = useCategoryTree().data ?? [];
  const tags = useTags().data ?? [];
  const nodeName = useNodeName();
  const { label } = useNames();
  const under = <Of,>(all: Of[], parent: string | null, keys: (of: Of) => [string, string | null], name: (of: Of) => string) => {
    const walk = (at: string | null, depth: number): Option[] =>
      all
        .filter((of) => keys(of)[1] === at)
        .flatMap((of) => [{ id: keys(of)[0], name: name(of), depth }, ...walk(keys(of)[0], depth + 1)]);
    return walk(parent, 0);
  };
  // What stands under assets and liabilities are accounts, which a movement is on: the list says them on each row.
  const sides = nodes.filter((node) => node.ref === "income" || node.ref === "expense");
  const categories = sides.flatMap((side) => [
    { id: side.ref, name: nodeName(side), depth: 0 },
    ...under(nodes, side.ref, (node) => [node.ref, node.parent], nodeName).map((of) => ({ ...of, depth: of.depth + 1 })),
  ]);
  return [
    { id: "category", name: t("tags.categories"), options: categories },
    ...tags
      .filter((group) => group.parent_id === null)
      .map((group) => ({
        id: group.id,
        name: label(group.name),
        options: under(tags, group.id, (tag) => [tag.id, tag.parent_id], (tag) => label(tag.name)),
      })),
  ];
}

interface Props {
  shown: Shown;
  under: string[];
  onShow: (shown: Shown) => void;
  /** The nodes of the category tree and the labels that stay chosen. */
  onUnder: (node: string[], tags: string[]) => void;
}

/** The two buttons of the filters, and what is chosen of the trees. */
export function AuditFilters({ shown, under, onShow, onUnder: choose }: Props) {
  const t = useTranslations("transactions.audit");
  const trees = useTrees();
  const [open, setOpen] = useState<"status" | "trees">();
  const nodes = new Set(trees[0].options.map((of) => of.id));
  const onUnder = (ids: string[]) =>
    choose(
      ids.filter((id) => nodes.has(id)),
      ids.filter((id) => !nodes.has(id)),
    );
  const chosen = under.flatMap((id) =>
    trees.flatMap((tree) => tree.options.filter((of) => of.id === id).map((of) => ({ ...of, tree: tree.name }))),
  );
  const chip = (on: boolean) =>
    `btn-secondary rounded-full px-3 py-1 text-sm ${on ? "border-accent font-medium text-accent" : ""}`;
  return (
    <>
      <button type="button" className={chip(shown !== "all")} aria-haspopup="dialog" onClick={() => setOpen("status")}>
        {shown === "all" ? t("status") : t(`shown.${shown}`)} ▾
      </button>
      <button type="button" className={chip(under.length > 0)} aria-haspopup="dialog" onClick={() => setOpen("trees")}>
        {t("byLabel")}
      </button>
      {chosen.length > 0 && (
        <ul aria-label={t("chosen")} className="order-last flex w-full flex-wrap gap-1.5">
          {chosen.map((of) => (
            <li key={of.id}>
              <button
                type="button"
                aria-label={t("remove", { name: of.name })}
                className={chip(true)}
                onClick={() => onUnder(under.filter((id) => id !== of.id))}
              >
                {of.tree}: {of.name} ✕
              </button>
            </li>
          ))}
        </ul>
      )}
      {open === "status" && (
        <Sheet title={t("status")} onClose={() => setOpen(undefined)}>
          <ul className="space-y-2">
            {SHOWN.map((key) => (
              <li key={key}>
                <button
                  type="button"
                  aria-pressed={shown === key}
                  className={`${chip(shown === key)} w-full py-2 text-left`}
                  onClick={() => {
                    onShow(key);
                    setOpen(undefined);
                  }}
                >
                  {t(`shown.${key}`)}
                </button>
              </li>
            ))}
          </ul>
        </Sheet>
      )}
      {open === "trees" && (
        <Sheet title={t("byLabel")} onClose={() => setOpen(undefined)}>
          <p className="mb-4 text-sm text-content-muted">{t("byLabelHelp")}</p>
          {trees.map((tree) => (
            <section key={tree.id} aria-label={tree.name} className="mb-4">
              <h3 className="mb-1 text-sm font-semibold">{tree.name}</h3>
              <ul>
                {tree.options.map((of) => (
                  <li key={of.id} style={{ paddingLeft: `${of.depth}rem` }}>
                    <button
                      type="button"
                      aria-pressed={under.includes(of.id)}
                      className={`w-full rounded-md px-2 py-1.5 text-left text-sm ${under.includes(of.id) ? "bg-accent-muted font-medium text-accent" : "hover:bg-surface-muted"}`}
                      onClick={() => onUnder(under.includes(of.id) ? under.filter((id) => id !== of.id) : [...under, of.id])}
                    >
                      {of.name}
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </Sheet>
      )}
    </>
  );
}
