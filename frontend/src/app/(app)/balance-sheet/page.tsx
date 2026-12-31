"use client";

// 资产负债表: what is held and owed at the end of a period, what no record says of it, and why net worth changed.

import { Suspense, useState } from "react";

import { Behind } from "@/app/(app)/Behind";
import { balanceLine, causes, type Target } from "@/components/reports/lines";
import { NetWorth } from "@/components/reports/NetWorth";
import { lineName, monthEnd, PeriodHeader, useSpan, Views } from "@/components/statements/Frame";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { type Overview, useNetWorth, useOverview } from "@/lib/api/queries";
import { carriedFrom, type Held, missingIn, monthsBetween, monthsText } from "@/lib/coverage";
import { add, bySize, isZero, negate } from "@/lib/decimal";
import { money, signed } from "@/lib/format";
import { nested } from "@/lib/nested";
import { WORDS } from "@/lib/assetClasses";
import { chineseMonth } from "@/lib/words";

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
                  {!line.confirmed && <span className="badge-warning ml-2">待确认</span>}
                  {carried && <span className="badge-muted ml-2">沿用 {chineseMonth(carried)}底</span>}
                  {line.nature === "in_transit" && (
                    <span className="block text-xs text-content-muted">已转出，对方还没到账</span>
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
                    未说明 · {monthsText(of.months, as_of_date.slice(0, 4))}没有账单说到
                  </span>
                  <span className="shrink-0 tabular-nums">{signed(of.amount, currency)}</span>
                </p>
              )}
            </li>
          );
        })}
        {rows.length === 0 && <li className="px-4 py-2.5 text-sm text-content-muted">没有</li>}
      </ul>
    </section>
  );
}

const CLASSES: Record<string, string> = {
  cash: "现金",
  public_equity: "股票基金",
  restricted_comp: "受限股权报酬",
  real_estate: "房产",
  retirement_and_benefit_assets: "退休与福利资产",
  liability: "负债",
  other: "其他",
};

/** What the sheet without the restricted leaves out, by class. */
function LeftOut({ sheet }: { sheet: Sheet }) {
  const rows = sheet.excluded_holdings ?? [];
  if (rows.length === 0) return null;
  return (
    <div role="note" aria-label="没算进来的" className="card px-4 py-2 text-sm text-content-muted">
      <p>没算受限和变现难的资产：</p>
      <ul>
        {rows.map((row) => {
          const name = CLASSES[row.asset_class] ?? WORDS[row.asset_class] ?? row.asset_class;
          if (row.net_worth === null) return <li key={row.asset_class}>{name}：缺汇率，算不出</li>;
          const owed = row.total_liabilities !== null && !isZero(row.total_liabilities);
          return (
            <li key={row.asset_class}>
              {name} {money(row.net_worth, sheet.currency)}
              {owed && `（已扣掉负债 ${money(row.total_liabilities!, sheet.currency)}）`}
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
  if (!parts || change === null || change === undefined || !since) return null;
  const rows = [
    ["净利润", parts.profit],
    ["其中未说明", parts.unexplained],
    ["估值变动（按价格现算）", parts.valuation],
    ["汇兑", parts.fx],
    ["补记资产（不算收入）", parts.added],
  ].filter(([label, value]) => label === "净利润" || label.startsWith("估值") || !isZero(value));
  return (
    <section aria-label="核对" className="card p-4 text-sm">
      <h2 className="flex justify-between gap-3 font-semibold">
        <span>核对 · 和 {monthEnd(since)}比</span>
        <span className="tabular-nums">净资产变动 {signed(change, currency)}</span>
      </h2>
      <dl className="mt-2 space-y-1">
        {rows.map(([label, value]) => (
          <div key={label} className={`flex justify-between gap-3 ${label === "其中未说明" ? "pl-3 text-content-muted" : ""}`}>
            <dt>{label}</dt>
            <dd className="tabular-nums">{signed(value, currency)}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-2 text-xs text-content-muted">净资产变动 = 净利润 + 估值变动 + 汇兑 + 补记资产。未说明已含在净利润里。</p>
    </section>
  );
}

function Statement() {
  const { span, view, go, see, held, ready, error } = useSpan("/balance-sheet");
  const report = useOverview(span.start, span.end, view.currency, view.restricted, ready);
  const worth = useNetWorth(span.start, span.end, view.currency, view.restricted, ready);
  const [target, setTarget] = useState<Target>();
  const failed = error ?? report.error;
  const found = report.data;
  const sheet = found?.balance_sheet;
  const lacking = missingIn(held, monthsBetween(span.start, span.end));
  const unsaid = found?.income_statement.unexplained_of ?? [];
  return (
    <div className="space-y-4">
      <PageHeader title="资产负债表" description={sheet ? `${monthEnd(sheet.as_of_date)}的余额` : undefined} />
      <PeriodHeader span={span} go={go} held={held} />
      {failed && <ErrorAlert message={failed.message} />}
      {!found || !sheet ? (
        !failed && <Loading label="正在读取" />
      ) : (
        <div className={`space-y-4 ${report.isPlaceholderData ? "opacity-40" : ""}`}>
          {lacking.length > 0 && (
            <p className="card border-warning/40 px-4 py-2 text-sm">
              缺 {lacking.map((of) => `${of.name} ${monthsText(of.months, span.end.slice(0, 4))}`).join("、")}
              账单。下面只算传上来的账单和你记过的。
            </p>
          )}
          {sheet.fx_warnings.length > 0 && (
            <p role="alert" className="alert-warning">
              缺汇率，合计不完整。
            </p>
          )}
          <LeftOut sheet={sheet} />
          <Side title="资产合计" lines={sheet.assets} total={sheet.total_assets} {...{ sheet, held, unsaid }} onOpen={setTarget} />
          {!isZero(sheet.restricted_assets) && (
            <p className="px-1 text-sm text-content-muted">
              资产里有 {money(sheet.restricted_assets, sheet.currency)} 受限或变现难。去掉它和对应的负债，净资产是{" "}
              {money(sheet.net_assets_without_restricted, sheet.currency)}。
            </p>
          )}
          <Side title="负债合计" lines={sheet.liabilities} total={sheet.total_liabilities} {...{ sheet, held, unsaid }} onOpen={setTarget} />
          <section aria-label="净资产" className="card flex justify-between gap-3 px-4 py-3 font-semibold">
            <span>净资产</span>
            <span className="tabular-nums">{money(sheet.net_assets, sheet.currency)}</span>
          </section>
          {sheet.is_balanced ? (
            <p className="px-1 text-xs text-content-muted">
              ✓ 资产 {money(sheet.total_assets, sheet.currency)} − 负债 {money(sheet.total_liabilities, sheet.currency)} = 净资产{" "}
              {money(add(sheet.total_assets, negate(sheet.total_liabilities)), sheet.currency)}
            </p>
          ) : (
            <p className="alert-error">
              资产负债表对不上 {money(sheet.equation_delta, sheet.currency)}。
              <button type="button" className="ml-2 font-medium underline" onClick={() => setTarget(causes(sheet.as_of_date))}>
                看原因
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
            下载 CSV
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
