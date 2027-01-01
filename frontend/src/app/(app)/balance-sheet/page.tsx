"use client";

// The balance sheet: what is held and owed at the end of a period as a tree of the standard's levels, what no record says
// of it, and why net worth changed.

import { useNames } from "@/lib/names";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { thingPage } from "@/components/assets/asset";
import { useTranslations } from "next-intl";
import { Suspense, useState } from "react";

import { Behind } from "@/app/(app)/Behind";
import { causes, type Target } from "@/components/reports/lines";
import { ToReconcile } from "@/components/portfolio/ToReconcile";
import { Chart } from "@/components/reports/Chart";
import { bucketOf, StatementHead, useBuckets } from "@/components/statements/Head";
import { useLineName, useSpan, Views } from "@/components/statements/Frame";
import { type Item, Part } from "@/components/statements/Tree";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { type Overview, useNetWorth, useOverview, useSeries } from "@/lib/api/queries";
import { useAssetWords } from "@/lib/assetClasses";
import { carriedFrom, type Held, missingIn, monthsBetween, useCoverageText } from "@/lib/coverage";
import { useDates } from "@/lib/dates";
import { add, isZero, negate } from "@/lib/decimal";
import { money, plain, signed } from "@/lib/format";

type Sheet = Overview["balance_sheet"];
type Line = Sheet["assets"][number];
type Unsaid = NonNullable<Overview["income_statement"]["unexplained_of"]>[number];

interface SideProps {
  side: "assets" | "liabilities";
  title: string;
  total: string;
  sheet: Sheet;
  held: Held[];
  unsaid: Unsaid[];
}

/** One side of the sheet under the levels of the category tree, an account that is part of another one under it. */
function Side({ side, title, total, sheet, held, unsaid }: SideProps) {
  const { currency, as_of_date } = sheet;
  const period = useSearchParams().toString();
  const t = useTranslations("statements");
  const { day, month } = useDates();
  const { months } = useCoverageText();
  const lineName = useLineName();
  // A line in another currency: its own amount, and the close of which day prices it.
  const own = (line: Line) => {
    const amount = money(line.native_amount, line.source_currency);
    if (!line.rate || !line.rate_day) return amount;
    return t("balanceSheet.atRate", { amount, rate: plain(line.rate), day: day(line.rate_day) });
  };
  const lines: Line[] = sheet[side];
  const keyOf = (line: Line) => `${line.account_id} ${line.name} ${line.source_currency}`;
  const levels: Item[] = (sheet.nodes ?? [])
    .filter((node) => node.key.startsWith(`${side}.`))
    .map((node) => ({
      id: node.key,
      parent: null,
      name: t(`tree.${node.label}` as Parameters<typeof t>[0]),
      amount: "0",
      ranked: true,
    }));
  const items: Item[] = lines.map((line) => {
    const above = lines.find((each) => each.account_id === line.parent_id && !each.holdings);
    // Carried: no file reaches the day of the sheet, or the last statement of the number leaves the balance out.
    const carried = line.carried_from ?? carriedFrom(held, line.account_id, line.source_currency, as_of_date);
    const of = unsaid.find((each) => each.account_id === line.account_id && each.source_currency === line.source_currency);
    return {
      id: keyOf(line),
      parent: above ? keyOf(above) : (line.node ?? null),
      name: lineName(line),
      amount: line.amount,
      native: line.source_currency === currency ? undefined : own(line),
      note: line.nature === "in_transit" ? t("balanceSheet.onTheWay") : undefined,
      marks: (
        <>
          {!line.confirmed && <span className="badge-warning ml-2">{t("toConfirm")}</span>}
          {line.balance_unknown && <span className="badge-warning ml-2">{t("section.balanceUnknown")}</span>}
          {carried && <span className="badge-muted ml-2">{t("balanceSheet.carried", { month: month(carried) })}</span>}
        </>
      ),
      // What asks for something is never among the small ones.
      alone: !line.confirmed || of !== undefined || line.balance_unknown,
      after: of && (
        <p className="flex items-start justify-between gap-3 py-1.5 pl-8 pr-4 text-xs text-content-muted">
          <span className="min-w-0">{t("balanceSheet.unsaid", { months: months(of.months, as_of_date.slice(0, 4)) })}</span>
          <span className="shrink-0 tabular-nums">{signed(of.amount, currency)}</span>
        </p>
      ),
      href: line.kind
        ? thingPage({ kind: line.kind, name: line.name.replace(/ \([^)]*\)$/, "") })
        : `/balance-sheet/${line.account_id}?${period}`,
    };
  });
  return (
    <Part
      statement="balance-sheet"
      title={title}
      total={total}
      items={[...levels, ...items]}
      format={(amount) => money(amount, currency)}
    />
  );
}

/** The accounts of which nothing says what they hold, and the two ways to say it. */
function Unknown({ sheet }: { sheet: Sheet }) {
  const t = useTranslations("statements.balanceSheet");
  const lineName = useLineName();
  const unknown = [...sheet.assets, ...sheet.liabilities].filter((line) => line.balance_unknown);
  const names = unknown.map(lineName);
  if (names.length === 0) return null;
  const ids = [...new Set(unknown.map((line) => line.account_id))].join(",");
  return (
    <div role="note" className="card space-y-1 px-4 py-2 text-sm">
      <p>{t("unknown", { names: names.join(", ") })}</p>
      <p className="flex gap-4 font-medium text-accent">
        <Link href="/upload" className="hover:underline">
          {t("uploadStatement")}
        </Link>
        <Link href={`/accounts?opening=${ids}`} className="hover:underline">
          {t("typeBalance")}
        </Link>
      </p>
    </div>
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
      ["profit", t("operatingProfit"), parts.profit],
      ["unexplained", t("check.ofWhichUnexplained"), parts.unexplained],
      ["valuation", t("check.valuation"), parts.valuation],
      ["fx", t("check.fx"), parts.fx],
      ["added", t("check.added"), parts.added],
      ["reconcile", t("check.reconcile"), parts.reconcile],
      ["statements", t("check.statementDifference"), parts.statement_difference ?? "0"],
      ["unstated", t("check.unstated"), parts.unstated ?? "0"],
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
  const names = useNames();
  const { span, view, see, held, ready, error } = useSpan("/balance-sheet");
  const report = useOverview(span.start, span.end, view.currency, view.restricted, ready);
  const by = bucketOf(span);
  const worth = useNetWorth(span.start, span.end, view.currency, view.restricted, ready, by);
  // The buckets of the period: net worth has no point for the ones before the books begin.
  const cut = useSeries(span.start, span.end, by, undefined, ready);
  const points = cut.data?.points ?? [];
  const { labels, short } = useBuckets(by, points);
  // A value that a person typed on one of its days makes a balance of a bucket more than one carried over.
  const hollow = points.map((each) => each.no_statement && !each.typed_value);
  const at = new Map(worth.data?.points.map((each) => [each.as_of_date, each]));
  const valuesOf = (name: "total_assets" | "total_liabilities" | "net_assets") =>
    points.map((each) => (each.begun ? (at.get(each.end_date)?.[name] ?? null) : null));
  const [target, setTarget] = useState<Target>();
  const t = useTranslations("statements");
  const { month } = useDates();
  const { months } = useCoverageText();
  const failed = error ?? report.error ?? worth.error ?? cut.error;
  const found = report.data;
  const sheet = found?.balance_sheet;
  const begun = Boolean(found?.change_since); // null: the books have nothing by the end of the period
  const lacking = missingIn(held, monthsBetween(span.start, span.end));
  const unsaid = found?.income_statement.unexplained_of ?? [];
  // The statement waits for its chart, so that nothing under the top moves once it is shown.
  const reading = [worth, cut].some((of) => !of.data && !of.error);
  return (
    <div className="space-y-4">
      <PageHeader
        title={t("report.balance_sheet")}
        description={sheet ? t("balanceSheet.description", { month: month(sheet.as_of_date) }) : undefined}
      />
      {failed && <ErrorAlert message={failed.message} />}
      {!found || !sheet || reading ? (
        !failed && <Loading label={t("loading")} />
      ) : (
        <div className={`space-y-4 ${report.isPlaceholderData ? "opacity-40" : ""}`}>
          {lacking.length > 0 && (
            <p className="card border-warning/40 px-4 py-2 text-sm">
              {t("lacking", {
                list: lacking
                  .map((of) => t("lackingItem", { name: names.account(of.name), months: months(of.months, span.end.slice(0, 4)) }))
                  .join(t("separator")),
              })}
            </p>
          )}
          {sheet.fx_warnings.length > 0 && (
            <p role="alert" className="alert-warning">
              {t("missingRates")}
            </p>
          )}
          {/* Before the books begin there is nothing to say: not that nothing was held or owed. */}
          <StatementHead
            title={t("balanceSheet.chart")}
            currency={sheet.currency}
            numbers={[
              [t("netWorth"), begun ? sheet.net_assets : null],
              [t("totalLiabilities"), begun ? sheet.total_liabilities : null],
              [t("totalAssets"), begun ? sheet.total_assets : null],
            ]}
          >
            {!begun && <p className="py-6 text-center text-sm text-content-muted">{t("balanceSheet.notBegun")}</p>}
            {begun && worth.data && cut.data && (
              <Chart
                currency={worth.data.currency}
                labels={labels}
                short={short}
                bars={[
                  { name: t("assets"), values: valuesOf("total_assets") },
                  { name: t("liabilities"), values: valuesOf("total_liabilities") },
                ]}
                line={{ name: t("netWorth"), values: valuesOf("net_assets") }}
                hollow={hollow}
              />
            )}
          </StatementHead>
          <LeftOut sheet={sheet} />
          <Unknown sheet={sheet} />
          {begun && (
            <>
            <Side side="assets" title={t("totalAssets")} total={sheet.total_assets} {...{ sheet, held, unsaid }} />
            {!isZero(sheet.restricted_assets) && (
              <p className="px-1 text-sm text-content-muted">
                {t("restrictedPart", {
                  amount: money(sheet.restricted_assets, sheet.currency),
                  net: money(sheet.net_assets_without_restricted, sheet.currency),
                })}
              </p>
            )}
            <Side side="liabilities" title={t("totalLiabilities")} total={sheet.total_liabilities} {...{ sheet, held, unsaid }} />
            </>
          )}
          <ToReconcile count={sheet.trades_to_reconcile} />
          {begun &&
            (sheet.is_balanced ? (
              <p className="rounded-xl bg-status-success-muted px-3 py-2 text-xs font-semibold text-status-success">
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
            ))}
          <Check report={found} />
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
