"use client";

// What the exchange gain is made of: each balance in another currency, and each exchange against the rate of its day.

import { useTranslations } from "next-intl";
import { Suspense } from "react";

import { Head, Row, Total } from "@/components/drill/parts";
import { useSpan } from "@/components/statements/Frame";
import { ErrorAlert, Loading } from "@/components/ui";
import { useExchangeSources } from "@/lib/api/queries";
import { signed } from "@/lib/format";
import { useNames } from "@/lib/names";

function Exchange() {
  const t = useTranslations("statements.drill");
  const title = useTranslations("statements");
  const { span, view, ready, error } = useSpan("/income-statement/exchange");
  const found = useExchangeSources(span.start, span.end, view.currency, ready);
  const { account } = useNames();
  const of = found.data;
  const failed = error ?? found.error;
  if (failed) return <ErrorAlert message={failed.message} />;
  if (!of) return <Loading label={t("loading")} />;
  const name = title("line.exchange");
  return (
    <div className="space-y-4">
      <Head title={name} said={span.label} />
      <Total label={t("total", { name })} about={name} total={of.total} currency={of.currency} count={of.items.length} start={span.start} end={span.end} />
      {of.items.length > 0 && (
        <ul aria-label={t("steps")} className="card divide-y overflow-hidden">
          {of.items.map((item, at) => (
            <Row
              key={at}
              href={
                item.transaction_id
                  ? `/transactions/${item.transaction_id}`
                  : item.account_id
                    ? `/balance-sheet/${item.account_id}?start=${span.start}&end=${span.end}`
                    : undefined
              }
              title={account(item.name)}
              note={item.source_currency}
              value={signed(item.amount, of.currency)}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

export function ExchangeView() {
  return (
    <Suspense>
      <Exchange />
    </Suspense>
  );
}
