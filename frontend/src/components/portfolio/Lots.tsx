// The lots of one security: those that are open, purchase by purchase, and what each sale took.

import { useTranslations } from "next-intl";

import type { TradeList } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, plain, signed } from "@/lib/format";

interface Props {
  symbol: string;
  lots: TradeList["lots"];
  sold: TradeList["sold"];
}

export function Lots({ symbol, lots, sold }: Props) {
  const t = useTranslations("wealth.lots");
  const dates = useDates();
  const name = symbol.toUpperCase();
  const open = lots.filter((of) => of.symbol === name);
  const disposed = sold.filter((of) => of.symbol === name);
  if (open.length === 0 && disposed.length === 0) return null;
  return (
    <details className="text-xs">
      <summary className="cursor-pointer text-accent">{t("of", { symbol })}</summary>
      {open.length > 0 && (
        <ul aria-label={t("open", { symbol })} className="mt-1 space-y-1">
          {open.map((of, at) => (
            <li key={at} className="flex justify-between gap-3">
              <span>{t("bought", { day: dates.day(of.day), units: plain(of.units) })}</span>
              <span className="tabular-nums">{t("cost", { amount: money(of.cost, of.currency) })}</span>
            </li>
          ))}
        </ul>
      )}
      {disposed.length > 0 && (
        <ul aria-label={t("disposed", { symbol })} className="mt-2 space-y-1">
          {disposed.map((of, at) => (
            <li key={at} className="flex flex-wrap justify-between gap-x-3">
              <span>
                {t("sold", { day: dates.day(of.sold), units: plain(of.units) })}
                {of.acquired !== null && t("held", { day: dates.day(of.acquired), days: of.days! })}
              </span>
              <span className="tabular-nums">
                {of.cost === null || of.gain === null
                  ? t("costUnknown", { proceeds: money(of.proceeds, of.currency) })
                  : t("result", {
                      cost: money(of.cost, of.currency),
                      proceeds: money(of.proceeds, of.currency),
                      gain: signed(of.gain, of.currency),
                    })}
              </span>
            </li>
          ))}
        </ul>
      )}
    </details>
  );
}
