// What net worth is made of. A liability is below zero, so the rows add up to net worth.

import { useNames } from "@/lib/names";
import { useTranslations } from "next-intl";

import { ExcludedHoldings } from "@/components/reports/ExcludedHoldings";
import type { Target } from "@/components/reports/lines";
import type { Allocation as Report } from "@/lib/api/queries";
import { useAssetWords } from "@/lib/assetClasses";
import { money } from "@/lib/format";

interface Props {
  report: Report;
  include: boolean; // as chosen: the figures follow when the server answers
  onInclude: (include: boolean) => void;
  /** A thing that a row is made of was chosen: what is behind it. */
  onOpen: (target: Target) => void;
}

export function Allocation({ report, include, onInclude, onOpen }: Props) {
  const names = useNames();
  const t = useTranslations("wealth.allocation");
  const { assetClass, liquidity } = useAssetWords();
  const { currency, rows } = report;
  // A thing of a row is a line of the balance sheet of the day: what is behind it there is behind it here.
  const behind = (of: Report["rows"][number]["lines"][number], held: string): Target => ({
    name: of.name,
    path: "/reports/balance-sheet/entries",
    query: { account_id: of.account_id, currency: held, holdings: of.holdings, as_of_date: report.as_of_date },
  });
  return (
    <section aria-label={t("label")} className="card">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2 text-sm">
        <h2 className="font-semibold">{t("title", { currency })}</h2>
        <label className="flex items-center gap-2 text-content-muted">
          <input type="checkbox" checked={include} onChange={(e) => onInclude(e.target.checked)} />
          {t("include")}
        </label>
      </div>
      {rows.length === 0 && <p className="px-4 py-2 text-sm text-content-muted">{t("empty")}</p>}
      <ul className="divide-y">
        {rows.map((row) => (
          <li key={`${row.asset_class} ${row.liquidity} ${row.source_currency}`} className="space-y-1 px-4 py-3 text-sm">
            <p className="flex items-start justify-between gap-3">
              <span className="min-w-0 break-words">
                <span className="font-medium">{assetClass(row.asset_class)}</span>
                <span className="block text-xs text-content-muted">
                  {[liquidity(row.liquidity), row.source_currency].filter(Boolean).join(" · ")}
                  {row.lines.map((of) => (
                    <span key={`${of.account_id} ${of.holdings}`}>
                      {" · "}
                      <button
                        type="button"
                        onClick={() => onOpen(behind(of, row.source_currency))}
                        aria-label={t("behind", { name: names.account(of.name) })}
                        className="text-left text-accent hover:underline"
                      >
                        {names.account(of.name)}
                      </button>
                    </span>
                  ))}
                </span>
              </span>
              <span className="shrink-0 text-right tabular-nums">
                {money(row.value, currency)}
                {row.percent !== null && <span className="block text-xs text-content-muted">{row.percent}%</span>}
              </span>
            </p>
            {row.percent !== null && (
              <div className="h-1.5 overflow-hidden rounded-full bg-surface-muted" aria-hidden="true">
                <div
                  className={`h-full ${Number(row.value) < 0 ? "bg-status-error" : "bg-accent"}`}
                  style={{ width: `${Math.min(100, Math.abs(Number(row.percent)))}%` }}
                />
              </div>
            )}
          </li>
        ))}
      </ul>
      <p className="flex justify-between gap-3 border-t px-4 py-2 text-sm font-semibold">
        <span>{report.include_restricted ? t("netWorth") : t("liquidNetWorth")}</span>
        <span className="tabular-nums">{money(report.net_worth, currency)}</span>
      </p>
      {!report.include_restricted && !!report.excluded_holdings?.length && (
        <div className="border-t px-4 py-2">
          <ExcludedHoldings rows={report.excluded_holdings} currency={currency} />
        </div>
      )}
    </section>
  );
}
