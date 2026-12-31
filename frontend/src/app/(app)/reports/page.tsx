"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense, useState } from "react";

import { Behind } from "@/app/(app)/Behind";
import { CurrencyChoice } from "@/components/reports/CurrencyChoice";
import { Holdings } from "@/components/reports/Holdings";
import type { Target } from "@/components/reports/lines";
import { Packages } from "@/components/reports/Packages";
import { PeriodBar, type PeriodChange } from "@/components/reports/PeriodBar";
import { Quality } from "@/components/reports/Quality";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  useCurrencies,
  useFirstDay,
  useFreeze,
  useHoldings,
  usePackage,
  usePackagePreview,
  usePackages,
  usePackageStatus,
  useQuality,
  useSettings,
  useToConfirm,
} from "@/lib/api/queries";
import { readPeriod } from "@/lib/period";

// What is held, how good the data is, and the reports that are frozen. The statements have pages of their own.

const REPORTS = ["holdings", "quality", "packages"] as const;

/** The reports that are of one day, the end of the period. */
const ONE_DAY: readonly string[] = ["holdings", "quality"];
/** A score has no currency: every other report is read in the one that is chosen. */
const NO_CURRENCY: readonly string[] = ["quality"];

interface TabProps {
  start: string;
  end: string;
  /** That the report adds up in; none is the base currency. */
  currency?: string;
  address: (changes: Record<string, string | undefined>) => string;
  onOpen: (target: Target) => void;
}

/** Around one report: what there is to show while it is not there. */
function Frame(props: { loaded: boolean; error: Error | null; stale: boolean; children: React.ReactNode }) {
  const { loaded, error, stale, children } = props;
  const t = useTranslations("statements.reports");
  if (error) return <ErrorAlert message={error.message} />;
  if (!loaded) return <Loading label={t("loading")} />;
  return (
    // The report of the days asked for before is still shown while `stale`.
    <div aria-busy={stale} className={stale ? "opacity-40" : ""}>
      {children}
    </div>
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

function QualityTab({ end }: TabProps) {
  const { data, error, isPlaceholderData } = useQuality(end);
  const open = useToConfirm().data?.length ?? 0;
  return (
    <Frame loaded={data !== undefined} error={error} stale={isPlaceholderData}>
      {data && <Quality report={data} sheet={`/balance-sheet?start=${end}&end=${end}`} open={open} />}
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
  const status = usePackageStatus(start, end, currency);
  const preview = usePackagePreview(previewing, start, end, currency);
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
        onFreeze={() => freeze.mutate({ start_date: start, end_date: end, currency })}
      />
    </div>
  );
}

const TABS = {
  holdings: HoldingsTab,
  quality: QualityTab,
  packages: PackagesTab,
};

function Reports() {
  const router = useRouter();
  const params = useSearchParams();
  const t = useTranslations("statements.reports");
  const [target, setTarget] = useState<Target>();
  const shown = REPORTS.find((key) => key === params.get("report")) ?? "holdings";
  // `All` starts on the first day of the books, which only the server knows.
  const now = new Date();
  const asked = readPeriod(params, now);
  const firstDay = useFirstDay(asked.end, asked.preset === "All");
  const ready = asked.preset !== "All" || !firstDay.isPending;
  const period = readPeriod(params, now, firstDay.data?.first_day);
  const currency = params.get("currency") ?? undefined;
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
    return query ? `/reports?${query}` : "/reports";
  };
  const change = (to: PeriodChange) => router.push(address(to));
  const Tab = TABS[shown];
  return (
    <>
      <div className="space-y-4">
        {/* Paper holds the report alone, not what chooses it. */}
        <div className="space-y-4 print:hidden">
          <PageHeader title={t("title")} description={t("description")} />
          <nav aria-label={t("title")} className="flex flex-wrap gap-1 border-b">
            {REPORTS.map((key) => (
              <Link
                key={key}
                href={address({ report: key })}
                aria-current={shown === key ? "page" : undefined}
                className={`-mb-px inline-flex min-h-11 items-center border-b-2 px-2 text-sm sm:px-3 ${
                  shown === key ? "border-accent font-medium text-accent" : "border-transparent text-content-muted"
                }`}
              >
                {t(`tabs.${key}`)}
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
          </div>
        </div>
        {ready ? (
          <Tab
            start={period.start}
            end={period.end}
            currency={currency}
            address={address}
            onOpen={setTarget}
          />
        ) : (
          <Loading label={t("loading")} />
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
