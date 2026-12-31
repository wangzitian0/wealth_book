"use client";

// The cash flow statement: what money was paid for and received for, by the labels of one group, on the day that it moved.

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense } from "react";

import { Sheet } from "@/components/Sheet";
import { useSpan } from "@/components/statements/Frame";
import { useLevel } from "@/components/statements/Levels";
import { type Item, Tree } from "@/components/statements/Tree";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { type CashBridge, type CashFlow, useCashBridge, useCashFlow, useCashFlowEntries, useTags } from "@/lib/api/queries";
import { useCoverageText } from "@/lib/coverage";
import { useDates } from "@/lib/dates";
import { money, signed } from "@/lib/format";
import { useNames } from "@/lib/names";
import { useWide } from "@/lib/wide";

/** Why the figures are not proven, and what is left out of them. */
function useWarnings() {
  const t = useTranslations("statements");
  const { month } = useDates();
  return (report: CashFlow): string[] => {
    const why = report.proof_reasons.map((reason) => {
      if (reason === "missing_fx_rate") return t("cashFlow.missingRates");
      const late = report.late_accounts;
      return t("cashFlow.late", { count: late.length, accounts: late.join(t("separator")) });
    });
    const out = report.unconverted_cash.map((of) =>
      t("cashFlow.unconverted", {
        currency: of.currency,
        start: money(of.beginning_cash, of.currency),
        end: money(of.ending_cash, of.currency),
      }),
    );
    const { opening_gap_months: gaps, reconciles, discrepancy } = report.cash_bridge;
    return [
      ...why,
      ...out,
      ...(gaps.length > 0 ? [t("cashFlow.gaps", { months: gaps.map(month).join(t("separator")) })] : []),
      ...(reconciles ? [] : [t("cashFlow.off", { amount: money(discrepancy, report.currency) })]),
    ];
  };
}

/** The transactions behind the lines of one label. */
function Movements({ report, lineIds }: { report: CashFlow; lineIds: string[] }) {
  const { data, error, isPending } = useCashFlowEntries(report, lineIds);
  const t = useTranslations("statements");
  const { day } = useDates();
  if (error) return <ErrorAlert message={error.message} />;
  if (isPending) return <Loading label={t("loading")} />;
  // A payment of a card stands as what it paid: each purchase, on the day that the money moved.
  const rows = data.flatMap((of) =>
    of.paid_for.length === 0
      ? [{ id: of.entry_id, day: of.day, what: of.memo, amount: of.amount, currency: of.currency }]
      : of.paid_for.map((each) => ({
          id: each.transaction_id ?? of.entry_id,
          day: of.day,
          what: each.transaction_id
            ? t("cashFlow.repaid", { memo: each.memo, day: day(each.day as string) })
            : t("cashFlow.earlierDebt", { memo: of.memo }),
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
              {day(of.day)} {of.what}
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
  const t = useTranslations("statements.cashFlow");
  const { months } = useCoverageText();
  // A part of the change that is nothing has no row.
  const parts = [
    ...report.unexplained_of.map((of) => {
      const name = t("ofWhichUnexplained", { name: of.name });
      // A total of several months says which they are.
      return [of.months.length > 1 ? `${name} (${months(of.months)})` : name, of.amount];
    }),
    ...(report.statement_difference_of ?? []).map((of) => [t("ofWhichStatement", { name: of.name }), of.amount]),
    [t("ofWhichFx"), bridge.fx_effect],
  ].filter(([, value]) => Number(value) !== 0);
  // The first balances of accounts that start inside the period are no part of the change: they are added beside it.
  const added = Number(bridge.opening_stock_adjustment) !== 0 ? bridge.opening_stock_adjustment : null;
  const rows: [string, string, boolean][] = [
    [t("opening"), summary.beginning_cash, false],
    ...(added ? [[t("newAccounts"), added, true] as [string, string, boolean]] : []),
    [t("change"), summary.net_cash_flow, true],
    ...parts.map(([label, value]): [string, string, boolean] => [label, value, true]),
    [t("closing"), summary.ending_cash, false],
  ];
  return (
    <section aria-label={t("cash")} className="card divide-y">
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

type Label = CashFlow["by_label"][number];

const idOf = (of: Label) => of.tag_id ?? "none";

const linesOf = (report: CashFlow, of: Label) =>
  report.lines.filter((line) => line.tag_id === of.tag_id).map((line) => line.line_id);

/** The labels as a tree: a label with none under it opens to the transactions that make it up, under its row or, with
 * `onChoose`, beside the tree. */
function ByLabel({ report, onChoose, tabs }: { report: CashFlow; onChoose?: (id: string) => void; tabs?: React.ReactNode }) {
  const { label } = useNames();
  const labels = report.by_label;
  const items: Item[] = labels.map((of) => {
    const branch = of.tag_id !== null && labels.some((each) => each.tag_id !== null && each.parent_id === of.tag_id);
    return {
      id: idOf(of),
      parent: of.parent_id,
      name: label(of.name),
      // What is filed under a label that has labels under it, but under none of those, stands as its own part.
      amount: branch ? of.own : of.total,
      ...(onChoose
        ? { onOpen: () => onChoose(idOf(of)) }
        : { under: () => <Movements report={report} lineIds={linesOf(report, of)} /> }),
    };
  });
  return (
    <div className="card overflow-hidden">
      {tabs}
      <Tree statement="cash-flow" items={items} format={(amount) => signed(amount, report.currency)} />
    </div>
  );
}

/** Why the cash moved by another amount than the profit: the server says each step, and they add up. */
function Bridge({ of }: { of: CashBridge }) {
  const t = useTranslations("statements.cashFlow.bridge");
  const rows = [
    [t("profit"), of.operating_profit] as const,
    ...of.steps.map((step) => [t(`step.${step.key}`), step.amount] as const),
  ];
  return (
    <section aria-label={t("title")} className="space-y-1.5">
      <h2 className="text-sm font-semibold">{t("title")}</h2>
      <dl className="card divide-y text-sm">
        {rows.map(([name, amount]) => (
          <div key={name} className="flex justify-between gap-3 px-4 py-2.5">
            <dt>{name}</dt>
            <dd className="shrink-0 tabular-nums">{signed(amount, of.currency)}</dd>
          </div>
        ))}
        <div className="flex justify-between gap-3 px-4 py-2.5 font-semibold">
          <dt>{t("net")}</dt>
          <dd className="shrink-0 tabular-nums">{signed(of.net_cash_flow, of.currency)}</dd>
        </div>
      </dl>
    </section>
  );
}

function Statement() {
  const params = useSearchParams();
  const { span, show, ready, error } = useSpan("/cash-flow");
  const tags = useTags();
  const t = useTranslations("statements");
  const { label } = useNames();
  const warnings = useWarnings();
  // A group that takes several labels of a transaction only filters: it cannot head the statement.
  const groups = (tags.data ?? []).filter((of) => of.parent_id === null && !of.several);
  const asked = params.get("group");
  const group = groups.find((of) => of.id === asked)?.id;
  const report = useCashFlow(span.start, span.end, undefined, group, ready);
  const bridge = useCashBridge(span.start, span.end, undefined, group, ready);
  const failed = error ?? tags.error ?? report.error ?? bridge.error;

  const found = report.data;
  const wide = useWide();
  const [level, setLevel] = useLevel<string>(`${span.start} ${span.end} ${group}`);
  const chosen = found?.by_label.find((of) => idOf(of) === level);
  // The group of labels that heads the statement: tabs at the head of its card, or above what says there is nothing.
  const tabs = groups.length > 1 && (
    <div role="group" aria-label={t("cashFlow.groups")} className="flex gap-1 border-b bg-surface-sect px-2">
      {groups.map((of) => (
        <button
          key={of.id}
          type="button"
          aria-pressed={(group ?? groups[0].id) === of.id}
          className="min-h-11 px-3 text-sm text-content-muted aria-pressed:font-bold aria-pressed:text-content"
          onClick={() => show({ start: span.start, end: span.end, group: of.id })}
        >
          <span aria-hidden="true">{t("cashFlow.by")}</span>
          {label(of.name)}
        </button>
      ))}
    </div>
  );
  return (
    <div className="space-y-4">
      <PageHeader title={t("report.cash_flow")} />
      {failed && <ErrorAlert message={failed.message} />}
      {!found ? (
        !failed && <Loading label={t("loading")} />
      ) : (
        <div className={`space-y-4 ${report.isPlaceholderData ? "opacity-40" : ""}`}>
          {warnings(found).map((of) => (
            <p key={of} className="card border-warning/40 px-4 py-2 text-sm">
              {of}
            </p>
          ))}
          {found.by_label.length === 0 ? (
            <div className="card overflow-hidden">
              {tabs}
              <p className="p-6 text-center text-sm text-content-muted">{t("cashFlow.empty")}</p>
            </div>
          ) : (
            <section aria-label={t("cashFlow.byLabel")} className="space-y-1.5">
              <ByLabel report={found} tabs={tabs} onChoose={wide ? setLevel : undefined} />
              <p className="px-1 text-xs text-content-muted">{t("cashFlow.basis")}</p>
            </section>
          )}
          <Figures report={found} />
          {bridge.data && <Bridge of={bridge.data} />}
          <a
            href={`/api/reports/cash-flow/export?start_date=${span.start}&end_date=${span.end}`}
            download
            className="btn-secondary inline-block text-sm"
          >
            {t("downloadCsv")}
          </a>
        </div>
      )}
      {wide && found && chosen && (
        <Sheet beside title={t("behind.title", { name: label(chosen.name) })} onClose={() => setLevel(undefined)}>
          <Movements report={found} lineIds={linesOf(found, chosen)} />
        </Sheet>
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
