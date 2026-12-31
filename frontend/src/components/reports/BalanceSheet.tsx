import { useTranslations } from "next-intl";

import type { BalanceSheet as Report } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";
import { nested } from "@/lib/nested";

import { ExcludedHoldings } from "./ExcludedHoldings";
import { balanceLine, causes, type Target } from "./lines";
import { Section, useAccountRow, Warnings } from "./Section";

/** Without `onOpen`, as in a frozen package, a line opens nothing. */
export function BalanceSheet({ report, onOpen }: { report: Report; onOpen?: (target: Target) => void }) {
  const { currency, fx_warnings } = report;
  const t = useTranslations("statements");
  const { day } = useDates();
  const accountRow = useAccountRow(currency, fx_warnings);
  // An account that is part of another one stands under it.
  const rows = (lines: Report["assets"]) =>
    nested(lines, (line) => line.account_id, (line) => line.parent_id).map(([line, depth]) => ({
      ...accountRow(line),
      depth,
      onOpen: onOpen && (() => onOpen(balanceLine(line, report.as_of_date))),
    }));
  return (
    <div className="space-y-4">
      <p className="flex flex-wrap items-center gap-2 text-sm text-content-muted">
        {t("atEndIn", { day: day(report.as_of_date), currency })}
        {report.is_balanced ? (
          <span className="badge-success">{t("sheet.balanced")}</span>
        ) : (
          <>
            <span className="badge-error">{t("sheet.offBy", { amount: money(report.equation_delta, currency) })}</span>
            {onOpen && (
              <button
                type="button"
                onClick={() => onOpen(causes(report.as_of_date, t("balanceSheet.difference")))}
                className="font-medium text-accent hover:underline"
              >
                {t("whyOff")}
              </button>
            )}
          </>
        )}
      </p>
      {onOpen && !report.is_balanced && (
        <p className="text-sm text-content-muted">{t("sheet.unequal")}</p>
      )}
      <Warnings messages={fx_warnings.map((each) => each.message)} />
      <ExcludedHoldings rows={report.excluded_holdings} currency={currency} />
      <Section
        title={t("sheet.assets")}
        currency={currency}
        rows={rows(report.assets)}
        total={{ label: t("totalAssets"), amount: report.total_assets }}
      />
      {Number(report.restricted_assets) !== 0 && (
        <p className="text-sm text-content-muted">
          {t("restrictedPart", {
            amount: money(report.restricted_assets, currency),
            net: money(report.net_assets_without_restricted, currency),
          })}
        </p>
      )}
      <Section
        title={t("sheet.liabilities")}
        currency={currency}
        rows={rows(report.liabilities)}
        total={{ label: t("totalLiabilities"), amount: report.total_liabilities }}
      />
      <Section
        title={t("sheet.equity")}
        currency={currency}
        rows={rows(report.equity)}
        total={{ label: t("sheet.totalEquity"), amount: report.total_equity }}
      />
      <Section
        title={t("sheet.earned")}
        currency={currency}
        rows={[
          { key: "income", label: t("netProfit"), amount: report.net_income },
          { key: "statements", label: t("sheet.statementDifference"), amount: report.statement_difference ?? "0" },
          { key: "investment", label: t("sheet.investment"), amount: report.investment_gain_loss },
          {
            key: "typed",
            label: report.include_restricted ? t("sheet.typedLessOwed") : t("sheet.typed"),
            amount: report.valuation_adjustment,
          },
          { key: "unrealized", label: t("sheet.unrealized"), amount: report.unrealized_fx_gain_loss },
          { key: "translation", label: t("sheet.translation"), amount: report.cta_adjustment },
        ]}
      />
      <p className="text-xs text-content-muted">{t("sheet.equation")}</p>
    </div>
  );
}
