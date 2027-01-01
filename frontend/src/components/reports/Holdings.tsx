import { useTranslations } from "next-intl";

import type { Holdings as Report } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, plain } from "@/lib/format";
import { useNames } from "@/lib/names";

import { holdingLine, type Target } from "./lines";
import { Section, Warnings, type Row } from "./Section";

function useHoldingRow(base: string) {
  const t = useTranslations("statements.holdings");
  const { day } = useDates();
  return (of: Report["holdings"][number]): Row => {
    const units = of.units === null ? "" : t("units", { units: plain(of.units) });
    const price =
      of.price === null ? "" : t("price", { price: plain(of.price), currency: of.currency, day: day(of.price_date) });
    return {
      key: `${of.account_id} ${of.symbol ?? of.name} ${of.currency}`,
      label: [of.symbol, of.name, units, price].filter(Boolean).join(" · "),
      amount: of.amount ?? "0",
      native: of.currency !== base && of.value !== null ? { amount: of.value, currency: of.currency } : undefined,
      unrated: of.value !== null && of.amount === null,
      unvalued: of.value === null,
      toConfirm: !of.confirmed,
    };
  };
}

export function Holdings({ report, onOpen }: { report: Report; onOpen?: (target: Target) => void }) {
  const { currency, holdings } = report;
  const accounts = [...new Set(holdings.map((of) => of.account))];
  const t = useTranslations("statements");
  const { day } = useDates();
  const row = useHoldingRow(currency);
  const names = useNames();
  const behind = (of: Report["holdings"][number]) =>
    holdingLine(of, report.as_of_date, (security) => t("holdings.line", { security, account: names.account(of.account) }));
  return (
    <div className="space-y-4">
      <p className="text-sm text-content-muted">
        {t("atEndIn", { day: day(report.as_of_date), currency })}
      </p>
      <Warnings messages={report.fx_warnings.map((each) => each.message)} />
      {accounts.length === 0 && <p className="text-sm text-content-muted">{t("holdings.empty")}</p>}
      {accounts.map((account) => (
        <Section
          key={account}
          title={names.account(account)}
          currency={currency}
          rows={holdings
            .filter((of) => of.account === account)
            .map((of) => ({ ...row(of), onOpen: onOpen && (() => onOpen(behind(of))) }))}
        />
      ))}
      {accounts.length > 0 && (
        <p className="card flex justify-between gap-3 px-4 py-2 text-sm font-semibold">
          <span>{t("holdings.total")}</span>
          <span className="tabular-nums">{money(report.total, currency)}</span>
        </p>
      )}
    </div>
  );
}
