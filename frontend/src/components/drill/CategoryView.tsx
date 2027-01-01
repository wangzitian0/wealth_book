"use client";

// One category of the income statement: every transaction of it, and what no record says.

import { useTranslations } from "next-intl";
import { Suspense } from "react";

import { Head, Row, Total } from "@/components/drill/parts";
import { useDirect } from "@/components/trail/column";
import { useSpan } from "@/components/statements/Frame";
import { ErrorAlert, Loading } from "@/components/ui";
import { useCategoryStatement, useIncomeStatement } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";
import { useNames } from "@/lib/names";

import { useNodeName } from "../statements/Frame";
import { useCoverageText } from "@/lib/coverage";
import { useMemoWords } from "@/lib/server-words";

function OfCategory({ category }: { category: string }) {
  const words = useMemoWords();
  const t = useTranslations("statements.drill");
  const { span, view, ready, error } = useSpan(`/income-statement/${category}`);
  const found = useCategoryStatement(category, span.start, span.end, view.currency, ready);
  const report = useIncomeStatement(span.start, span.end, view.currency);
  const { day } = useDates();
  const names = useNames();
  const nodeName = useNodeName();
  const { months } = useCoverageText();
  const of = found.data;
  const failed = error ?? found.error;
  const alone = of?.items.length === 1 && of.unexplained.length === 0 ? of.items[0] : undefined;
  useDirect(Number(alone?.amount) === Number(of?.total) ? alone?.transaction_id : undefined);
  if (failed) return <ErrorAlert message={failed.message} />;
  if (!of || !report.data) return <Loading label={t("loading")} />;
  const node = (report.data.nodes ?? []).find((each) => each.key === category);
  const name = category.startsWith("unexplained")
    ? t(category === "unexplained" ? "step.unexplained" : "step.statement_gap")
    : node
      ? nodeName(node)
      : names.category(category);
  return (
    <div className="space-y-4">
      <Head title={name} said={span.label} />
      <Total label={t("total", { name })} about={name} total={of.total} currency={of.currency} count={of.items.length + of.unexplained.length} start={span.start} end={span.end} />
      <ul aria-label={t("steps")} className="card divide-y overflow-hidden">
        {of.items.map((item, at) => (
          <Row
            key={at}
            href={item.transaction_id ? `/transactions/${item.transaction_id}` : undefined}
            title={words(item.memo)}
            note={day(item.day)}
            value={money(item.amount, of.currency)}
            under={item.source_currency === of.currency ? undefined : money(item.native_amount, item.source_currency)}
          />
        ))}
        {of.unexplained.map((each) => (
          <Row
            key={`${each.account_id} ${each.source_currency}`}
            href="/coverage"
            title={names.account(each.name)}
            note={months(each.months, span.end.slice(0, 4))}
            value={money(each.amount, of.currency)}
          />
        ))}
      </ul>
    </div>
  );
}

export function CategoryView({ category }: { category: string }) {
  return (
    <Suspense>
      <OfCategory category={category} />
    </Suspense>
  );
}
