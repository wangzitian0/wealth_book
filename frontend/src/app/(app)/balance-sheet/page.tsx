"use client";

// The balance sheet: what is held and owed at the end of a period, what no record says of it, and why net worth changed.

import { useTranslations } from "next-intl";
import { Suspense, useState } from "react";

import { Behind } from "@/app/(app)/Behind";
import { balanceLine, causes, type Target } from "@/components/reports/lines";
import { NetWorth } from "@/components/reports/NetWorth";
import { PeriodHeader, useLineName, useSpan, Views } from "@/components/statements/Frame";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { type Overview, useNetWorth, useOverview } from "@/lib/api/queries";
import { useAssetWords } from "@/lib/assetClasses";
import { carriedFrom, type Held, missingIn, monthsBetween, useCoverageText } from "@/lib/coverage";
import { useDates } from "@/lib/dates";
import { add, bySize, isZero, negate } from "@/lib/decimal";
import { money, signed } from "@/lib/format";
import { nested } from "@/lib/nested";

type Sheet = Overview["balance_sheet"];
type Line = Sheet["assets"][number];
type Unsaid = NonNullable<Overview["income_statement"]["unexplained_of"]>[number];

interface SideProps {
  title: string;
  lines: Line[];
  total: string;
  sheet: Sheet;
  held: Held[];
  unsaid: Unsaid[];
  onOpen: (target: Target) => void;
}

/** One side of the sheet: the largest first, an account that is part of another one under it. */
function Side({ title, lines, total, sheet, held, unsaid, onOpen }: SideProps) {
  const { currency, as_of_date } = sheet;
  const t = useTranslations("statements");
  const { month } = useDates();
  const { months } = useCoverageText();
  const lineName = useLineName();
  const rows = nested(
    [...lines].sort((a, b) => bySize(a.amount, b.amount)),
    (line) => line.account_id,
    (line) => line.parent_id,
  );
  return (
    <section aria-label={title} className="card">
      <h2 className="flex justify-between gap-3 border-b px-4 py-2.5 text-sm font-semibold">
        <span>{title}</span>
        <span className="tabular-nums">{money(total, currency)}</span>
      </h2>
      <ul className="divide-y">
        {rows.map(([line, depth]) => {
          const carried = carriedFrom(held, line.account_id, line.source_currency, as_of_date);
          const of = unsaid.find((each) => each.account_id === line.account_id && each.source_currency === line.source_currency);
          return (
            <li key={`${line.account_id} ${line.name} ${line.source_currency}`}>
              <button
                type="button"
                className="flex w-full items-start justify-between gap-3 py-2.5 pr-4 text-left text-sm hover:bg-surface-muted"
                style={{ paddingLeft: `${1 + depth}rem` }}
                onClick={() => onOpen({ ...balanceLine(line, as_of_date), name: lineName(line) })}
              >
                <span className="min-w-0 break-words">
                  {lineName(line)}
                  {!line.confirmed && <span className="badge-warning ml-2">{t("toConfirm")}</span>}
                  {carried && <span className="badge-muted ml-2">{t("balanceSheet.carried", { month: month(carried) })}</span>}
                  {line.nature === "in_transit" && (
                    <span className="block text-xs text-content-muted">{t("balanceSheet.onTheWay")}</span>
                  )}
                </span>
                <span className="shrink-0 text-right tabular-nums">
                  {money(line.amount, currency)}
                  {line.source_currency !== currency && (
                    <span className="block text-xs text-content-muted">{money(line.native_amount, line.source_currency)}</span>
                  )}
                </span>
              </button>
              {of && (
                <p className="flex items-start justify-between gap-3 py-1.5 pr-4 text-xs text-content-muted" style={{ paddingLeft: `${2 + depth}rem` }}>
                  <span className="min-w-0">
                    {t("balanceSheet.unsaid", { months: months(of.months, as_of_date.slice(0, 4)) })}
                  </span>
                  <span className="shrink-0 tabular-nums">{signed(of.amount, currency)}</span>
                </p>
              )}
            </li>
          );
        })}
        {rows.length === 0 && <li className="px-4 py-2.5 text-sm text-content-muted">{t("none")}</li>}
      </ul>
    </section>
  );
}

/** What the sheet without the restricted leaves out, by class. */
function LeftOut({ sheet }: { sheet: Sheet }) {
  const rows = sheet.excluded_holdings ?? [];
  const t = useTranslations("statements.leftOut");
  const { assetClass } = useAssetWords();
  if (rows.length === 0) return null;
  return (
    <div role="note" aria-label={t("name")} className="card px-4 py-2 text-sm text-content-muted">
      <p>{t("heading")}</p>
      <ul>
        {rows.map((row) => {
          const name = assetClass(row.asset_class);
          if (row.net_worth === null) return <li key={row.asset_class}>{t("noRate", { name })}</li>;
          const amount = money(row.net_worth, sheet.currency);
          const owed = row.total_liabilities !== null && !isZero(row.total_liabilities);
          return (
            <li key={row.asset_class}>
              {owed
                ? t("net", { name, amount, owed: money(row.total_liabilities!, sheet.currency) })
                : t("amount", { name, amount })}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** Why net worth changed since the day that the period is compared with. */
function Check({ report }: { report: Overview }) {
  const { currency } = report.balance_sheet;
  const { change_parts: parts, change_in_net_assets: change, change_since: since } = report;
  const t = useTranslations("statements");
  const { month } = useDates();
  if (!parts || change === null || change === undefined || !since) return null;
  const rows = (
    [
      ["profit", t("netProfit"), parts.profit],
      ["unexplained", t("check.ofWhichUnexplained"), parts.unexplained],
      ["valuation", t("check.valuation"), parts.valuation],
      ["fx", t("check.fx"), parts.fx],
      ["added", t("check.added"), parts.added],
    ] as const
  ).filter(([key, , value]) => key === "profit" || key === "valuation" || !isZero(value));
  return (
    <section aria-label={t("check.name")} className="card p-4 text-sm">
      <h2 className="flex justify-between gap-3 font-semibold">
        <span>{t("check.since", { month: month(since) })}</span>
        <span className="tabular-nums">{t("check.change", { amount: signed(change, currency) })}</span>
      </h2>
      <dl className="mt-2 space-y-1">
        {rows.map(([key, label, value]) => (
          <div key={key} className={`flex justify-between gap-3 ${key === "unexplained" ? "pl-3 text-content-muted" : ""}`}>
            <dt>{label}</dt>
            <dd className="tabular-nums">{signed(value, currency)}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-2 text-xs text-content-muted">{t("check.formula")}</p>
    </section>
  );
}

function Statement() {
  const { span, view, go, see, held, ready, error } = useSpan("/balance-sheet");
  const report = useOverview(span.start, span.end, view.currency, view.restricted, ready);
  const worth = useNetWorth(span.start, span.end, view.currency, view.restricted, ready);
  const [target, setTarget] = useState<Target>();
  const t = useTranslations("statements");
  const { month } = useDates();
  const { months } = useCoverageText();
  const failed = error ?? report.error;
  const found = report.data;
  const sheet = found?.balance_sheet;
  const lacking = missingIn(held, monthsBetween(span.start, span.end));
  const unsaid = found?.income_statement.unexplained_of ?? [];
  return (
    <div className="space-y-4">
      <PageHeader
        title={t("report.balance_sheet")}
        description={sheet ? t("balanceSheet.description", { month: month(sheet.as_of_date) }) : undefined}
      />
      <PeriodHeader span={span} go={go} held={held} />
      {failed && <ErrorAlert message={failed.message} />}
      {!found || !sheet ? (
        !failed && <Loading label={t("loading")} />
      ) : (
        <div className={`space-y-4 ${report.isPlaceholderData ? "opacity-40" : ""}`}>
          {lacking.length > 0 && (
            <p className="card border-warning/40 px-4 py-2 text-sm">
              {t("lacking", {
                list: lacking
                  .map((of) => t("lackingItem", { name: of.name, months: months(of.months, span.end.slice(0, 4)) }))
                  .join(t("separator")),
              })}
            </p>
          )}
          {sheet.fx_warnings.length > 0 && (
            <p role="alert" className="alert-warning">
              {t("missingRates")}
            </p>
          )}
          <LeftOut sheet={sheet} />
          <Side title={t("totalAssets")} lines={sheet.assets} total={sheet.total_assets} {...{ sheet, held, unsaid }} onOpen={setTarget} />
          {!isZero(sheet.restricted_assets) && (
            <p className="px-1 text-sm text-content-muted">
              {t("restrictedPart", {
                amount: money(sheet.restricted_assets, sheet.currency),
                net: money(sheet.net_assets_without_restricted, sheet.currency),
              })}
            </p>
          )}
          <Side title={t("totalLiabilities")} lines={sheet.liabilities} total={sheet.total_liabilities} {...{ sheet, held, unsaid }} onOpen={setTarget} />
          <section aria-label={t("netWorth")} className="card flex justify-between gap-3 px-4 py-3 font-semibold">
            <span>{t("netWorth")}</span>
            <span className="tabular-nums">{money(sheet.net_assets, sheet.currency)}</span>
          </section>
          {sheet.is_balanced ? (
            <p className="px-1 text-xs text-content-muted">
              {t("balanceSheet.balanced", {
                assets: money(sheet.total_assets, sheet.currency),
                liabilities: money(sheet.total_liabilities, sheet.currency),
                net: money(add(sheet.total_assets, negate(sheet.total_liabilities)), sheet.currency),
              })}
            </p>
          ) : (
            <p className="alert-error">
              {t("balanceSheet.off", { amount: money(sheet.equation_delta, sheet.currency) })}
              <button
                type="button"
                className="ml-2 font-medium underline"
                onClick={() => setTarget(causes(sheet.as_of_date, t("balanceSheet.difference")))}
              >
                {t("whyOff")}
              </button>
            </p>
          )}
          <Check report={found} />
          {worth.data && <NetWorth report={worth.data} />}
          <Views view={view} see={see} restricted />
          <a
            href={`/api/reports/balance-sheet/export?${new URLSearchParams({
              as_of_date: sheet.as_of_date,
              ...(view.currency && { currency: view.currency }),
              ...(!view.restricted && { include_restricted: "false" }),
            })}`}
            download
            className="btn-secondary inline-block text-sm"
          >
            {t("downloadCsv")}
          </a>
        </div>
      )}
      {target && <Behind target={target} onClose={() => setTarget(undefined)} />}
    </div>
  );
}

export default function BalanceSheetPage() {
  return (
    <Suspense>
      <Statement />
    </Suspense>
  );
}
