"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { BalanceSheet } from "@/components/reports/BalanceSheet";
import { CashFlow } from "@/components/reports/CashFlow";
import { Holdings } from "@/components/reports/Holdings";
import { IncomeStatement } from "@/components/reports/IncomeStatement";
import { PeriodForm } from "@/components/reports/PeriodForm";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useBalanceSheet, useCashFlow, useHoldings, useIncomeStatement } from "@/lib/api/queries";

const REPORTS = [
  ["balance-sheet", "Balance sheet"],
  ["income-statement", "Income statement"],
  ["cash-flow", "Cash flow"],
  ["holdings", "Holdings"],
] as const;

type Show = (days: { from?: string; to: string }) => void;
interface TabProps {
  from?: string;
  to?: string;
  onShow: Show;
}

/** Around one report: the choice of its days, and what there is to show while it is not there. */
function Frame(props: {
  days?: { from?: string; to: string };
  error: Error | null;
  /** The report of the days asked for before is still shown. */
  stale: boolean;
  onShow: Show;
  children: React.ReactNode;
}) {
  const { days, error, stale, onShow, children } = props;
  return (
    <div className="space-y-4">
      {days && <PeriodForm key={`${days.from} ${days.to}`} {...days} onShow={onShow} />}
      {error ? (
        <ErrorAlert message={error.message} />
      ) : days ? (
        <div aria-busy={stale} className={stale ? "opacity-40" : ""}>
          {children}
        </div>
      ) : (
        <Loading label="Loading the report" />
      )}
    </div>
  );
}

function BalanceSheetTab({ to, onShow }: TabProps) {
  const { data, error, isPlaceholderData } = useBalanceSheet(to);
  return (
    <Frame days={data && { to: data.as_of_date }} error={error} stale={isPlaceholderData} onShow={onShow}>
      {data && <BalanceSheet report={data} />}
    </Frame>
  );
}

function IncomeStatementTab({ from, to, onShow }: TabProps) {
  const { data, error, isPlaceholderData } = useIncomeStatement(from, to);
  return (
    <Frame days={data && { from: data.start_date, to: data.end_date }} error={error} stale={isPlaceholderData} onShow={onShow}>
      {data && <IncomeStatement report={data} />}
    </Frame>
  );
}

function CashFlowTab({ from, to, onShow }: TabProps) {
  const { data, error, isPlaceholderData } = useCashFlow(from, to);
  return (
    <Frame days={data && { from: data.start_date, to: data.end_date }} error={error} stale={isPlaceholderData} onShow={onShow}>
      {data && <CashFlow report={data} />}
    </Frame>
  );
}

function HoldingsTab({ to, onShow }: TabProps) {
  const { data, error, isPlaceholderData } = useHoldings(to);
  return (
    <Frame days={data && { to: data.as_of_date }} error={error} stale={isPlaceholderData} onShow={onShow}>
      {data && <Holdings report={data} />}
    </Frame>
  );
}

const TABS = {
  "balance-sheet": BalanceSheetTab,
  "income-statement": IncomeStatementTab,
  "cash-flow": CashFlowTab,
  holdings: HoldingsTab,
};

function Reports() {
  const router = useRouter();
  const params = useSearchParams();
  const shown = REPORTS.find(([key]) => key === params.get("report"))?.[0] ?? "balance-sheet";
  const from = params.get("from") ?? undefined;
  const to = params.get("to") ?? undefined;
  // The report and its days stand in the URL, so that a reload and a link show the same.
  const address = (changes: Record<string, string | undefined>) => {
    const next = new URLSearchParams(params);
    for (const [name, value] of Object.entries(changes)) if (value) next.set(name, value);
    return `/?${next}`;
  };
  const Tab = TABS[shown];
  return (
    <div className="space-y-4">
      <PageHeader title="Reports" description="Every booked file of yours, as one set of books." />
      <nav aria-label="Reports" className="flex flex-wrap gap-1 border-b">
        {REPORTS.map(([key, label]) => (
          <Link
            key={key}
            href={address({ report: key })}
            aria-current={shown === key ? "page" : undefined}
            className={`-mb-px border-b-2 px-2 py-2 text-sm sm:px-3 ${
              shown === key ? "border-accent font-medium text-accent" : "border-transparent text-content-muted"
            }`}
          >
            {label}
          </Link>
        ))}
      </nav>
      <Tab from={from} to={to} onShow={(days) => router.push(address(days))} />
    </div>
  );
}

export default function ReportsPage() {
  return (
    <Suspense>
      <Reports />
    </Suspense>
  );
}
