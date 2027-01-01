// What was spent in a period by category, the largest first, each with a bar as long as its share of the largest. A
// category that a person divided counts whole.

import Link from "next/link";
import { useTranslations } from "next-intl";

import { useLineName, useNodeName } from "@/components/statements/Frame";
import type { IncomeStatement } from "@/lib/api/queries";
import { add, bySize, isNegative, isZero, negate, share } from "@/lib/decimal";
import { money } from "@/lib/format";

export function Spending({ report, period, href }: { report: IncomeStatement; period: string; href: string }) {
  const t = useTranslations("home.spending");
  const statements = useTranslations("statements");
  const nodeName = useNodeName();
  const lineName = useLineName();
  const nodes = new Map((report.nodes ?? []).map((node) => [node.key, node]));
  const sums = new Map<string, string>();
  const count = (name: string, amount: string) => sums.set(name, add(sums.get(name) ?? "0", amount));
  for (const line of report.expenses) {
    let node = line.node ? nodes.get(line.node) : undefined;
    // A node of the person's own is a part of the category above it; one right under a level of the standard is one.
    while (node?.kind === "own" && nodes.get(node.parent ?? "")?.kind !== "upper") node = nodes.get(node.parent ?? "");
    // An account of a name of its own right under a level of the standard is a line of its own there.
    count(node && (node.kind !== "upper" || line.own) ? nodeName(node) : lineName(line), line.amount);
  }
  const unexplained = report.unexplained ?? "0";
  if (isNegative(unexplained)) count(statements("unexplained"), negate(unexplained));
  // What came back to a category more than what went there is no spending.
  const rows = [...sums].filter(([, amount]) => !isZero(amount) && !isNegative(amount)).sort((a, b) => bySize(a[1], b[1]));
  return (
    <section aria-label={t("title")} className="card-list">
      <h2 className="flex justify-between gap-3 border-b bg-surface-sect px-3.5 py-2.5 text-sm font-bold">
        <span>{t("title")}</span>
        <Link href={href} className="tap shrink-0 text-xs font-medium text-accent">
          {period} ›
        </Link>
      </h2>
      {rows.length === 0 ? (
        <p className="px-4 py-2.5 text-sm text-content-muted">{t("none")}</p>
      ) : (
        <ul className="divide-y">
          {rows.map(([name, amount]) => (
            <li key={name} className="px-4 py-2.5 text-sm">
              <p className="flex justify-between gap-3">
                <span className="min-w-0 break-words">{name}</span>
                <span className="shrink-0 tabular-nums">{money(amount, report.currency)}</span>
              </p>
              <span
                aria-hidden="true"
                className="mt-1 block h-1.5 min-w-1 rounded-full bg-accent"
                style={{ width: `${share(amount, rows[0][1]) * 100}%` }}
              />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
