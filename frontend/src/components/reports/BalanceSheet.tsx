import type { BalanceSheet as Report } from "@/lib/api/queries";
import { day, money } from "@/lib/format";
import { nested } from "@/lib/nested";

import { balanceLine, causes, type Target } from "./lines";
import { accountRow, Section, Warnings } from "./Section";

/** Without `onOpen`, as in a frozen package, a line opens nothing. */
export function BalanceSheet({ report, onOpen }: { report: Report; onOpen?: (target: Target) => void }) {
  const { currency, fx_warnings } = report;
  // An account that is part of another one stands under it.
  const rows = (lines: Report["assets"]) =>
    nested(lines, (line) => line.account_id, (line) => line.parent_id).map(([line, depth]) => ({
      ...accountRow(line, currency, fx_warnings),
      depth,
      onOpen: onOpen && (() => onOpen(balanceLine(line, report.as_of_date))),
    }));
  return (
    <div className="space-y-4">
      <p className="flex flex-wrap items-center gap-2 text-sm text-content-muted">
        At the end of {day(report.as_of_date)}, in {currency}
        {report.is_balanced ? (
          <span className="badge-success">Balanced</span>
        ) : (
          <>
            <span className="badge-error">Off by {money(report.equation_delta, currency)}</span>
            {onOpen && (
              <button type="button" onClick={() => onOpen(causes(report.as_of_date))} className="font-medium text-accent hover:underline">
                Why it is off
              </button>
            )}
          </>
        )}
      </p>
      {onOpen && !report.is_balanced && (
        <p className="text-sm text-content-muted">
          Some entries have debits and credits that differ. Reading a file of one of them again, on the Files page, works
          the books out anew.
        </p>
      )}
      <Warnings messages={fx_warnings.map((each) => each.message)} />
      {!report.include_restricted && (
        <p className="text-sm text-content-muted">
          Restricted and illiquid holdings are left out, with what is owed on them.
        </p>
      )}
      <Section
        title="Assets"
        currency={currency}
        rows={rows(report.assets)}
        total={{ label: "Total assets", amount: report.total_assets }}
      />
      {Number(report.restricted_assets) !== 0 && (
        <p className="text-sm text-content-muted">
          Of the assets, {money(report.restricted_assets, currency)} is restricted or illiquid. Net worth without it, and
          without what is owed on it:{" "}
          {money(report.net_assets_without_restricted, currency)}.
        </p>
      )}
      <Section
        title="Liabilities"
        currency={currency}
        rows={rows(report.liabilities)}
        total={{ label: "Total liabilities", amount: report.total_liabilities }}
      />
      <Section
        title="Equity"
        currency={currency}
        rows={rows(report.equity)}
        total={{ label: "Total equity", amount: report.total_equity }}
      />
      <Section
        title="Earned, holdings and exchange rates"
        currency={currency}
        rows={[
          { key: "income", label: "Net income", amount: report.net_income },
          { key: "investment", label: "Holdings above what was paid for them", amount: report.investment_gain_loss },
          {
            key: "typed",
            label: report.include_restricted ? "Typed values, less what is typed as owed" : "Typed values and what is left out",
            amount: report.valuation_adjustment,
          },
          { key: "unrealized", label: "Unrealized exchange gain or loss", amount: report.unrealized_fx_gain_loss },
          { key: "translation", label: "Translation adjustment", amount: report.cta_adjustment },
        ]}
      />
      <p className="text-xs text-content-muted">
        Assets = liabilities + equity + net income + holdings above what was paid for them + typed values + unrealized
        exchange gain or loss + translation adjustment.
      </p>
    </div>
  );
}
