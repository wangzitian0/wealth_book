"use client";

// The category tree: the upper levels of the accounting standard and the categories of the books, which stay, and the
// person's own nodes under any of them.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { useNodeName } from "@/components/statements/Frame";
import { NameForm } from "@/components/tags/NameForm";
import { ErrorAlert, Loading } from "@/components/ui";
import { type CategoryNode, useAddCategoryNode, useCategoryTree, useRemoveCategoryNode } from "@/lib/api/queries";

export function CategoryNodes() {
  const t = useTranslations("transactions");
  const tree = useCategoryTree();
  const add = useAddCategoryNode();
  const remove = useRemoveCategoryNode();
  const nodeName = useNodeName();
  const [adding, setAdding] = useState<string>();
  const failed = tree.error ?? add.error ?? remove.error;
  const nodes = tree.data ?? [];

  function under(parent: string | null, depth: number): React.ReactNode {
    return nodes
      .filter((node) => node.parent === parent)
      .map((node) => (
        <div key={node.ref}>
          {row(node, depth)}
          {adding === node.ref && (
            <NameForm
              label={t("tags.newCategory")}
              busy={add.isPending}
              onDone={(name) => add.mutate({ parent: node.ref, name }, { onSuccess: () => setAdding(undefined) })}
              onClose={() => setAdding(undefined)}
            />
          )}
          {under(node.ref, depth + 1)}
        </div>
      ));
  }

  function row(node: CategoryNode, depth: number) {
    const name = nodeName(node);
    return (
      <div className="flex items-center gap-2 px-3 py-1.5 text-sm" style={{ paddingLeft: `${0.75 + depth}rem` }}>
        <span className={`min-w-0 flex-1 break-words ${depth < 2 ? "font-medium" : ""}`}>{name}</span>
        {node.kind !== "side" && (
          <button type="button" className="btn-secondary py-1 text-xs" aria-label={t("tags.addUnder", { name })} onClick={() => setAdding(node.ref)}>
            ＋
          </button>
        )}
        {node.kind === "own" && (
          <button
            type="button"
            disabled={remove.isPending}
            className="btn-secondary py-1 text-xs"
            aria-label={t("tags.deleteNamed", { name })}
            onClick={() => remove.mutate(node.ref)}
          >
            {t("tags.delete")}
          </button>
        )}
      </div>
    );
  }

  return (
    <section aria-label={t("tags.categories")} className="card divide-y">
      <div className="px-3 py-2">
        <h2 className="font-medium">{t("tags.categories")}</h2>
        <p className="text-sm text-content-muted">{t("tags.categoriesHelp")}</p>
      </div>
      {failed && <ErrorAlert message={failed.message} />}
      {!tree.data && !failed && <Loading label={t("common.loading")} />}
      <div className="py-1">{under(null, 0)}</div>
    </section>
  );
}
