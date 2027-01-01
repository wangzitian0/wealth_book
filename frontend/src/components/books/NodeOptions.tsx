// The nodes of the category tree that a posting can be put on beside the categories: the person's own, each by its
// path, and the upper levels themselves.

import { useTranslations } from "next-intl";

import type { PickNode } from "@/components/PickTree";
import { useNodeName } from "@/components/statements/Frame";
import { type Category, type CategoryNode, useCategoryTree } from "@/lib/api/queries";

/** A choice as one value: the category, and the name of the node where the choice is one. */
export const choiceValue = (category: string, account?: string | null) => (account ? `${category}\n${account}` : category);
export const choiceOf = (value: string) => {
  const [category, account] = value.split("\n");
  return { category: category as Category["code"], account: account ?? null };
};

/** The tree as things to tap: the categories offered and one's own nodes, each under its upper level. A key is what
 * `choiceOf` reads. */
export function useCategoryPicks(offered: Category[]): PickNode[] {
  const nodes = useCategoryTree().data ?? [];
  const nodeName = useNodeName();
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
  return nodes.filter((node) => node.parent === null).flatMap((side) => branch(side.ref));
}

/** Only the nodes that are booked as one of the categories offered. */
export function NodeOptions({ offered }: { offered: Category[] }) {
  const t = useTranslations("transactions");
  const nodes = useCategoryTree().data ?? [];
  const nodeName = useNodeName();
  const byRef = new Map(nodes.map((node) => [node.ref, node]));
  const path = (node: CategoryNode): string => {
    const above = node.kind === "own" && node.parent ? byRef.get(node.parent) : undefined;
    return above ? `${path(above)} › ${nodeName(node)}` : nodeName(node);
  };
  const codes = new Set(offered.map((of) => of.code));
  const group = (kind: CategoryNode["kind"], label: string) => {
    const found = nodes.filter((node) => node.kind === kind && node.category && codes.has(node.category));
    return (
      found.length > 0 && (
        <optgroup label={label}>
          {found.map((node) => (
            <option key={node.ref} value={choiceValue(node.category!, node.account)}>
              {path(node)}
            </option>
          ))}
        </optgroup>
      )
    );
  };
  return (
    <>
      {group("own", t("forms.ownNodes"))}
      {group("upper", t("forms.upperNodes"))}
    </>
  );
}
