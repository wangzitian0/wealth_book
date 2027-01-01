"use client";

// Home: net worth with the way that it went, the three statements in short and which months the files cover. A wide
// screen has beside them what was spent by category and the latest transactions.

import Link from "next/link";
import { useTranslations } from "next-intl";
import { Suspense } from "react";

import { Latest } from "@/components/home/Latest";
import { Spending } from "@/components/home/Spending";
import { Trend } from "@/components/home/Trend";
import { ToReconcile } from "@/components/portfolio/ToReconcile";
import { statement, useMonthEnd, useSpan } from "@/components/statements/Frame";
import { ErrorAlert, Loading } from "@/components/ui";
import { useLatest } from "@/lib/api/home";
import { type Overview, useAccounts, useFiles, useNetWorth, useOverview } from "@/lib/api/queries";
import { carriedFrom, type Held, stateOf } from "@/lib/coverage";
import { useDates } from "@/lib/dates";
import { add, isNegative, isZero, negate } from "@/lib/decimal";
import { signedSummary, summary } from "@/lib/format";
import { useNames } from "@/lib/names";
import { type Span, spanOf } from "@/lib/span";
import { missingStatements } from "@/lib/todo";

type Line = Overview["balance_sheet"]["assets"][number];

/** The groups of the card of the balance sheet, in this order. */
const GROUPS = ["property", "investments", "cash", "other", "transit"] as const;

function groupOf(line: Line): (typeof GROUPS)[number] {
  if (line.nature === "property" || line.nature === "investment_property" || line.kind === "property_value") return "property";
  if (line.holdings || ["investment", "fund", "restricted_compensation"].includes(line.nature ?? "")) return "investments";
  if (["esop", "rsu", "stock_options"].includes(line.kind ?? "")) return "investments";
  if (line.nature === "bank") return "cash";
  if (line.nature === "in_transit") return "transit";
  return "other";
}

interface CardProps {
  title: string;
  href: string;
  /** What stands at the right of the title. */
  aside?: React.ReactNode;
  /** Net worth stands white on navy. */
  hero?: boolean;
  children: React.ReactNode;
}

function Card({ title, href, aside, hero, children }: CardProps) {
  return (
    <section aria-label={title} className={`card p-3.5 ${hero ? "hero" : ""}`}>
      <div className="flex items-center justify-between gap-3">
        <h2 className="shrink-0 text-[13px] font-bold text-content-muted">
          <Link href={href} className="tap">
            {title} <span aria-hidden="true">›</span>
          </Link>
        </h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

function Figure({ label, value, tone = "", href }: { label: string; value: string; tone?: string; href: string }) {
  return (
    <Link href={href} className="block rounded-md">
      <p className="text-xs text-content-muted">{label}</p>
      <p className={`whitespace-nowrap text-[15px] font-bold tabular-nums ${tone}`}>{value}</p>
    </Link>
  );
}

/** The figures of a card side by side, a thin line between them. Those that find no room go to a second row. */
function Row({ children }: { children: React.ReactNode }) {
  return (
    <div className="mt-1.5 flex flex-wrap gap-y-2 [&>*]:flex-1 [&>*+*]:ml-1 [&>*+*]:border-l [&>*+*]:pl-1.5">
      {children}
    </div>
  );
}

const toneOf = (amount: string) => (isNegative(amount) ? "text-status-error" : "text-status-success");

/** The way that net worth went over the year up to the end of the period. */
function Way({ span, held }: { span: Span; held: Held[] }) {
  const { data } = useNetWorth(spanOf("m", span.end, -11).start, span.end);
  return data ? <Trend report={data} held={held} /> : null;
}

function NetWorth({ report, span, held }: { report: Overview; span: Span; held: Held[] }) {
  const t = useTranslations("home");
  const nav = useTranslations("app.nav");
  const monthEnd = useMonthEnd();
  const sheet = report.balance_sheet;
  const { currency } = sheet;
  const groups = new Map<string, { total: string; carried: boolean; accounts: string[] }>();
  for (const line of sheet.assets) {
    const name = groupOf(line);
    const group = groups.get(name) ?? { total: "0", carried: false, accounts: [] };
    group.total = add(group.total, line.amount);
    group.accounts.push(line.account_id ?? "");
    group.carried ||= carriedFrom(held, line.account_id, line.source_currency, sheet.as_of_date) !== null;
    groups.set(name, group);
  }
  // Property, investments, cash and debts always stand there; other groups only where something is in them.
  const cells = GROUPS.flatMap((of) => {
    const group = groups.get(of);
    if ((of === "other" || of === "transit") && (!group || isZero(group.total))) return [];
    const name = t(`group.${of}`);
    // A group of one account leads to that account, any other to the sheet.
    const [only, ...more] = group?.accounts ?? [];
    const href = statement(only && more.length === 0 ? `/balance-sheet/${only}` : "/balance-sheet", span);
    return [{ label: group?.carried ? t("carried", { name }) : name, amount: group?.total ?? "0", href }];
  });
  cells.push({ label: t("group.liabilities"), amount: negate(sheet.total_liabilities), href: statement("/balance-sheet", span) });
  const change = report.change_in_net_assets;
  // What the change is measured from: the end of the month before the period, or the start of the year.
  const first = Number(span.start.slice(5, 7));
  return (
    <Card
      title={nav("balanceSheet")}
      href={statement("/balance-sheet", span)}
      hero
      aside={
        change !== null &&
        change !== undefined && (
          <Link href={statement("/income-statement", span)} className="tap text-right text-[13px] font-semibold text-status-success">
            {t(report.change_parts && !isZero(report.change_parts.added) ? "changeWithAdded" : "change", {
              change: signedSummary(change, currency),
              base: first === 1 ? "year" : String(first - 1),
            })}
          </Link>
        )
      }
    >
      <div className="flex flex-wrap items-end justify-between gap-x-3">
        <p className="text-[32px] font-bold leading-tight tracking-tight tabular-nums">
          {summary(sheet.net_assets, currency)}
        </p>
        <Way span={span} held={held} />
      </div>
      <p className="sr-only">
        {t("netWorth")} · {monthEnd(sheet.as_of_date)}
      </p>
      <ToReconcile count={sheet.trades_to_reconcile} />
      <div className="mt-2 grid grid-cols-2 gap-1.5">
        {cells.map(({ label, amount, href }) => (
          <div key={label} className="rounded-[10px] border bg-white/[0.07] px-2.5 py-1">
            <Figure href={href} label={label} value={summary(amount, currency)} tone={isNegative(amount) ? "text-status-error" : ""} />
          </div>
        ))}
      </div>
    </Card>
  );
}

function Income({ report, span }: { report: Overview; span: Span }) {
  const t = useTranslations("home.income");
  const home = useTranslations("home");
  const statements = useTranslations("statements");
  const nav = useTranslations("app.nav");
  const found = report.income_statement;
  const { currency, total_income, total_expenses, unexplained = "0", net_profit } = found;
  const came = isNegative(unexplained) ? "0" : unexplained;
  const went = isNegative(unexplained) ? negate(unexplained) : "0";
  const exchange = found.exchange_gain ?? "0";
  return (
    <Card title={nav("incomeStatement")} href={statement("/income-statement", span)}>
      <Row>
        <Figure href={statement("/income-statement", span)} label={t("income")} value={summary(add(total_income, came), currency)} />
        <Figure href={statement("/income-statement", span)} label={t("expenses")} value={summary(add(total_expenses, went), currency)} />
        <Figure href={statement("/income-statement", span)} label={statements("fairValueChange")} value={signedSummary(found.fair_value_change ?? "0", currency)} />
        <Figure href={statement("/income-statement", span)} label={statements("netProfit")} value={signedSummary(net_profit, currency)} tone={toneOf(net_profit)} />
      </Row>
      {!isZero(exchange) && (
        <p className="mt-2 text-xs text-content-muted">{home("exchange", { amount: signedSummary(exchange, currency) })}</p>
      )}
    </Card>
  );
}

function Cash({ report, span }: { report: Overview; span: Span }) {
  const t = useTranslations("home.cash");
  const nav = useTranslations("app.nav");
  const names = useNames();
  const flow = report.cash_flow;
  const { currency } = flow;
  const labels = flow.by_label.filter((of) => of.parent_id === null);
  // The labels of the first level stand by name. What has no label shares one column where it is of several sorts.
  const whole = statement("/cash-flow", span);
  const rows = labels
    .filter((of) => of.tag_id !== null)
    .map((of) => [names.label(of.name), of.total, statement(`/cash-flow/${of.tag_id}`, span)]);
  const rest = labels.filter((of) => of.tag_id === null).map((of) => [names.label(of.name), of.total, whole]);
  if (!isZero(flow.cash_bridge.unexplained)) rest.push([t("unexplained"), flow.cash_bridge.unexplained, whole]);
  const difference = flow.cash_bridge.statement_difference ?? "0";
  if (!isZero(difference)) rest.push([t("statementDifference"), difference, whole]);
  if (rest.length > 1) rows.push([t("rest"), rest.reduce((sum, [, amount]) => add(sum, amount), "0"), whole]);
  else rows.push(...rest);
  return (
    <Card
      title={nav("cashFlow")}
      href={statement("/cash-flow", span)}
      aside={
        <p className="min-w-0 text-xs text-content-muted">
          {t.rich("net", {
            amount: signedSummary(flow.summary.net_cash_flow, currency),
            strong: (words) => <strong className="text-[17px] tabular-nums text-content">{words}</strong>,
          })}
        </p>
      }
    >
      {rows.length === 0 ? (
        <p className="mt-2 text-sm text-content-muted">{t("none")}</p>
      ) : (
        <Row>
          {rows.map(([label, value, href]) => (
            <Figure key={label} href={href} label={label} value={signedSummary(value, currency)} />
          ))}
        </Row>
      )}
      {!isZero(flow.cash_bridge.fx_effect) && (
        <p className="mt-2 text-xs text-content-muted">
          {t("exchange", { amount: signedSummary(flow.cash_bridge.fx_effect, currency) })}
        </p>
      )}
    </Card>
  );
}

/** Which months of the year of the period the files cover. */
function Coverage({ held, span }: { held: Held[]; span: Span }) {
  const t = useTranslations("home.coverage");
  const dates = useDates();
  const year = span.end.slice(0, 4);
  const months = Array.from({ length: 12 }, (_, at) => spanOf("m", `${year}-01-01`, at));
  const states = months.map((of) => stateOf(held, [of.start.slice(0, 7)]));
  // The files that the to-do list and the coverage page count as missing.
  const missing = missingStatements(held).reduce((sum, of) => sum + of.months.length, 0);
  const full = states.filter((of) => of === "full").length;
  const look = {
    full: "bg-accent",
    partial: "border border-accent bg-accent-muted",
    none: "border border-dashed border-content-muted",
  };
  return (
    <Card
      title={t("title")}
      href="/coverage"
      aside={
        <Link href="/coverage" className="tap shrink-0 text-xs font-semibold text-accent">
          {missing > 0 ? t("fill") : t("view")} ›
        </Link>
      }
    >
      <ol aria-label={t("year", { year })} className="mt-3 grid grid-cols-12 gap-1">
        {states.map((state, at) => (
          <li
            key={months[at].start}
            aria-label={t("month", { month: dates.month(months[at].start), state })}
            className={`h-2.5 rounded-full ${look[state]}`}
          />
        ))}
      </ol>
      <p className="mt-2 text-sm">
        <strong>{t("full", { full })}</strong>
        {missing > 0 && <span className="text-content-muted"> · {t("missing", { missing })}</span>}
      </p>
    </Card>
  );
}

function Home() {
  const app = useTranslations("app");
  const t = useTranslations("home");
  const { span, held, ready, error } = useSpan("/");
  const files = useFiles().data;
  const report = useOverview(span.start, span.end, undefined, true, ready);
  const latest = useLatest(span.start, span.end, ready);
  const accounts = useAccounts();
  const reading = files?.filter((of) => of.stage === "uploaded" || of.stage === "reading").length ?? 0;
  const failed = error ?? report.error ?? latest.error ?? accounts.error;
  return (
    <div className="space-y-3 [&>h1+*]:!mt-0">
      <h1 className="sr-only">{app("nav.home")}</h1>
      {failed && <ErrorAlert message={failed.message} />}
      {reading > 0 && (
        <p role="status" className="alert-warning">
          {t.rich("reading", {
            count: reading,
            link: (words) => (
              <Link href="/files" className="underline">
                {words}
              </Link>
            ),
          })}
        </p>
      )}
      {files?.length === 0 && (
        <section aria-label={t("start.title")} className="card flex flex-wrap items-center justify-between gap-2 p-4 text-sm">
          <p>{t("start.text")}</p>
          <Link href="/files" className="btn-primary">
            {t("start.upload")}
          </Link>
        </section>
      )}
      {!report.data ? (
        !failed && <Loading label={app("loading")} />
      ) : (
        // One column on a narrow screen, with the coverage last; two or three columns where there is room.
        <div
          className={`grid grid-cols-1 gap-4 lg:grid-cols-2 lg:items-start min-[1200px]:grid-cols-3 ${report.isPlaceholderData ? "opacity-40" : ""}`}
        >
          {report.data.balance_sheet.fx_warnings.length > 0 && (
            <p role="alert" className="alert-warning lg:col-span-full">
              {t("fxMissing")}
            </p>
          )}
          <div className="contents lg:block lg:space-y-4">
            <NetWorth report={report.data} span={span} held={held} />
            <div className="order-last">
              <Coverage held={held} span={span} />
            </div>
          </div>
          <div className="contents lg:block lg:space-y-4">
            <Income report={report.data} span={span} />
            <Cash report={report.data} span={span} />
            <div className="hidden lg:block">
              <Spending
                report={report.data.income_statement}
                period={span.label}
                href={statement("/income-statement", span)}
              />
            </div>
          </div>
          <div className="hidden lg:block">
            {latest.data && accounts.data && (
              <Latest transactions={latest.data} accounts={accounts.data} period={span.label} />
            )}
          </div>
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
