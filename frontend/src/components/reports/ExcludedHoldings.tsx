// What a figure without the restricted leaves out: each class with its amount, and what is owed on it.

import { useTranslations } from "next-intl";

import type { BalanceSheet } from "@/lib/api/queries";
import { useAssetWords } from "@/lib/assetClasses";
import { money } from "@/lib/format";

type Row = NonNullable<BalanceSheet["excluded_holdings"]>[number];

export function ExcludedHoldings({ rows, currency }: { rows?: Row[]; currency: string }) {
  const t = useTranslations("statements");
  const { assetClass } = useAssetWords();
  if (!rows?.length) return null;

  function text(row: Row) {
    const name = assetClass(row.asset_class);
    if (row.net_worth === null || row.total_liabilities === null) {
      const gaps = (row.without_rate ?? [])
        .map((of) => t("leftOut.gap", { from: of, to: currency }))
        .join(t("separator"));
      return t("leftOut.notAvailable", { name, gaps });
    }
    const amount = money(row.net_worth, currency);
    if (Number(row.total_liabilities) === 0) return t("leftOut.amount", { name, amount });
    return t("leftOut.net", { name, amount, owed: money(row.total_liabilities, currency) });
  }

  return (
    <div role="note" aria-label={t("leftOut.name")} className="text-sm text-content-muted">
      <p>{t("leftOut.heading")}</p>
      <ul className="mt-0.5 space-y-0.5">
        {rows.map((row) => (
          <li key={row.asset_class}>{text(row)}</li>
        ))}
      </ul>
    </div>
  );
}
