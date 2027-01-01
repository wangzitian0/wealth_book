// What a movement can be booked as, out of the category tree: the categories, the person's own nodes and the upper levels
// themselves.

import { useTranslations } from "next-intl";

import type { PickNode } from "@/components/PickTree";
import { useNodeName } from "@/components/statements/Frame";
import { type Category, useCategoryTree } from "@/lib/api/queries";
import { useNames } from "@/lib/names";

/** A choice as one value: the category, and the name of the node where the choice is one. */
export const choiceValue = (category: string, account?: string | null) => (account ? `${category}\n${account}` : category);
export const choiceOf = (value: string) => {
  const [category, account] = value.split("\n");
  return { category: category as Category["code"], account: account ?? null };
};

/** What the choice `value` is called, where the tree has it. */
export function nameOfPick(nodes: PickNode[], value: string): string | undefined {
  for (const node of nodes) {
    const found = !node.heading && node.key === value ? node.name : nameOfPick(node.kids ?? [], value);
    if (found) return found;
  }
}

/** The tree as things to tap: the categories offered and one's own nodes, each under its upper level, and after them
 * the categories offered that are neither income nor spending, which stand on no node. A key is what `choiceOf` reads. */
export function useCategoryPicks(offered: Category[]): PickNode[] {
  const t = useTranslations("transactions.audit");
  const nodes = useCategoryTree().data ?? [];
  const nodeName = useNodeName();
  const { category } = useNames();
  const codes = new Set(offered.map((of) => of.code));
  const branch = (parent: string): PickNode[] =>
    nodes
      .filter((node) => node.parent === parent)
      .flatMap((node) => {
        const kids = branch(node.ref);
        const can = node.category !== null && codes.has(node.category);
        if (!can && kids.length === 0) return [];
        const key = can ? choiceValue(node.category!, node.account) : node.ref;
        return [{ key, name: nodeName(node), heading: !can, kids }];
      });
  // The sides say nothing that the direction of the money has not said: the tree starts below them.
  const picks = nodes.filter((node) => node.parent === null).flatMap((side) => branch(side.ref));
  const placed = new Set(nodes.map((node) => node.category));
  const outside = offered.filter((of) => !placed.has(of.code));
  // Until the tree is read, no category has a node, and none is outside it.
  if (nodes.length === 0 || outside.length === 0) return picks;
  const kids = outside.map((of) => ({ key: of.code, name: category(of.code) }));
  return [...picks, { key: "outside", name: t("outside"), heading: true, kids }];
}
