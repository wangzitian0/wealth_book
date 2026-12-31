// A line of a report, as what is asked to see its entries: the server's call for that report, with the days of the
// report that is shown.

import type { BalanceSheet, CashFlow, Holdings, IncomeStatement } from "@/lib/api/queries";

export type Target = { name: string } & (
  | { path: "/reports/balance-sheet/entries"; query: { account_id: string; currency: string; holdings: boolean; as_of_date: string } }
  | {
      path: "/reports/income-statement/entries";
      query: { account_id: string; currency: string; start_date: string; end_date: string };
    }
  | { path: "/reports/cash-flow/entries"; query: { line_id: string; start_date: string; end_date: string } }
  | { path: "/reports/holdings/entries"; query: { account_id: string; currency: string; security: string; as_of_date: string } }
  | { path: "/reports/balance-sheet/causes"; query: { as_of_date: string } }
);

export function balanceLine(line: BalanceSheet["assets"][number], day: string): Target {
  return {
    name: line.name,
    path: "/reports/balance-sheet/entries",
    query: { account_id: line.account_id, currency: line.source_currency, holdings: line.holdings, as_of_date: day },
  };
}

/** What keeps a balance sheet that is off from adding up. */
export function causes(day: string, name: string): Target {
  return { name, path: "/reports/balance-sheet/causes", query: { as_of_date: day } };
}

/** One security of an account: what is behind it alone, not behind all that the account holds. */
export function holdingLine(of: Holdings["holdings"][number], day: string, named: (security: string) => string): Target {
  const security = of.symbol ?? of.name ?? "";
  return {
    name: named(security),
    path: "/reports/holdings/entries",
    query: { account_id: of.account_id, currency: of.currency, security, as_of_date: day },
  };
}

export function incomeLine(line: IncomeStatement["income"][number], report: IncomeStatement): Target {
  const { start_date, end_date } = report;
  return {
    name: line.name,
    path: "/reports/income-statement/entries",
    query: { account_id: line.account_id, currency: line.source_currency, start_date, end_date },
  };
}

export function cashLine(line: CashFlow["lines"][number], report: CashFlow): Target {
  const { start_date, end_date } = report;
  return {
    name: line.description,
    path: "/reports/cash-flow/entries",
    query: { line_id: line.line_id, start_date, end_date },
  };
}
