"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { AdvisorBrief } from "@/components/books/AdvisorBrief";
import { OpenLine } from "@/components/books/OpenLine";
import { BalanceSheet } from "@/components/reports/BalanceSheet";
import { CashFlow } from "@/components/reports/CashFlow";
import { CashFlowChart } from "@/components/reports/CashFlowChart";
import { CurrencyChoice } from "@/components/reports/CurrencyChoice";
import { Holdings } from "@/components/reports/Holdings";
import { IncomeFilter, type IncomeFilters } from "@/components/reports/IncomeFilter";
import { IncomeStatement } from "@/components/reports/IncomeStatement";
import { LineDrawer } from "@/components/reports/LineDrawer";
import { NetWorth } from "@/components/reports/NetWorth";
import type { Target } from "@/components/reports/lines";
import { Overview } from "@/components/reports/Overview";
import { Packages } from "@/components/reports/Packages";
import { PeriodBar, type PeriodChange } from "@/components/reports/PeriodBar";
import { Quality } from "@/components/reports/Quality";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  useBalanceSheet,
  useBehind,
  useBrief,
  useCashFlow,
  useCategories,
  useCurrencies,
  useFiles,
  useFirstDay,
  useFreeze,
  useHoldings,
  useIncomeStatement,
  useNetWorth,
  useOverview,
  usePackage,
  usePackagePreview,
  usePackages,
  usePackageStatus,
  useQuality,
  useSettings,
  useToConfirm,
} from "@/lib/api/queries";
import { useAskAbout } from "@/lib/ask";
import { day, money } from "@/lib/format";
import { readPeriod, today } from "@/lib/period";
import { standardOf, type Standard } from "@/lib/standards";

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
/** A score has no currency: every other report is read in the one that is chosen. */
const NO_CURRENCY: readonly string[] = ["quality"];
/** The reports where what cannot be had is left in or out. */
const WITH_RESTRICTED: readonly string[] = ["overview", "balance-sheet"];
/** The reports that can be downloaded by themselves, as CSV. */
const AS_CSV: readonly string[] = ["balance-sheet", "income-statement", "cash-flow"];

interface TabProps {
  start: string;
  end: string;
  /** That the report adds up in; none is the base currency. */
  currency?: string;
  /** False: without what is restricted or illiquid, and what is owed on it. */
  restricted: boolean;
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

function OverviewTab({ start, end, currency, restricted, address, onOpen }: TabProps) {
  const { data, error, isPlaceholderData } = useOverview(start, end, currency, restricted);
  const history = useNetWorth(start, end, currency, restricted);
  return (
    <div className="space-y-4">
      <Frame loaded={data !== undefined} error={error} stale={isPlaceholderData}>
        {data && <Overview report={data} address={(report) => address({ report })} onOpen={onOpen} />}
      </Frame>
      <Frame loaded={history.data !== undefined} error={history.error} stale={history.isPlaceholderData}>
        {history.data && <NetWorth report={history.data} />}
      </Frame>
    </div>
  );
}

function BalanceSheetTab({ end, currency, restricted, onOpen }: TabProps) {
  const { data, error, isPlaceholderData } = useBalanceSheet(end, currency, restricted);
  return (
    <Frame loaded={data !== undefined} error={error} stale={isPlaceholderData}>
      {data && <BalanceSheet report={data} onOpen={onOpen} />}
    </Frame>
  );
}

/** The filters of the income statement, as the address says them. */
function incomeFilters(params: Pick<URLSearchParams, "get">): IncomeFilters {
  const side = params.get("account_type");
  return {
    account_type: side === "income" || side === "expense" ? side : undefined,
    tags: params.get("tags")?.split(",").filter(Boolean) ?? [],
  };
}

function IncomeStatementTab({ start, end, currency, address, onOpen }: TabProps) {
  const router = useRouter();
  const chosen = incomeFilters(useSearchParams());
  const { data, error, isPlaceholderData } = useIncomeStatement(start, end, currency, chosen);
  const known = useCategories().data;
  const categories = [...new Set([...(data?.categories ?? []), ...chosen.tags])].map((code) => ({
    code,
    label: known?.find((of) => of.code === code)?.label ?? code,
  }));
  const choose = (to: IncomeFilters) =>
    router.push(address({ account_type: to.account_type, tags: to.tags.join(",") }));
  return (
    <div className="space-y-4">
      <IncomeFilter chosen={chosen} categories={categories} onChange={choose} />
      <Frame loaded={data !== undefined} error={error} stale={isPlaceholderData}>
        {data && <IncomeStatement report={data} onOpen={onOpen} />}
      </Frame>
    </div>
  );
}

function CashFlowTab({ start, end, currency, onOpen }: TabProps) {
  const { data, error, isPlaceholderData } = useCashFlow(start, end, currency);
  return (
    <Frame loaded={data !== undefined} error={error} stale={isPlaceholderData}>
      {data && (
        <div className="space-y-4">
          <CashFlow report={data} onOpen={onOpen} />
          <CashFlowChart report={data} />
        </div>
      )}
    </Frame>
  );
}

function HoldingsTab({ end, currency, onOpen }: TabProps) {
  const { data, error, isPlaceholderData } = useHoldings(end, currency);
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

function PackagesTab({ start, end, currency, address }: TabProps) {
  const router = useRouter();
  // `package` names a frozen one, or the preview of the period.
  const chosen = useSearchParams().get("package");
  const previewing = chosen === "preview";
  const listed = usePackages();
  const shown = usePackage(previewing ? null : chosen);
  const freeze = useFreeze((id) => router.push(address({ package: id })));
  const settings = useSettings();
  const [picked, setPicked] = useState<Standard>();
  // None picked: the one of the settings.
  const standard = picked ?? standardOf(settings.data?.reporting_standard);
  const status = usePackageStatus(start, end, currency, picked);
  const preview = usePackagePreview(previewing, start, end, currency, picked);
  const error = listed.error ?? shown.error ?? freeze.error ?? status.error ?? preview.error;
  return (
    <div className="space-y-4">
      {error && <ErrorAlert message={error.message} />}
      <Packages
        start={start}
        end={end}
        packages={listed.data}
        chosen={shown.data}
        previewing={previewing}
        preview={preview.data}
        previewAddress={address({ package: "preview" })}
        freezing={freeze.isPending}
        status={status.data}
        address={(id) => address({ package: id })}
        standard={standard}
        onStandard={setPicked}
        onFreeze={() => freeze.mutate({ start_date: start, end_date: end, currency, reporting_standard: picked })}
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

/** The address of one report as CSV, of the days and in the currency that are shown, filtered as it is shown. */
function csvOf(report: string, { start, end }: { start: string; end: string }, params: URLSearchParams) {
  const days: Record<string, string> = ONE_DAY.includes(report) ? { as_of_date: end } : { start_date: start, end_date: end };
  const asked = new URLSearchParams(days);
  const currency = params.get("currency");
  if (currency) asked.set("currency", currency);
  if (report === "balance-sheet" && params.get("include_restricted") === "false") asked.set("include_restricted", "false");
  if (report === "income-statement") {
    const { account_type, tags } = incomeFilters(params);
    if (account_type) asked.set("account_type", account_type);
    for (const tag of tags) asked.append("tags", tag);
  }
  return `/api/reports/${report}/export?${asked}`;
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
  const files = useFiles().data;
  const brief = useBrief(today());
  const ask = useAskAbout();
  const [target, setTarget] = useState<Target>();
  const shown = REPORTS.find(([key]) => key === params.get("report"))?.[0] ?? "overview";
  // `All` starts on the first day of the books, which only the server knows.
  const now = new Date();
  const asked = readPeriod(params, now);
  const firstDay = useFirstDay(asked.end, asked.preset === "All");
  const ready = asked.preset !== "All" || !firstDay.isPending;
  const period = readPeriod(params, now, firstDay.data?.first_day);
  const currency = params.get("currency") ?? undefined;
  const restricted = params.get("include_restricted") !== "false";
  const base = useSettings().data?.base_currency;
  const currencies = useCurrencies().data;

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
        {/* Paper holds the report alone, not what chooses it. */}
        <div className="space-y-4 print:hidden">
          <PageHeader title="Reports" description="Every booked file of yours, as one set of books." />
          {/* On Home only: the other reports are tabs beside it. */}
          {shown === "overview" && open.data && <OpenLine points={open.data} files={files} />}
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
          <div className="flex flex-wrap items-center gap-3">
            {!NO_CURRENCY.includes(shown) && base && currencies && (
              <CurrencyChoice
                base={base}
                chosen={currency}
                currencies={currencies}
                onChoose={(to) => router.push(address({ currency: to }))}
              />
            )}
            {WITH_RESTRICTED.includes(shown) && (
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={restricted}
                  onChange={(event) => router.push(address({ include_restricted: event.target.checked ? undefined : "false" }))}
                />
                Include restricted holdings
              </label>
            )}
            {ready && AS_CSV.includes(shown) && (
              <a href={csvOf(shown, period, params)} download className="btn-secondary">
                Download CSV
              </a>
            )}
          </div>
        </div>
        {ready ? (
          <Tab
            start={period.start}
            end={period.end}
            currency={currency}
            restricted={restricted}
            address={address}
            onOpen={setTarget}
          />
        ) : (
          <Loading label="Loading the report" />
        )}
        {shown === "overview" && brief && (
          <div className="print:hidden">
            <AdvisorBrief books={brief} onAsk={ask} />
          </div>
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
