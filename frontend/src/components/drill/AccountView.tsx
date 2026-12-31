"use client";

// One account of the balance sheet: its balance, step by step from what a statement prints to the transactions.

import { useTranslations } from "next-intl";
import { Suspense } from "react";

import { Head, Row, Total } from "@/components/drill/parts";
import { useDirect } from "@/components/trail/column";
import { useSpan } from "@/components/statements/Frame";
import { ErrorAlert, Loading } from "@/components/ui";
import { useAccountStatement } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, signed } from "@/lib/format";
import { useNames } from "@/lib/names";

function Account({ id }: { id: string }) {
  const t = useTranslations("statements.drill");
  const { span, view, ready, error } = useSpan(`/balance-sheet/${id}`);
  const found = useAccountStatement(id, span.start, span.end, view.currency, ready);
  const { day } = useDates();
  const { account } = useNames();
  const of = found.data;
  const failed = error ?? found.error;
  const [only, ...more] = of?.steps ?? [];
  useDirect(more.length === 0 && Number(only?.amount) === Number(of?.total) ? only?.transaction_id : undefined);
  if (failed) return <ErrorAlert message={failed.message} />;
  if (!of) return <Loading label={t("loading")} />;
  const name = account(of.name);
  const written = of.parts.filter((each) => each.written_as.length > 0);
  return (
    <div className="space-y-4">
      <Head title={name} said={[of.institution, of.number_ending].filter((each) => each && !name.includes(each)).join(" ")} />
      <Total about={name} label={t("balance", { day: day(of.end_date) })} total={of.total} currency={of.currency} count={of.steps.length} start={of.start_date} end={of.end_date} />
      <ul aria-label={t("steps")} className="card divide-y overflow-hidden">
        {of.steps.map((step, at) => (
          <Row
            key={at}
            href={step.transaction_id ? `/transactions/${step.transaction_id}` : step.file_id ? `/files/${step.file_id}` : undefined}
            file={!step.transaction_id}
            title={step.kind === "movement" ? step.memo : t(`step.${step.kind}`)}
            note={day(step.day)}
            value={step.kind === "opening" || step.kind === "carried" ? money(step.amount, of.currency) : signed(step.amount, of.currency)}
            under={step.source_currency === of.currency ? undefined : money(step.native_amount, step.source_currency)}
          />
        ))}
      </ul>
      {(of.parts.length > 1 || written.length > 0) && (
        <section aria-label={t("parts")} className="space-y-1.5">
          <h2 className="px-1 text-[13px] font-semibold text-content-muted">{t("parts")}</h2>
          <ul className="card divide-y overflow-hidden">
            {of.parts.map((part) => (
              <Row
                key={`${part.account_id} ${part.source_currency}`}
                href={part.account_id === of.account_id ? undefined : `/balance-sheet/${part.account_id}?start=${of.start_date}&end=${of.end_date}`}
                title={account(part.name)}
                note={part.written_as.length > 0 ? t("writtenAs", { names: part.written_as.join(t("separator")) }) : undefined}
                value={money(part.amount, of.currency)}
              />
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

export function AccountView({ id }: { id: string }) {
  return (
    <Suspense>
      <Account id={id} />
    </Suspense>
  );
}
