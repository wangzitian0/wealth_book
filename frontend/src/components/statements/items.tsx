// The lines of one side of the income statement as the items of a tree: for the statement and for the page of a side.

import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";

import { useLineName, useNodeName } from "@/components/statements/Frame";
import type { Item } from "@/components/statements/Tree";
import type { Overview } from "@/lib/api/queries";
import { useCoverageText } from "@/lib/coverage";
import { add, isNegative, isZero, negate } from "@/lib/decimal";

type Report = Overview["income_statement"];
type Line = Report["income"][number];

/** The lines of one side under the nodes of the category tree, with what is unexplained on the side that it falls on. */
export function useItemsOf(report: Report | undefined) {
  const period = useSearchParams().toString();
  const t = useTranslations("statements");
  const todo = useTranslations("home.todo");
  const { months: monthsText } = useCoverageText();
  const lineName = useLineName();
  const nodeName = useNodeName();
  return (side: "income" | "expenses"): Item[] => {
    if (!report) return [];
    const root = side === "income" ? "income" : "expense";
    const nodes = report.nodes ?? [];
    const parentOf = new Map(nodes.map((node) => [node.key, node.parent]));
    const sideOf = (key: string): string => (parentOf.get(key) ? sideOf(parentOf.get(key)!) : key);
    const items = new Map<string, Item>(
      nodes
        .filter((node) => node.key !== root && sideOf(node.key) === root)
        .map((node) => [
          node.key,
          {
            id: node.key,
            parent: node.parent === root ? null : node.parent,
            name: nodeName(node),
            amount: "0",
            ranked: node.kind === "upper",
          },
        ]),
    );
    // What is to confirm is one line, whatever accounts and currencies it is of, and no line where it comes to nothing.
    const lines: Line[] = report[side].filter((line) => line.category !== "TO_CONFIRM");
    const open = report[side].filter((line) => line.category === "TO_CONFIRM");
    const toConfirm = add("0", ...open.map((line) => line.amount));
    if (!isZero(toConfirm))
      items.set("TO_CONFIRM", {
        id: "TO_CONFIRM",
        parent: null,
        name: lineName(open[0]),
        amount: toConfirm,
        alone: true,
        href: `/income-statement/TO_CONFIRM?${period}`,
      });
    const keyOf = (line: Line) => `${line.account_id} ${line.source_currency}`;
    for (const line of lines) {
      const above = lines.find((each) => each.account_id === line.parent_id && each.source_currency === line.source_currency);
      const node = line.node ? items.get(line.node) : undefined;
      const onThis = lines.filter((each) => each.node === line.node);
      const found = {
        amount: line.amount,
        marks: line.confirmed ? undefined : <span className="badge-warning ml-2">{t("toConfirm")}</span>,
        alone: !line.node || !line.confirmed,
        href: `/income-statement/${encodeURIComponent(line.node || line.category || "")}?${period}`,
      };
      // A node with nothing but its own money is the leaf itself.
      if (node && line.own && onThis.length === 1 && !nodes.some((each) => each.parent === line.node)) {
        items.set(node.id, { ...node, ...found, alone: !line.confirmed });
        continue;
      }
      const several = onThis.filter((each) => each.own).length > 1;
      const own = several ? `${t("notBrokenDown")} (${line.source_currency})` : t("notBrokenDown");
      items.set(keyOf(line), {
        ...found,
        id: keyOf(line),
        parent: above ? keyOf(above) : (line.node ?? null),
        name: line.node && line.own ? own : lineName(line),
      });
    }
    const { unexplained } = report;
    if (isZero(unexplained) || isNegative(unexplained) !== (side === "expenses")) return [...items.values()];
    const year = report.end_date.slice(0, 4);
    const of = report.unexplained_of ?? [];
    const months = [...new Set(of.flatMap((each) => each.months))].sort();
    const note = t("incomeStatement.inferred", { months: monthsText(months, year) });
    const onThisSide = (amount: string) => (side === "expenses" ? negate(amount) : amount);
    // A statement would say what it was: a row with nothing under it leads to where one is added.
    const leads = (said: string) => ({ note: `${said} · ${todo("addStatements")} ›`, href: "/files" });
    // Opened, it says which account each part is of; they add up to it.
    const accounts = of.map((each) => ({
      id: `unexplained ${each.account_id} ${each.source_currency}`,
      parent: "unexplained",
      name: each.name,
      amount: onThisSide(each.amount),
      ...leads(monthsText(each.months, year)),
      alone: true,
    }));
    const whole = accounts.length > 0 ? "0" : onThisSide(unexplained);
    const unsaid = {
      id: "unexplained",
      parent: null,
      name: t("unexplained"),
      amount: whole,
      alone: true,
      ...(accounts.length > 0 ? { note } : leads(note)),
    };
    return [...items.values(), unsaid, ...accounts];
  };
}
