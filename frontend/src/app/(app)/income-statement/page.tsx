"use client";

// The income statement: income and spending of a period as the category tree, what no record says, the operating
// profit, what changed in value and by the rates, the net profit and the other comprehensive income.

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense } from "react";

import { Behind } from "@/app/(app)/Behind";
import { thingPage } from "@/components/assets/asset";
import { Chart } from "@/components/reports/Chart";
import { incomeLine, type Target } from "@/components/reports/lines";
import { useLineName, useNodeName, useSpan, Views } from "@/components/statements/Frame";
import { useLevel } from "@/components/statements/Levels";
import { type Item, Part } from "@/components/statements/Tree";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { type Overview, useOverview } from "@/lib/api/queries";
import { missingIn, monthsBetween, useCoverageText } from "@/lib/coverage";
import { useDates } from "@/lib/dates";
import { add, isNegative, isZero, negate } from "@/lib/decimal";
import { figure, money, percent, signed } from "@/lib/format";
import { useNames } from "@/lib/names";
import { useWide } from "@/lib/wide";

type Report = Overview["income_statement"];
type Line = Report["income"][number];

/** The lines of one side under the nodes of the category tree, with what is unexplained on the side that it falls on. */
function useItemsOf(report: Report | undefined, onOpen: (target: Target) => void) {
  const t = useTranslations("statements");
  const todo = useTranslations("home.todo");
  const router = useRouter();
  const { months: monthsText } = useCoverageText();
  const lineName = useLineName();
  const nodeName = useNodeName();
  return (side: "income" | "expenses"): Item[] => {
    if (!report) return [];
    const root = side === "income" ? "income" : "expense";
    const nodes = report.nodes ?? [];
    const parentOf = new Map(nodes.map((node) => [node.key, node.parent]));
    const sideOf = (key: string): string => (parentOf.get(key) ? sideOf(parentOf.get(key)!) : key);
    const items = new Map<string, Item>(
      nodes
        .filter((node) => node.key !== root && sideOf(node.key) === root)
        .map((node) => [
          node.key,
          {
            id: node.key,
            parent: node.parent === root ? null : node.parent,
            name: nodeName(node),
            amount: "0",
            ranked: node.kind === "upper",
          },
        ]),
    );
    const lines: Line[] = report[side];
    const keyOf = (line: Line) => `${line.account_id} ${line.source_currency}`;
    for (const line of lines) {
      const above = lines.find((each) => each.account_id === line.parent_id && each.source_currency === line.source_currency);
      const node = line.node ? items.get(line.node) : undefined;
      const onThis = lines.filter((each) => each.node === line.node);
      const found = {
        amount: line.amount,
        marks: line.confirmed ? undefined : <span className="badge-warning ml-2">{t("toConfirm")}</span>,
        alone: !line.node || !line.confirmed,
        onOpen: () => onOpen({ ...incomeLine(line, report), name: lineName(line) }),
      };
      // A node with nothing but its own money is the leaf itself.
      if (node && line.own && onThis.length === 1 && !nodes.some((each) => each.parent === line.node)) {
        items.set(node.id, { ...node, ...found, alone: !line.confirmed });
        continue;
      }
      const several = onThis.filter((each) => each.own).length > 1;
      const own = several ? `${t("notBrokenDown")} (${line.source_currency})` : t("notBrokenDown");
      items.set(keyOf(line), {
        ...found,
        id: keyOf(line),
        parent: above ? keyOf(above) : (line.node ?? null),
        name: line.node && line.own ? own : lineName(line),
      });
    }
    const { unexplained } = report;
    if (isZero(unexplained) || isNegative(unexplained) !== (side === "expenses")) return [...items.values()];
    const year = report.end_date.slice(0, 4);
    const of = report.unexplained_of ?? [];
    const months = [...new Set(of.flatMap((each) => each.months))].sort();
    const note = t("incomeStatement.inferred", { months: monthsText(months, year) });
    const onThisSide = (amount: string) => (side === "expenses" ? negate(amount) : amount);
    // A statement would say what it was: a row with nothing under it leads to where one is added.
    const leads = (said: string) => ({ note: `${said} · ${todo("addStatements")} ›`, onOpen: () => router.push("/files") });
    // Opened, it says which account each part is of; they add up to it.
    const accounts = of.map((each) => ({
      id: `unexplained ${each.account_id} ${each.source_currency}`,
      parent: "unexplained",
      name: each.name,
      amount: onThisSide(each.amount),
      ...leads(monthsText(each.months, year)),
      alone: true,
    }));
    const whole = accounts.length > 0 ? "0" : onThisSide(unexplained);
    const unsaid = {
      id: "unexplained",
      parent: null,
      name: t("unexplained"),
      amount: whole,
      alone: true,
      ...(accounts.length > 0 ? { note } : leads(note)),
    };
    return [...items.values(), unsaid, ...accounts];
  };
}

/** A figure of the statement that stands by itself, and of what it is made. */
function Result({ name, made, amount, currency }: { name: string; made: string; amount: string; currency: string }) {
  return (
    <section aria-label={name} className="card flex items-center justify-between gap-3 px-3.5 py-3 text-base font-bold">
      <span>
        {name}
        <span className="block text-xs font-normal text-content-muted">{made}</span>
      </span>
      <span className={`tabular-nums ${isNegative(amount) ? "text-status-error" : ""}`}>{money(amount, currency)}</span>
    </section>
  );
}

/** What each thing changed in value by. A leaf leads to where its value is kept. */
function useValueItems() {
  const router = useRouter();
  const { kind } = useNames();
  const t = useTranslations("statements");
  return (lines: NonNullable<Report["fair_value_lines"]>): Item[] =>
    lines.map((line) => ({
      id: line.key,
      parent: null,
      name: line.kind ? t("line.typed", { name: line.name, kind: kind(line.kind) }) : t("securities"),
      amount: line.amount,
      onOpen: () => router.push(line.kind ? thingPage({ kind: line.kind, name: line.name }) : "/portfolio"),
    }));
}

/** The exchange differences that are booked, and what the rates did to balances beside them. */
function useExchangeItems(onOpen: (target: Target) => void) {
  const t = useTranslations("statements");
  return (report: Report): Item[] => {
    const booked = (report.exchange_lines ?? []).map((line) => {
      const amount = line.type === "expense" ? negate(line.amount) : line.amount;
      const name = t("line.exchange");
      return {
        id: `${line.account_id} ${line.source_currency}`,
        parent: null,
        name: `${name} (${line.source_currency})`,
        amount,
        onOpen: () => onOpen({ ...incomeLine(line, report), name }),
      };
    });
    if (booked.length === 0) return [];
    const rest = add(report.exchange_gain ?? "0", ...booked.map((of) => negate(of.amount)));
    return isZero(rest) ? booked : [...booked, { id: "rates", parent: null, name: t("onBalances"), amount: rest }];
  };
}

/** Income and spending of each month of a period that has several. */
function Months({ report }: { report: Report }) {
  const months = report.trends;
  const t = useTranslations("statements");
  const { month } = useDates();
  const { months: monthsText } = useCoverageText();
  const month_year = (each: (typeof months)[number]) => each.period_start.slice(0, 4);
  if (months.length < 2) return null;
  const latest = months.slice(-12); // what the chart has room for; the table below has every month
  const unsaid = months.some((each) => !isZero(each.unexplained ?? "0"));
  return (
    <section aria-label={t("monthly")} className="card space-y-3 p-4">
      <h2 className="text-sm font-semibold">{t("monthly")}</h2>
      <Chart
        kind="bars"
        currency={report.currency}
        labels={latest.map((each) => month(each.period_start))}
        series={[
          { name: t("income"), values: latest.map((each) => each.total_income) },
          { name: t("spending"), values: latest.map((each) => each.total_expenses) },
        ]}
        also={{ name: t("operatingProfit"), values: latest.map((each) => each.net_income) }}
      />
      <table className="w-full text-right text-xs tabular-nums">
        <thead className="text-content-muted">
          <tr>
            <th className="py-1 text-left font-medium">{t("month")}</th>
            <th className="py-1 font-medium">{t("income")}</th>
            <th className="py-1 font-medium">{t("spending")}</th>
            {unsaid && <th className="py-1 font-medium">{t("unexplained")}</th>}
            <th className="py-1 font-medium">{t("operatingProfit")}</th>
          </tr>
        </thead>
        <tbody>
          {months.map((each) => (
            <tr key={each.period_start} className="border-t">
              <th className="whitespace-nowrap py-1 text-left font-normal">{month(each.period_start)}</th>
              <td className="py-1">{figure(each.total_income, report.currency)}</td>
              <td className="py-1">{figure(each.total_expenses, report.currency)}</td>
              {unsaid && (
                <td className="py-1">
                  {figure(each.unexplained ?? "0", report.currency)}
                  {/* A total of several months stands in the last one: which they are. */}
                  {(each.unexplained_months ?? []).length > 0 && (
                    <span className="block text-content-muted">{monthsText(each.unexplained_months ?? [], month_year(each))}</span>
                  )}
                </td>
              )}
              <td className="py-1">{figure(each.net_income, report.currency)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

/** That net worth moved by the profit, or what else moved it. */
function Tie({ report }: { report: Overview }) {
  const { currency, net_assets } = report.balance_sheet;
  const { change_parts: parts, change_in_net_assets: change, change_since: since } = report;
  const t = useTranslations("statements");
  const { month } = useDates();
  if (!parts || change === null || change === undefined || !since) return null;
  const said = {
    before: money(add(net_assets, negate(change)), currency),
    month: month(since),
    now: money(net_assets, currency),
  };
  const others = [
    [t("check.valuation"), parts.valuation],
    [t("check.fx"), parts.fx],
    [t("check.added"), parts.added],
    [t("check.reconcile"), parts.reconcile],
    [t("check.statementDifference"), parts.statement_difference ?? "0"],
  ].filter(([, value]) => !isZero(value));
  return (
    <section aria-label={t("check.name")} className="card p-4 text-sm">
      <p>
        {others.length === 0
          ? t("check.exact", said)
          : t("check.changed", { ...said, change: signed(change, currency) })}
      </p>
      {others.length > 0 && (
        <dl className="mt-2 space-y-1">
          {[[t("operatingProfit"), parts.profit], ...others].map(([label, value]) => (
            <div key={label} className="flex justify-between gap-3">
              <dt>{label}</dt>
              <dd className="tabular-nums">{signed(value, currency)}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}

function Statement() {
  const names = useNames();
  const { span, view, see, held, ready, error } = useSpan("/income-statement");
  const report = useOverview(span.start, span.end, view.currency, true, ready);
  const [target, setTarget] = useLevel<Target>(`${span.start} ${span.end} ${view.currency}`);
  const wide = useWide();
  const t = useTranslations("statements");
  const { months } = useCoverageText();
  const failed = error ?? report.error;
  const found = report.data;
  const statement = found?.income_statement;
  const itemsOf = useItemsOf(statement, setTarget);
  const valueItems = useValueItems();
  const exchangeItems = useExchangeItems(setTarget);
  const lacking = missingIn(held, monthsBetween(span.start, span.end));
  const unexplained = statement?.unexplained ?? "0";
  const totals = statement && {
    income: add(statement.total_income, isNegative(unexplained) ? "0" : unexplained),
    expenses: add(statement.total_expenses, isNegative(unexplained) ? negate(unexplained) : "0"),
  };
  return (
    <div className="space-y-4">
      <PageHeader title={t("report.income_statement")} description={t("incomeStatement.description", { period: span.label })} />
      {failed && <ErrorAlert message={failed.message} />}
      {!found || !statement || !totals ? (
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
          {statement.fx_warnings.length > 0 && (
            <p role="alert" className="alert-warning">
              {t("missingRates")}
            </p>
          )}
          {(["income", "expenses"] as const).map((side) => (
            <Part
              key={side}
              statement="income-statement"
              title={side === "income" ? t("totalIncome") : t("totalSpending")}
              total={totals[side]}
              items={itemsOf(side)}
              format={(amount) => money(amount, statement.currency)}
            />
          ))}
          <Result name={t("operatingProfit")} made={t("operatingProfitIs")} amount={statement.net_income} currency={statement.currency} />
          <Part
            statement="income-statement"
            title={t("fairValueChange")}
            total={statement.fair_value_change ?? "0"}
            items={valueItems(statement.fair_value_lines ?? [])}
            format={(amount) => signed(amount, statement.currency)}
          />
          <Part
            statement="income-statement"
            title={t("exchangeGain")}
            total={statement.exchange_gain ?? "0"}
            items={exchangeItems(statement)}
            format={(amount) => signed(amount, statement.currency)}
          />
          <Result name={t("netProfit")} made={t("netProfitIs")} amount={statement.net_profit} currency={statement.currency} />
          {(statement.comprehensive_lines ?? []).length > 0 && (
            <Part
              statement="income-statement"
              title={t("otherComprehensive")}
              total={statement.other_comprehensive_income ?? "0"}
              items={valueItems(statement.comprehensive_lines ?? [])}
              format={(amount) => signed(amount, statement.currency)}
            />
          )}
          {found.savings_rate !== null && found.savings_rate !== undefined && (
            <p className="px-1 text-sm text-content-muted">
              {t("incomeStatement.savingsRate", { rate: percent(found.savings_rate) })}
            </p>
          )}
          <Tie report={found} />
          <p className="px-1 text-xs text-content-muted">{t("incomeStatement.transfers")}</p>
          <Months report={statement} />
          <Views view={view} see={see} />
          <a
            href={`/api/reports/income-statement/export?${new URLSearchParams({
              start_date: span.start,
              end_date: span.end,
              ...(view.currency && { currency: view.currency }),
            })}`}
            download
            className="btn-secondary inline-block text-sm"
          >
            {t("downloadCsv")}
          </a>
        </div>
      )}
      {target && <Behind target={target} beside={wide} onClose={() => setTarget(undefined)} />}
    </div>
  );
}

export default function IncomeStatementPage() {
  return (
    <Suspense>
      <Statement />
    </Suspense>
  );
}
