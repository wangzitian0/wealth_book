"use client";

// One group of the card of the balance sheet on Home: its accounts and things, each leading to its own page.

import { useTranslations } from "next-intl";
import { Suspense } from "react";

import { thingPage } from "@/components/assets/asset";
import { Head, Row, Total } from "@/components/drill/parts";
import { useSpan } from "@/components/statements/Frame";
import { ErrorAlert, Loading } from "@/components/ui";
import { useBalanceSheet } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { add, isZero } from "@/lib/decimal";
import { money } from "@/lib/format";
import { groupOf, GROUPS } from "@/lib/groups";
import { useNames } from "@/lib/names";

export type Group = (typeof GROUPS)[number] | "liabilities";

function OfGroup({ group }: { group: Group }) {
  const t = useTranslations("statements.drill");
  const groups = useTranslations("home.group");
  const { span, view, ready, error } = useSpan(`/balance-sheet/group-${group}`);
  const found = useBalanceSheet(span.end, view.currency);
  const { day } = useDates();
  const { account } = useNames();
  const of = found.data;
  const failed = error ?? found.error;
  if (failed) return <ErrorAlert message={failed.message} />;
  if (!ready || !of) return <Loading label={t("loading")} />;
  const held = group === "liabilities" ? of.liabilities : of.assets.filter((line) => groupOf(line) === group);
  const lines = held.filter((line) => !isZero(line.amount));
  const name = groups(group);
  const total = add("0", ...lines.map((line) => line.amount));
  return (
    <div className="space-y-4">
      <Head title={name} said={day(of.as_of_date)} />
      <Total label={t("total", { name })} about={name} total={total} currency={of.currency} count={lines.length} start={span.start} end={span.end} />
      <ul aria-label={t("steps")} className="card divide-y overflow-hidden">
        {lines.map((line) => (
          <Row
            key={`${line.account_id} ${line.source_currency}`}
            href={
              line.kind
                ? thingPage({ kind: line.kind, name: line.name.replace(/ \([^)]*\)$/, "") })
                : `/balance-sheet/${line.account_id}?start=${span.start}&end=${span.end}`
            }
            title={account(line.name)}
            note={line.source_currency === of.currency ? undefined : line.source_currency}
            value={money(line.amount, of.currency)}
          />
        ))}
      </ul>
    </div>
  );
}

export function GroupView({ group }: { group: Group }) {
  return (
    <Suspense>
      <OfGroup group={group} />
    </Suspense>
  );
}
