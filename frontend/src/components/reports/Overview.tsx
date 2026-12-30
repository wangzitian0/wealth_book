// The three statements of one period side by side, and the largest lines of one of them. The figures are the server's.

import Link from "next/link";
import { useState } from "react";

import type { Overview as Report } from "@/lib/api/queries";
import { day, money, percent, signed } from "@/lib/format";

import { ExcludedHoldings } from "./ExcludedHoldings";
import { balanceLine, cashLine, incomeLine, type Target } from "./lines";
import { Warnings } from "./Section";

const STATEMENTS = [
  ["balance-sheet", "Balance sheet", "Balance"],
  ["income-statement", "Income statement", "Income"],
  ["cash-flow", "Cash flow", "Cash"],
] as const;
type Statement = (typeof STATEMENTS)[number][0];

/** How many lines of a statement are listed under the cards. */
const LARGEST = 6;

interface Line {
  key: string;
  name: string;
  amount: string;
  target: Target;
  /** A debt stands among what is owned, both as amounts above zero. */
  owed?: boolean;
}

/** The largest first, in or out. The number only orders: what is shown is the server's text. */
function largest(lines: Line[]) {
  return lines
    .filter((line) => Number(line.amount) !== 0)
    .sort((one, other) => Math.abs(Number(other.amount)) - Math.abs(Number(one.amount)))
    .slice(0, LARGEST);
}

function linesOf({ balance_sheet, income_statement, cash_flow }: Report, shown: Statement): Line[] {
  if (shown === "balance-sheet") {
    return [...balance_sheet.assets, ...balance_sheet.liabilities].map((line) => ({
      key: `${line.account_id} ${line.name} ${line.source_currency}`, // an account's money and its holdings
      name: line.name,
      amount: line.amount,
      target: balanceLine(line, balance_sheet.as_of_date),
      owed: balance_sheet.liabilities.includes(line),
    }));
  }
  if (shown === "income-statement") {
    return [...income_statement.income, ...income_statement.expenses].map((line) => ({
      key: `${line.account_id} ${line.source_currency}`,
      name: line.name,
      amount: line.amount,
      target: incomeLine(line, income_statement),
    }));
  }
  return cash_flow.lines.map((line) => ({
    key: line.line_id,
    name: line.description,
    amount: line.amount,
    target: cashLine(line, cash_flow),
  }));
}

interface Props {
  report: Report;
  /** The address of the report of a statement, for the same period. */
  address: (statement: Statement) => string;
  onOpen: (target: Target) => void;
}

export function Overview({ report, address, onOpen }: Props) {
  const [shown, setShown] = useState<Statement>("balance-sheet");
  const { balance_sheet: sheet, income_statement: income, cash_flow: cash, change_since } = report;
  const { currency } = sheet;
  const figures: Record<Statement, [string, string][]> = {
    "balance-sheet": [
      [sheet.include_restricted ? "Net worth" : "Liquid net worth", money(sheet.net_assets, currency)],
      ["Change", report.change_in_net_assets === null ? "—" : signed(report.change_in_net_assets, currency)],
      ["Total assets", money(sheet.total_assets, currency)],
      ["Total liabilities", money(sheet.total_liabilities, currency)],
    ],
    "income-statement": [
      ["Income", money(income.total_income, currency)],
      ["Expenses", money(income.total_expenses, currency)],
      ["Net income", signed(income.net_income, currency)],
      ["Savings rate", report.savings_rate === null ? "—" : percent(report.savings_rate)],
    ],
    "cash-flow": [
      ["Cash at the start", money(cash.summary.beginning_cash, currency)],
      ["Cash at the end", money(cash.summary.ending_cash, currency)],
      ["Net change", signed(cash.summary.net_cash_flow, currency)],
    ],
  };
  const lines = largest(linesOf(report, shown));
  const warnings = [...new Set([...sheet.fx_warnings, ...income.fx_warnings].map((each) => each.message))];

  return (
    <div className="space-y-3">
      <Warnings messages={warnings} />
      <div className="grid gap-3 sm:grid-cols-3">
        {STATEMENTS.map(([key, title]) => (
          <article key={key} aria-label={title} className="card p-4">
            <div className="mb-2 flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold">{title}</h2>
              <Link
                href={key === "cash-flow" ? `/cash-flow?start=${cash.start_date}&end=${cash.end_date}` : address(key)}
                aria-label={`Open the ${title.toLowerCase()}`}
                className="text-xs text-accent hover:underline"
              >
                Open
              </Link>
            </div>
            <dl className="space-y-1.5 text-sm">
              {figures[key].map(([label, value]) => (
                <div key={label} className="flex flex-wrap items-baseline justify-between gap-x-2">
                  <dt className="text-xs text-content-muted">{label}</dt>
                  <dd className="font-semibold tabular-nums">{value}</dd>
                </div>
              ))}
            </dl>
            {key === "balance-sheet" && change_since && (
              <p className="mt-2 text-xs text-content-muted">Change since the end of {day(change_since)}.</p>
            )}
          </article>
        ))}
      </div>
      <ExcludedHoldings rows={sheet.excluded_holdings} currency={currency} />
      <section aria-label="Largest lines" className="card p-3">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs text-content-muted">The largest lines. Choose one to see what it is made of.</p>
          <div role="group" aria-label="Lines of" className="inline-flex gap-0.5 rounded-md bg-surface-muted p-0.5">
            {STATEMENTS.map(([key, , short]) => (
              <button
                key={key}
                type="button"
                aria-pressed={shown === key}
                onClick={() => setShown(key)}
                className={`rounded px-3 py-1 text-xs font-medium ${shown === key ? "bg-surface-card shadow-sm" : "text-content-muted"}`}
              >
                {short}
              </button>
            ))}
          </div>
        </div>
        {lines.length === 0 && <p className="text-sm text-content-muted">Nothing in this period.</p>}
        <ul className="grid gap-1.5 sm:grid-cols-2">
          {lines.map((line) => (
            <li key={line.key}>
              <button
                type="button"
                onClick={() => onOpen(line.target)}
                className="flex w-full items-center justify-between gap-2 rounded-md border px-3 py-2 text-left text-xs hover:border-accent"
              >
                <span className="min-w-0 break-words">
                  {line.name}
                  {line.owed && <span className="badge-muted ml-2">Owed</span>}
                </span>
                <span className="shrink-0 font-medium tabular-nums">{money(line.amount, currency)} ›</span>
              </button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
