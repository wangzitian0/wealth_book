"use client";

// 现金流量表: what money was paid for and received for, by the labels of one group, on the day that it moved.

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { LabelTree } from "@/components/reports/LabelTree";
import { PeriodHeader } from "@/components/statements/Frame";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { type CashFlow, useCashFlow, useCashFlowEntries, useCoverage, useTags, useTransactions } from "@/lib/api/queries";
import { money, signed } from "@/lib/format";
import { today } from "@/lib/period";
import { readSpan } from "@/lib/span";
import { chineseDay, chineseMonth } from "@/lib/words";

/** Why the figures are not proven, and what is left out of them. */
function warnings(report: CashFlow): string[] {
  const why = report.proof_reasons.map((reason) => {
    if (reason === "missing_fx_rate") return "缺汇率，下面的合计不完整。";
    const late = report.late_accounts.join("、");
    return `${late} 的第一个余额在这段时间开始之后，之前的现金不知道。补一份更早的账单，或把时间往后选。`;
  });
  const out = report.unconverted_cash.map(
    (of) =>
      `${of.currency} 现金没有汇率，不在合计里：期初 ${money(of.beginning_cash, of.currency)}，期末 ${money(of.ending_cash, of.currency)}。`,
  );
  const gaps = report.cash_bridge.opening_gap_months;
  return [
    ...why,
    ...out,
    ...(gaps.length > 0 ? [`没有账单覆盖：${gaps.map(chineseMonth).join("、")}。`] : []),
    ...(report.cash_bridge.reconciles ? [] : [`现金流量表对不上 ${money(report.cash_bridge.discrepancy, report.currency)}。`]),
  ];
}

/** The transactions behind the lines of one label. */
function Movements({ report, lineIds }: { report: CashFlow; lineIds: string[] }) {
  const { data, error, isPending } = useCashFlowEntries(report, lineIds);
  if (error) return <ErrorAlert message={error.message} />;
  if (isPending) return <Loading label="正在读取" />;
  // A payment of a card stands as what it paid: each purchase, on the day that the money moved.
  const rows = data.flatMap((of) =>
    of.paid_for.length === 0
      ? [{ id: of.entry_id, day: of.day, what: of.memo, amount: of.amount, currency: of.currency }]
      : of.paid_for.map((each) => ({
          id: each.transaction_id ?? of.entry_id,
          day: of.day,
          what: each.transaction_id
            ? `还 ${each.memo}（${chineseDay(each.day as string)}的消费）`
            : `${of.memo}：还之前欠下的`,
          amount: each.amount,
          currency: of.currency,
        })),
  );
  return (
    <ul className="divide-y border-t bg-surface-muted/50">
      {rows.map((of, at) => (
        <li key={`${of.id} ${at}`}>
          <Link href={`/transactions/${of.id}`} className="flex items-baseline justify-between gap-3 px-8 py-2 text-xs">
            <span className="min-w-0 break-words">
              {chineseDay(of.day)} {of.what}
            </span>
            <span className="shrink-0 tabular-nums">{signed(of.amount, of.currency)}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function Figures({ report }: { report: CashFlow }) {
  const { currency, summary, cash_bridge: bridge } = report;
  // A part of the change that is nothing has no row.
  const parts = [
    ...report.unexplained_of.map((of) => [`其中未说明 · ${of.name}上的`, of.amount]),
    ["其中汇率影响", bridge.fx_effect],
    ["其中新开账户的期初余额", bridge.opening_stock_adjustment],
  ].filter(([, value]) => Number(value) !== 0);
  const rows: [string, string, boolean][] = [
    ["期初现金", summary.beginning_cash, false],
    ["现金变化", summary.net_cash_flow, true],
    ...parts.map(([label, value]): [string, string, boolean] => [label, value, true]),
    ["期末现金", summary.ending_cash, false],
  ];
  return (
    <section aria-label="现金" className="card divide-y">
      {rows.map(([label, value, change]) => (
        <div key={label} className="flex items-baseline justify-between gap-3 px-4 py-2.5 text-sm">
          <span className="min-w-0 break-words">{label}</span>
          <span className="shrink-0 font-medium tabular-nums">
            {change ? signed(value, currency) : money(value, currency)}
          </span>
        </div>
      ))}
    </section>
  );
}

function Statement() {
  const router = useRouter();
  const params = useSearchParams();
  const transactions = useTransactions();
  const held = useCoverage().data?.items ?? [];
  const tags = useTags();
  // The month of the latest movement, where the address asks for no days.
  const span = readSpan(params, transactions.data?.[0]?.day ?? today());
  const groups = (tags.data ?? []).filter((of) => of.parent_id === null);
  const asked = params.get("group");
  const group = groups.find((of) => of.id === asked)?.id;
  const report = useCashFlow(span.start, span.end, undefined, group, transactions.data !== undefined);
  const failed = transactions.error ?? tags.error ?? report.error;

  function go(changes: Record<string, string>) {
    const next = new URLSearchParams(params.toString());
    for (const [key, value] of Object.entries({ start: span.start, end: span.end, ...changes })) next.set(key, value);
    router.replace(`/cash-flow?${next}`, { scroll: false });
  }

  const found = report.data;
  return (
    <div className="space-y-4">
      <PageHeader title="现金流量表" />
      <PeriodHeader span={span} go={(to) => go({ start: to.start, end: to.end })} held={held} />
      {groups.length > 1 && (
        <div role="group" aria-label="标签组" className="flex flex-wrap gap-1.5">
          {groups.map((of) => (
            <button
              key={of.id}
              type="button"
              aria-pressed={(group ?? groups[0].id) === of.id}
              className={`btn-secondary rounded-full px-3 py-1 text-sm ${(group ?? groups[0].id) === of.id ? "border-accent font-medium text-accent" : ""}`}
              onClick={() => go({ group: of.id })}
            >
              {of.name}
            </button>
          ))}
        </div>
      )}
      {failed && <ErrorAlert message={failed.message} />}
      {!found ? (
        !failed && <Loading label="正在读取" />
      ) : (
        <div className={`space-y-4 ${report.isPlaceholderData ? "opacity-40" : ""}`}>
          {warnings(found).map((of) => (
            <p key={of} className="card border-warning/40 px-4 py-2 text-sm">
              {of}
            </p>
          ))}
          {found.by_label.length === 0 ? (
            <p className="card p-6 text-center text-sm text-content-muted">这段时间没有现金进出。</p>
          ) : (
            <section aria-label="按标签" className="space-y-1.5">
              <LabelTree
                labels={found.by_label}
                currency={found.currency}
                madeOf={(tagId) => (
                  <Movements
                    report={found}
                    lineIds={found.lines.filter((of) => of.tag_id === tagId).map((of) => of.line_id)}
                  />
                )}
              />
              <p className="px-1 text-xs text-content-muted">
                按钱真正进出的那天算。刷卡那天不算；还信用卡那天，按还清的消费分到各自的标签。
              </p>
            </section>
          )}
          <Figures report={found} />
          <a
            href={`/api/reports/cash-flow/export?start_date=${span.start}&end_date=${span.end}`}
            download
            className="btn-secondary inline-block text-sm"
          >
            下载 CSV
          </a>
        </div>
      )}
    </div>
  );
}

export default function CashFlowPage() {
  return (
    <Suspense>
      <Statement />
    </Suspense>
  );
}
