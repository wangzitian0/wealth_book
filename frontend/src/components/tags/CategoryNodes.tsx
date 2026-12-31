"use client";

// The category tree: the upper levels of the accounting standard, which are locked. Under those of income and spending
// stand the categories of the books and the person's own nodes. Under those of assets and liabilities stand the
// accounts and the things that are held, as the balance sheet of today puts them.

import { Lock } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { NewAccountSheet } from "@/components/accounts/NewAccountSheet";
import { useLineName, useNodeName } from "@/components/statements/Frame";
import { NameForm } from "@/components/tags/NameForm";
import { ErrorAlert, Loading } from "@/components/ui";
import {
  type BalanceSheet,
  type CategoryNode,
  useAddCategoryNode,
  useBalanceSheet,
  useCategoryTree,
  useRemoveCategoryNode,
  type NewAccount,
} from "@/lib/api/queries";
import { today } from "@/lib/period";

type Line = BalanceSheet["assets"][number];

/** What an account that is opened on a level starts as; the person can say otherwise. What is owed has no one kind. */
const OPENS: Record<string, NewAccount["kind"]> = {
  "assets.cash": "bank",
  "assets.fair_value": "investment",
  "assets.funds": "fund",
  "assets.investment_property": "investment_property",
  "assets.private": "other_asset",
};

/** The account that the ＋ of a level of what is held or owed opens; none on any other node. */
function opens(node: CategoryNode): Pick<NewAccount, "type" | "kind"> | undefined {
  const side = node.ref.split(".")[0];
  if (node.kind !== "upper" || (side !== "assets" && side !== "liabilities")) return undefined;
  return { type: side === "assets" ? "asset" : "liability", kind: OPENS[node.ref] };
}

const keyOf = (line: Line) => `${line.account_id} ${line.name} ${line.source_currency}`;

export function CategoryNodes() {
  const t = useTranslations("transactions");
  const tree = useCategoryTree();
  const sheet = useBalanceSheet(today());
  const add = useAddCategoryNode();
  const remove = useRemoveCategoryNode();
  const nodeName = useNodeName();
  const lineName = useLineName();
  const [adding, setAdding] = useState<string>();
  const [opening, setOpening] = useState<Pick<NewAccount, "type" | "kind"> & { ref: string }>();
  const [opened, setOpened] = useState<string>();
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const failed = tree.error ?? sheet.error ?? add.error ?? remove.error;
  const nodes = tree.data ?? [];
  const lines: Line[] = [...(sheet.data?.assets ?? []), ...(sheet.data?.liabilities ?? [])];
  // A part of an account stands under it.
  const above = (line: Line) => lines.find((each) => each.account_id === line.parent_id && !each.holdings);

  const turn = (ref: string, to = !open.has(ref)) =>
    setOpen((before) => new Set(to ? [...before, ref] : [...before].filter((of) => of !== ref)));

  /** The name of a row, which opens and shuts what is under it. */
  function head(id: string, name: string, depth: number, expands: boolean, locked = false) {
    const words = (
      <>
        <span aria-hidden="true" className="mr-1.5 inline-block w-3 text-content-muted">
          {expands ? (open.has(id) ? "▾" : "▸") : ""}
        </span>
        {name}
        {locked && <Lock aria-hidden="true" className="ml-1.5 inline h-3 w-3 text-content-muted" />}
      </>
    );
    const shape = `min-w-0 flex-1 break-words py-2 text-left ${depth === 0 ? "font-medium" : ""}`;
    return expands ? (
      <button type="button" aria-expanded={open.has(id)} className={shape} onClick={() => turn(id)}>
        {words}
      </button>
    ) : (
      <span className={shape}>{words}</span>
    );
  }

  function member(line: Line, depth: number): React.ReactNode {
    const parts = lines.filter((each) => above(each) === line);
    const id = keyOf(line);
    return (
      <li key={id}>
        <div className="flex items-center gap-2 pr-3 text-sm" style={{ paddingLeft: `${0.75 + depth}rem` }}>
          {head(id, lineName(line), depth, parts.length > 0)}
        </div>
        {open.has(id) && <ul>{parts.map((each) => member(each, depth + 1))}</ul>}
      </li>
    );
  }

  function row(node: CategoryNode, depth: number): React.ReactNode {
    const name = nodeName(node);
    const children = nodes.filter((each) => each.parent === node.ref);
    const members = lines.filter((line) => line.node === node.ref && !above(line));
    const account = opens(node);
    return (
      <li key={node.ref}>
        <div className="flex items-center gap-2 pr-3 text-sm" style={{ paddingLeft: `${0.75 + depth}rem` }}>
          {head(node.ref, name, depth, children.length + members.length > 0, node.kind === "side" || node.kind === "upper")}
          {/* A category of one's own goes where a posting can be booked. */}
          {node.category && (
            <button
              type="button"
              className="btn-secondary py-1 text-xs"
              aria-label={t("tags.addUnder", { name })}
              onClick={() => {
                turn(node.ref, true);
                setAdding(node.ref);
              }}
            >
              ＋
            </button>
          )}
          {account && (
            <button
              type="button"
              className="btn-secondary py-1 text-xs"
              aria-label={t("tags.openUnder", { name })}
              onClick={() => setOpening({ ...account, ref: node.ref })}
            >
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
        {adding === node.ref && (
          <NameForm
            label={t("tags.newCategory")}
            busy={add.isPending}
            onDone={(of) => add.mutate({ parent: node.ref, name: of }, { onSuccess: () => setAdding(undefined) })}
            onClose={() => setAdding(undefined)}
          />
        )}
        {open.has(node.ref) && (
          <ul>
            {children.map((each) => row(each, depth + 1))}
            {members.map((line) => member(line, depth + 1))}
          </ul>
        )}
      </li>
    );
  }

  return (
    <section aria-label={t("tags.categories")} className="card divide-y">
      <div className="px-3 py-2">
        <h2 className="font-medium">{t("tags.categories")}</h2>
        <p className="text-sm text-content-muted">{t("tags.categoriesHelp")}</p>
      </div>
      {failed && <ErrorAlert message={failed.message} />}
      {(!tree.data || !sheet.data) && !failed && <Loading label={t("common.loading")} />}
      {opened && (
        <p role="status" className="px-3 py-2 text-sm">
          {t.rich("tags.opened", {
            name: opened,
            link: (words) => (
              <Link href="/accounts" className="text-accent underline">
                {words}
              </Link>
            ),
          })}
        </p>
      )}
      {opening && (
        <NewAccountSheet
          of={{ type: opening.type, kind: opening.kind }}
          onClose={(made) => {
            setOpening(undefined);
            if (!made) return;
            turn(opening.ref, true); // the new account stands under it
            setOpened(made.name);
          }}
        />
      )}
      <ul className="divide-y">{nodes.filter((node) => node.parent === null).map((node) => row(node, 0))}</ul>
    </section>
  );
}
