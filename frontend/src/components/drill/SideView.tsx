"use client";

// One side of the income statement as a page: every line of it, largest first, each leading to its category.

import { useTranslations } from "next-intl";
import { Suspense } from "react";

import { Head, Row, Total } from "@/components/drill/parts";
import { useSpan } from "@/components/statements/Frame";
import { useItemsOf } from "@/components/statements/items";
import { ErrorAlert, Loading } from "@/components/ui";
import { useOverview } from "@/lib/api/queries";
import { add, bySize, isNegative, isZero, negate } from "@/lib/decimal";
import { money } from "@/lib/format";

function OfSide({ side }: { side: "income" | "expenses" }) {
  const t = useTranslations("statements.drill");
  const statements = useTranslations("statements");
  const { span, view, ready, error } = useSpan(`/income-statement/side-${side}`);
  const report = useOverview(span.start, span.end, view.currency, true, ready);
  const of = report.data?.income_statement;
  const itemsOf = useItemsOf(of);
  const failed = error ?? report.error;
  if (failed) return <ErrorAlert message={failed.message} />;
  if (!of) return <Loading label={t("loading")} />;
  const items = itemsOf(side);
  const above = new Set(items.map((item) => item.parent));
  const leaves = items
    .filter((item) => !above.has(item.id) && !isZero(item.amount))
    .sort((a, b) => bySize(a.amount, b.amount));
  const unexplained = of.unexplained ?? "0";
  const total =
    side === "income"
      ? add(of.total_income, isNegative(unexplained) ? "0" : unexplained)
      : add(of.total_expenses, isNegative(unexplained) ? negate(unexplained) : "0");
  const name = statements(side === "income" ? "totalIncome" : "totalSpending");
  return (
    <div className="space-y-4">
      <Head title={name} said={span.label} />
      <Total label={name} total={total} currency={of.currency} count={leaves.length} start={span.start} end={span.end} />
      <ul aria-label={t("steps")} className="card divide-y overflow-hidden">
        {leaves.map((item) => (
          <Row key={item.id} href={item.href} title={<>{item.name}{item.marks}</>} note={item.note} value={money(item.amount, of.currency)} />
        ))}
      </ul>
    </div>
  );
}

export function SideView({ side }: { side: "income" | "expenses" }) {
  return (
    <Suspense>
      <OfSide side={side} />
    </Suspense>
  );
}
