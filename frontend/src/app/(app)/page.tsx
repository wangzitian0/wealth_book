"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { AdvisorBrief } from "@/components/books/AdvisorBrief";
import { OpenLine } from "@/components/books/OpenLine";
import { BalanceSheet } from "@/components/reports/BalanceSheet";
import { CashFlow } from "@/components/reports/CashFlow";
import { Holdings } from "@/components/reports/Holdings";
import { IncomeStatement } from "@/components/reports/IncomeStatement";
import { LineDrawer } from "@/components/reports/LineDrawer";
import type { Target } from "@/components/reports/lines";
import { Overview } from "@/components/reports/Overview";
import { Packages } from "@/components/reports/Packages";
import { PeriodBar, type PeriodChange } from "@/components/reports/PeriodBar";
import { Quality } from "@/components/reports/Quality";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  useBalanceSheet,
  useBehind,
  useCashFlow,
  useFirstDay,
  useFreeze,
  useHoldings,
  useIncomeStatement,
  useOverview,
  usePackage,
  usePackages,
  useQuality,
  useToConfirm,
} from "@/lib/api/queries";
import { useAskAbout } from "@/lib/ask";
import { day, money } from "@/lib/format";
import { readPeriod, today } from "@/lib/period";

const REPORTS = [
  ["overview", "Overview"],
  ["balance-sheet", "Balance sheet"],
  ["income-statement", "Income statement"],
  ["cash-flow", "Cash flow"],
  ["holdings", "Holdings"],
  ["quality", "Data quality"],
  ["packages", "Packages"],
] as const;

/** The reports that are of one day, the end of the period. */
const ONE_DAY: readonly string[] = ["balance-sheet", "holdings", "quality"];

interface TabProps {
  start: string;
  end: string;
  address: (changes: Record<string, string | undefined>) => string;
  onOpen: (target: Target) => void;
}

/** Around one report: what there is to show while it is not there. */
function Frame(props: { loaded: boolean; error: Error | null; stale: boolean; children: React.ReactNode }) {
  const { loaded, error, stale, children } = props;
  if (error) return <ErrorAlert message={error.message} />;
  if (!loaded) return <Loading label="Loading the report" />;
  return (
    // The report of the days asked for before is still shown while `stale`.
    <div aria-busy={stale} className={stale ? "opacity-40" : ""}>
      {children}
    </div>
  );
}

function OverviewTab({ start, end, address, onOpen }: TabProps) {
  const { data, error, isPlaceholderData } = useOverview(start, end);
  return (
    <Frame loaded={data !== undefined} error={error} stale={isPlaceholderData}>
      {data && <Overview report={data} address={(report) => address({ report })} onOpen={onOpen} />}
    </Frame>
  );
}

function BalanceSheetTab({ end, onOpen }: TabProps) {
  const { data, error, isPlaceholderData } = useBalanceSheet(end);
  return (
    <Frame loaded={data !== undefined} error={error} stale={isPlaceholderData}>
      {data && <BalanceSheet report={data} onOpen={onOpen} />}
    </Frame>
  );
}

function IncomeStatementTab({ start, end, onOpen }: TabProps) {
  const { data, error, isPlaceholderData } = useIncomeStatement(start, end);
  return (
    <Frame loaded={data !== undefined} error={error} stale={isPlaceholderData}>
      {data && <IncomeStatement report={data} onOpen={onOpen} />}
    </Frame>
  );
}

function CashFlowTab({ start, end, onOpen }: TabProps) {
  const { data, error, isPlaceholderData } = useCashFlow(start, end);
  return (
    <Frame loaded={data !== undefined} error={error} stale={isPlaceholderData}>
      {data && <CashFlow report={data} onOpen={onOpen} />}
    </Frame>
  );
}

function HoldingsTab({ end, onOpen }: TabProps) {
  const { data, error, isPlaceholderData } = useHoldings(end);
  return (
    <Frame loaded={data !== undefined} error={error} stale={isPlaceholderData}>
      {data && <Holdings report={data} onOpen={onOpen} />}
    </Frame>
  );
}

function QualityTab({ end, address }: TabProps) {
  const { data, error, isPlaceholderData } = useQuality(end);
  return (
    <Frame loaded={data !== undefined} error={error} stale={isPlaceholderData}>
      {data && <Quality report={data} sheet={address({ report: "balance-sheet" })} />}
    </Frame>
  );
}

function PackagesTab({ start, end, address }: TabProps) {
  const router = useRouter();
  const chosen = useSearchParams().get("package");
  const listed = usePackages();
  const shown = usePackage(chosen);
  const freeze = useFreeze((id) => router.push(address({ package: id })));
  const error = listed.error ?? shown.error ?? freeze.error;
  return (
    <div className="space-y-4">
      {error && <ErrorAlert message={error.message} />}
      <Packages
        start={start}
        end={end}
        packages={listed.data}
        chosen={shown.data}
        freezing={freeze.isPending}
        address={(id) => address({ package: id })}
        onFreeze={() => freeze.mutate({ start_date: start, end_date: end })}
      />
    </div>
  );
}

const TABS = {
  overview: OverviewTab,
  "balance-sheet": BalanceSheetTab,
  "income-statement": IncomeStatementTab,
  "cash-flow": CashFlowTab,
  holdings: HoldingsTab,
  quality: QualityTab,
  packages: PackagesTab,
};

/** The question to the chat about one figure: its name and amount, and the days of the report that shows it. */
function questionOfFigure({ name, query }: Target, amount: string) {
  const days =
    "as_of_date" in query ? `on ${day(query.as_of_date)}` : `from ${day(query.start_date)} to ${day(query.end_date)}`;
  return `What makes up "${name}", ${amount} ${days}?`;
}

function Behind({ target, onClose }: { target: Target; onClose: () => void }) {
  const { data, error } = useBehind(target);
  const ask = useAskAbout();
  const onAsk = () => ask(questionOfFigure(target, money(data!.total, data!.currency)));
  return <LineDrawer name={target.name} data={data} error={error} onClose={onClose} onAsk={onAsk} />;
}

function Reports() {
  const router = useRouter();
  const params = useSearchParams();
  const open = useToConfirm();
  const held = useHoldings(today());
  const ask = useAskAbout();
  const [target, setTarget] = useState<Target>();
  const shown = REPORTS.find(([key]) => key === params.get("report"))?.[0] ?? "overview";
  // `All` starts on the first day of the books, which only the server knows.
  const now = new Date();
  const asked = readPeriod(params, now);
  const firstDay = useFirstDay(asked.end, asked.preset === "All");
  const ready = asked.preset !== "All" || !firstDay.isPending;
  const period = readPeriod(params, now, firstDay.data?.first_day);

  // The report and its period stand in the URL, so that a reload and a link show the same.
  const address = (changes: Record<string, string | undefined>) => {
    const next = new URLSearchParams(params);
    for (const [name, value] of Object.entries(changes)) {
      if (value) next.set(name, value);
      else next.delete(name);
    }
    const query = next.toString();
    return query ? `/?${query}` : "/";
  };
  const change = (to: PeriodChange) => router.push(address(to));
  const Tab = TABS[shown];
  return (
    <>
      <div className="space-y-4">
        <PageHeader title="Reports" description="Every booked file of yours, as one set of books." />
        {/* On Home only: the other reports are tabs beside it. */}
        {shown === "overview" && open.data && <OpenLine points={open.data} />}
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
        <PeriodBar period={period} ready={ready} oneDay={ONE_DAY.includes(shown)} onChange={change} />
        {ready ? (
          <Tab start={period.start} end={period.end} address={address} onOpen={setTarget} />
        ) : (
          <Loading label="Loading the report" />
        )}
        {shown === "overview" && open.data && held.data && (
          <AdvisorBrief points={open.data} held={held.data} onAsk={ask} />
        )}
      </div>
      {/* Outside `space-y`, whose margin would push the panel down from the top of the window. */}
      {target && <Behind target={target} onClose={() => setTarget(undefined)} />}
    </>
  );
}

export default function ReportsPage() {
  return (
    <Suspense>
      <Reports />
    </Suspense>
  );
}
