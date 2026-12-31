"use client";

// 首页: net worth and what changed it, the three statements in short, and which months the files cover.

import Link from "next/link";
import { Suspense } from "react";

import { monthEnd, PeriodHeader, statement, useSpan } from "@/components/statements/Frame";
import { ErrorAlert, Loading } from "@/components/ui";
import { type Overview, useFiles, useOverview } from "@/lib/api/queries";
import { carriedFrom, type Held, missingIn, monthsBetween, monthsText, stateOf } from "@/lib/coverage";
import { add, isNegative, isZero, negate } from "@/lib/decimal";
import { money, signed } from "@/lib/format";
import { type Span, spanOf } from "@/lib/span";

type Line = Overview["balance_sheet"]["assets"][number];

/** The groups of the card of the balance sheet, in this order. */
function groupOf(line: Line): string {
  if (line.nature === "property" || line.nature === "investment_property" || line.kind === "property_value") return "房产";
  if (line.holdings || ["investment", "fund", "restricted_compensation"].includes(line.nature ?? "")) return "投资";
  if (["esop", "rsu", "stock_options"].includes(line.kind ?? "")) return "投资";
  if (line.nature === "bank") return "现金与存款";
  if (line.nature === "in_transit") return "在途";
  return "其他资产";
}

function Card({ title, href, aside, children }: { title: string; href: string; aside: string; children: React.ReactNode }) {
  return (
    <section aria-label={title} className="card p-4">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-sm font-semibold text-content-muted">{title}</h2>
        <Link href={href} className="shrink-0 text-xs font-medium text-accent">
          {aside} ›
        </Link>
      </div>
      {children}
    </section>
  );
}

function Figure({ label, value, warn }: { label: string; value: string; warn?: boolean }) {
  return (
    <div>
      <p className="text-xs text-content-muted">{label}</p>
      <p className={`text-base font-semibold tabular-nums ${warn ? "text-status-error" : ""}`}>{value}</p>
    </div>
  );
}

function NetWorth({ report, span, held }: { report: Overview; span: Span; held: Held[] }) {
  const sheet = report.balance_sheet;
  const { currency } = sheet;
  const groups = new Map<string, { total: string; carried: boolean }>();
  for (const line of sheet.assets) {
    const name = groupOf(line);
    const group = groups.get(name) ?? { total: "0", carried: false };
    group.total = add(group.total, line.amount);
    group.carried ||= carriedFrom(held, line.account_id, line.source_currency, sheet.as_of_date) !== null;
    groups.set(name, group);
  }
  const cells = ["房产", "投资", "现金与存款", "其他资产", "在途"].flatMap((name) => {
    const group = groups.get(name);
    return group && !isZero(group.total) ? [[group.carried ? `${name} · 沿用` : name, money(group.total, currency)]] : [];
  });
  if (!isZero(sheet.total_liabilities)) cells.push(["负债", money(negate(sheet.total_liabilities), currency)]);
  const change = report.change_in_net_assets;
  return (
    <Card title="资产负债表" href={statement("/balance-sheet", span)} aside={`${monthEnd(sheet.as_of_date)}`}>
      <p className="text-3xl font-semibold tabular-nums">{money(sheet.net_assets, currency)}</p>
      <p className="text-xs text-content-muted">
        净资产
        {change !== null && change !== undefined && (
          <>
            {" · "}比期初 {signed(change, currency)}
            {report.change_parts && !isZero(report.change_parts.added) && "（含补记）"}
          </>
        )}
      </p>
      <div className="mt-3 grid grid-cols-2 gap-3">
        {cells.map(([label, value]) => (
          <Figure key={label} label={label} value={value} />
        ))}
      </div>
    </Card>
  );
}

function Income({ report, span }: { report: Overview; span: Span }) {
  const { currency, total_income, total_expenses, unexplained, net_income } = report.income_statement;
  const came = isNegative(unexplained) ? "0" : unexplained;
  const went = isNegative(unexplained) ? negate(unexplained) : "0";
  return (
    <Card title="利润表" href={statement("/income-statement", span)} aside={span.label}>
      <div className="mt-2 grid grid-cols-3 gap-2">
        <Figure label="收入" value={money(add(total_income, came), currency)} />
        <Figure label="支出" value={money(add(total_expenses, went), currency)} />
        <Figure label="净利润" value={money(net_income, currency)} warn={isNegative(net_income)} />
      </div>
    </Card>
  );
}

function Cash({ report, span }: { report: Overview; span: Span }) {
  const flow = report.cash_flow;
  const { currency } = flow;
  const rows = flow.by_label.filter((of) => of.parent_id === null).map((of) => [of.name, of.total]);
  if (!isZero(flow.cash_bridge.unexplained)) rows.push(["未说明", flow.cash_bridge.unexplained]);
  return (
    <Card title="现金流量表" href={statement("/cash-flow", span)} aside={`净额 ${signed(flow.summary.net_cash_flow, currency)}`}>
      {rows.length === 0 ? (
        <p className="mt-2 text-sm text-content-muted">这段时间没有现金进出。</p>
      ) : (
        <div className="mt-2 grid grid-cols-2 gap-3">
          {rows.map(([label, value]) => (
            <Figure key={label} label={label} value={signed(value, currency)} />
          ))}
        </div>
      )}
    </Card>
  );
}

/** Which months of the year of the period the files cover. */
function Coverage({ held, span }: { held: Held[]; span: Span }) {
  const year = span.end.slice(0, 4);
  const months = Array.from({ length: 12 }, (_, at) => spanOf("m", `${year}-01-01`, at));
  const states = months.map((of) => stateOf(held, [of.start.slice(0, 7)]));
  const inPeriod = monthsBetween(span.start, span.end);
  const lacking = missingIn(held, inPeriod);
  const full = states.filter((of) => of === "full").length;
  const look = {
    full: "bg-accent",
    partial: "border border-accent bg-accent-muted",
    none: "border border-dashed border-content-muted",
  };
  return (
    <Card title="账单记录" href="/todo" aside={full === 12 ? "看看" : "去补"}>
      <ol aria-label={`${year} 年账单覆盖`} className="mt-3 grid grid-cols-12 gap-1">
        {states.map((state, at) => (
          <li
            key={months[at].start}
            aria-label={`${at + 1} 月 ${{ full: "齐", partial: "不全", none: "没有" }[state]}`}
            className={`h-2.5 rounded-full ${look[state]}`}
          />
        ))}
      </ol>
      <p className="mt-2 text-sm">
        {full}/12 个月账单齐
        {lacking.length > 0 &&
          ` · ${span.label}缺 ${lacking.map((of) => `${of.name} ${monthsText(of.months, year)}`).join("、")}`}
      </p>
    </Card>
  );
}

function Home() {
  const { span, go, held, ready, error } = useSpan("/");
  const files = useFiles().data;
  const report = useOverview(span.start, span.end, undefined, true, ready);
  const reading = files?.filter((of) => of.stage === "uploaded" || of.stage === "reading").length ?? 0;
  const failed = error ?? report.error;
  return (
    <div className="space-y-4">
      <h1 className="sr-only">首页</h1>
      <PeriodHeader span={span} go={go} held={held} />
      {failed && <ErrorAlert message={failed.message} />}
      {reading > 0 && (
        <p role="status" className="alert-warning">
          <Link href="/files" className="underline">
            {reading} 个文件还在读
          </Link>
          ，读完报表会更新。
        </p>
      )}
      {files?.length === 0 && (
        <section aria-label="开始" className="card flex flex-wrap items-center justify-between gap-2 p-4 text-sm">
          <p>先传两个月的账单，三张表就有数了。</p>
          <Link href="/files" className="btn-primary">
            传账单
          </Link>
        </section>
      )}
      {!report.data ? (
        !failed && <Loading label="正在读取" />
      ) : (
        <div className={`space-y-4 ${report.isPlaceholderData ? "opacity-40" : ""}`}>
          {report.data.balance_sheet.fx_warnings.length > 0 && (
            <p role="alert" className="alert-warning">
              缺汇率，合计不完整。
            </p>
          )}
          <NetWorth report={report.data} span={span} held={held} />
          <Income report={report.data} span={span} />
          <Cash report={report.data} span={span} />
          <Coverage held={held} span={span} />
        </div>
      )}
    </div>
  );
}

export default function HomePage() {
  return (
    <Suspense>
      <Home />
    </Suspense>
  );
}
