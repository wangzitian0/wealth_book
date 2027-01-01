"use client";

// One label of the cash flow statement, seen three ways: the cash that moved, what is dated in the period, and what is
// still owed on a card. The labels under it lead to their own pages.

import { useTranslations } from "next-intl";
import { Suspense, useState } from "react";

import { Head, Row, Total } from "@/components/drill/parts";
import { useDirect } from "@/components/trail/column";
import { useSpan } from "@/components/statements/Frame";
import { ErrorAlert, Loading } from "@/components/ui";
import { useTags, useTagStatement } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, signed } from "@/lib/format";
import { useNames } from "@/lib/names";
import { useMemoWords } from "@/lib/server-words";

const VIEWS = ["paid", "incurred", "owed"] as const;

function OfTag({ id }: { id: string }) {
  const words = useMemoWords();
  const t = useTranslations("statements.drill");
  const { span, view, ready, error } = useSpan(`/cash-flow/${id}`);
  // `none-<group>`: what has no label of a group.
  const untagged = id.startsWith("none-");
  const tagId = untagged ? id.slice("none-".length) : id;
  const found = useTagStatement(tagId, span.start, span.end, view.currency, ready, untagged);
  const group = useTags().data?.find((of) => of.id === tagId);
  const [seen, see] = useState<(typeof VIEWS)[number]>("paid");
  const { day } = useDates();
  const { label } = useNames();
  const of = found.data;
  const failed = error ?? found.error;
  const [only, ...more] = of?.paid.items ?? [];
  const alone = of && more.length === 0 && of.children.length === 0 && of.owed.items.length === 0 && of.incurred.items.length <= 1;
  useDirect(alone && Number(only?.amount) === Number(of.paid.net) ? only?.transaction_id : undefined);
  if (failed) return <ErrorAlert message={failed.message} />;
  if (!of) return <Loading label={t("loading")} />;
  const names = untagged ? [] : of.path.map(label);
  const name = untagged ? label("No label") : (names.at(-1) ?? "");
  const flow = of[seen];
  return (
    <div className="space-y-4">
      <Head title={name} said={untagged ? label(group?.name ?? "") : names.length > 1 ? names.join(" › ") : span.label} />
      <div role="group" aria-label={t("views")} className="seg">
        {VIEWS.map((each) => (
          <button key={each} type="button" aria-pressed={seen === each} onClick={() => see(each)}>
            {t(`view.${each}`)}
          </button>
        ))}
      </div>
      <Total label={t("total", { name })} about={name} total={flow.net} currency={of.currency} count={flow.items.length} start={of.start_date} end={of.end_date} />
      <p className="flex justify-between gap-3 px-1 text-xs text-content-muted">
        <span>{t("in", { amount: money(flow.money_in, of.currency) })}</span>
        <span>{t("out", { amount: money(flow.money_out, of.currency) })}</span>
      </p>
      {seen === "paid" && of.children.length > 0 && (
        <ul aria-label={t("parts")} className="card divide-y overflow-hidden">
          {of.children.map((child) => (
            <Row
              key={child.tag_id}
              href={`/cash-flow/${child.tag_id}?start=${of.start_date}&end=${of.end_date}`}
              title={label(child.name)}
              value={signed(child.net, of.currency)}
            />
          ))}
        </ul>
      )}
      <ul aria-label={t("steps")} className="card divide-y overflow-hidden">
        {flow.items.map((item, at) => (
          <Row
            key={at}
            href={`/transactions/${item.transaction_id}`}
            title={words(item.memo)}
            note={item.paid_on && item.paid_on !== item.day ? t("paidOn", { day: day(item.day), paid: day(item.paid_on) }) : day(item.day)}
            value={signed(item.amount, of.currency)}
          />
        ))}
      </ul>
    </div>
  );
}

export function TagView({ id }: { id: string }) {
  return (
    <Suspense>
      <OfTag id={id} />
    </Suspense>
  );
}
