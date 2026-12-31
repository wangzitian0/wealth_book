"use client";

// Home: net worth and what changed it, the three statements in short, and which months the files cover.

import Link from "next/link";
import { useTranslations } from "next-intl";
import { Suspense } from "react";

import { ToReconcile } from "@/components/portfolio/ToReconcile";
import { PeriodHeader, statement, useMonthEnd, useSpan } from "@/components/statements/Frame";
import { ErrorAlert, Loading } from "@/components/ui";
import { type Overview, useFiles, useOverview } from "@/lib/api/queries";
import { carriedFrom, type Held, missingIn, monthsBetween, stateOf, useCoverageText } from "@/lib/coverage";
import { useDates } from "@/lib/dates";
import { add, isNegative, isZero, negate } from "@/lib/decimal";
import { money, signed } from "@/lib/format";
import { useNames } from "@/lib/names";
import { type Span, spanOf } from "@/lib/span";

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
  const t = useTranslations("home");
  const nav = useTranslations("app.nav");
  const monthEnd = useMonthEnd();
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
  const cells = GROUPS.flatMap((of) => {
    const group = groups.get(of);
    if (!group || isZero(group.total)) return [];
    const name = t(`group.${of}`);
    return [[group.carried ? t("carried", { name }) : name, money(group.total, currency)]];
  });
  if (!isZero(sheet.total_liabilities)) cells.push([t("group.liabilities"), money(negate(sheet.total_liabilities), currency)]);
  const change = report.change_in_net_assets;
  return (
    <Card title={nav("balanceSheet")} href={statement("/balance-sheet", span)} aside={monthEnd(sheet.as_of_date)}>
      <p className="text-3xl font-semibold tabular-nums">{money(sheet.net_assets, currency)}</p>
      <p className="text-xs text-content-muted">
        {t("netWorth")}
        {change !== null && change !== undefined && (
          <>
            {" · "}
            {t(report.change_parts && !isZero(report.change_parts.added) ? "changeWithAdded" : "change", {
              change: signed(change, currency),
            })}
          </>
        )}
      </p>
      <ToReconcile count={sheet.trades_to_reconcile} />
      <div className="mt-3 grid grid-cols-2 gap-3">
        {cells.map(([label, value]) => (
          <Figure key={label} label={label} value={value} />
        ))}
      </div>
    </Card>
  );
}

function Income({ report, span }: { report: Overview; span: Span }) {
  const t = useTranslations("home.income");
  const nav = useTranslations("app.nav");
  const { currency, total_income, total_expenses, unexplained, net_income } = report.income_statement;
  const came = isNegative(unexplained) ? "0" : unexplained;
  const went = isNegative(unexplained) ? negate(unexplained) : "0";
  return (
    <Card title={nav("incomeStatement")} href={statement("/income-statement", span)} aside={span.label}>
      <div className="mt-2 grid grid-cols-3 gap-2">
        <Figure label={t("income")} value={money(add(total_income, came), currency)} />
        <Figure label={t("expenses")} value={money(add(total_expenses, went), currency)} />
        <Figure label={t("net")} value={money(net_income, currency)} warn={isNegative(net_income)} />
      </div>
    </Card>
  );
}

function Cash({ report, span }: { report: Overview; span: Span }) {
  const t = useTranslations("home.cash");
  const nav = useTranslations("app.nav");
  const names = useNames();
  const flow = report.cash_flow;
  const { currency } = flow;
  const rows = flow.by_label.filter((of) => of.parent_id === null).map((of) => [names.label(of.name), of.total]);
  if (!isZero(flow.cash_bridge.unexplained)) rows.push([t("unexplained"), flow.cash_bridge.unexplained]);
  return (
    <Card
      title={nav("cashFlow")}
      href={statement("/cash-flow", span)}
      aside={t("net", { amount: signed(flow.summary.net_cash_flow, currency) })}
    >
      {rows.length === 0 ? (
        <p className="mt-2 text-sm text-content-muted">{t("none")}</p>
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
  const t = useTranslations("home.coverage");
  const covered = useCoverageText();
  const dates = useDates();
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
    <Card title={t("title")} href="/todo" aside={full === 12 ? t("view") : t("fill")}>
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
        {t("full", { full })}
        {lacking.length > 0 &&
          ` · ${t("missing", {
            period: span.label,
            accounts: lacking
              .map((of) => t("account", { name: of.name, months: covered.months(of.months, year) }))
              .join(t("separator")),
          })}`}
      </p>
    </Card>
  );
}

function Home() {
  const app = useTranslations("app");
  const t = useTranslations("home");
  const { span, go, held, ready, error } = useSpan("/");
  const files = useFiles().data;
  const report = useOverview(span.start, span.end, undefined, true, ready);
  const reading = files?.filter((of) => of.stage === "uploaded" || of.stage === "reading").length ?? 0;
  const failed = error ?? report.error;
  return (
    <div className="space-y-4">
      <h1 className="sr-only">{app("nav.home")}</h1>
      <PeriodHeader span={span} go={go} held={held} />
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
        <div className={`space-y-4 ${report.isPlaceholderData ? "opacity-40" : ""}`}>
          {report.data.balance_sheet.fx_warnings.length > 0 && (
            <p role="alert" className="alert-warning">
              {t("fxMissing")}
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
