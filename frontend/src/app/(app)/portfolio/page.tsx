"use client";

import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense, useState } from "react";

import { Behind } from "@/app/(app)/Behind";
import { Allocation } from "@/components/portfolio/Allocation";
import { Dividends } from "@/components/portfolio/Dividends";
import { Gains } from "@/components/portfolio/Gains";
import { Performance } from "@/components/portfolio/Performance";
import { Shares } from "@/components/portfolio/Shares";
import { Trades } from "@/components/portfolio/Trades";
import { CurrencyChoice } from "@/components/reports/CurrencyChoice";
import type { Target } from "@/components/reports/lines";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  useAccounts,
  useAllocation,
  useCurrencies,
  useDeleteTrade,
  useSayPayment,
  useDeleteWithheld,
  useDividends,
  useFetchPrices,
  useHoldings,
  usePerformance,
  useRecordDividend,
  useSavePrice,
  useSaveTrade,
  useSaveWithheld,
  useSettings,
  useSetMethod,
  useTrades,
} from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { iso } from "@/lib/period";

function Portfolio() {
  const t = useTranslations("wealth.portfolio");
  const dates = useDates();
  const [include, setInclude] = useState(true);
  // The thing of the allocation whose entries are looked at.
  const [target, setTarget] = useState<Target>();
  // A link names the day and the currency: an answer of the chat does.
  const params = useSearchParams();
  // The day that the page is of; none is today.
  const [chosen, setChosen] = useState(params.get("end") ?? "");
  // That the holdings are read in; none is the base currency.
  const [currency, setCurrency] = useState(params.get("currency") ?? undefined);
  const base = useSettings().data?.base_currency;
  const currencies = useCurrencies().data;
  const [showDisposed, setShowDisposed] = useState(false);
  const asOf = chosen || iso(new Date());
  const allocation = useAllocation(asOf, include);
  const holdings = useHoldings(asOf, currency, showDisposed);
  const performance = usePerformance(asOf);
  const price = useSavePrice();
  const fetching = useFetchPrices();
  const trades = useTrades(asOf);
  const accounts = useAccounts();
  const addTrade = useSaveTrade();
  const removeTrade = useDeleteTrade();
  const method = useSetMethod();
  const payment = useSayPayment();
  const dividends = useDividends();
  const save = useSaveWithheld();
  const remove = useDeleteWithheld();
  const record = useRecordDividend();
  const error =
    allocation.error ??
    holdings.error ??
    performance.error ??
    trades.error ??
    dividends.error ??
    price.error ??
    fetching.error ??
    addTrade.error ??
    removeTrade.error ??
    method.error ??
    payment.error ??
    save.error ??
    remove.error ??
    record.error;

  function confirmTradeDelete(trade: { id: string; symbol: string; day: string }) {
    if (window.confirm(t("confirmTradeDelete", { symbol: trade.symbol, day: dates.day(trade.day) })))
      removeTrade.mutate(trade.id);
  }
  function confirmWithheldRemoval(id: string, of: string, recorded: boolean) {
    if (window.confirm(t(recorded ? "confirmDividendDelete" : "confirmSaidRemoval", { of }))) remove.mutate(id);
  }
  return (
    <>
      <div className="space-y-4">
        <PageHeader title={t("title")} description={t("description")} />
        {error && <ErrorAlert message={error.message} />}
        <div className="flex flex-wrap items-end gap-3 text-sm">
          <label className="grid gap-1">
            <span className="text-xs text-content-muted">{t("asOf")}</span>
            <input type="date" className="input py-1" value={asOf} onChange={(event) => setChosen(event.target.value)} />
          </label>
          {chosen && (
            <button type="button" className="btn-secondary py-1" onClick={() => setChosen("")}>
              {t("today")}
            </button>
          )}
          <label className="flex items-center gap-2 py-1">
            <input type="checkbox" checked={showDisposed} onChange={(event) => setShowDisposed(event.target.checked)} />
            {t("showDisposed")}
          </label>
          {!!holdings.data?.holdings.length && (
            <button type="button" className="btn-secondary py-1" disabled={fetching.isPending} onClick={() => fetching.mutate()}>
              {fetching.isPending ? t("asking") : t("refresh")}
            </button>
          )}
        </div>
        {fetching.data && (
          <p role="status" className="text-sm text-content-muted">
            {t("fetched", { count: fetching.data.items.length })}
            {fetching.data.not_found.length > 0 && t("notFound", { symbols: fetching.data.not_found.join(", ") })}
          </p>
        )}
        {allocation.data ? (
          <Allocation report={allocation.data} include={include} onInclude={setInclude} onOpen={setTarget} />
        ) : (
          !error && <Loading label={t("loadingAllocation")} />
        )}
        {holdings.data ? (
          <Gains
            report={holdings.data}
            lots={trades.data?.lots ?? []}
            sold={trades.data?.sold ?? []}
            showDisposed={showDisposed}
            disabled={price.isPending}
            onPrice={(said, saved) => price.mutate(said, { onSuccess: saved })}
            onOpen={setTarget}
            currencyChoice={
              base &&
              currencies && <CurrencyChoice base={base} chosen={currency} currencies={currencies} onChoose={setCurrency} />
            }
          />
        ) : (
          !error && <Loading label={t("loadingHoldings")} />
        )}
        {holdings.data && (
          <div className="grid gap-4 md:grid-cols-2">
            <Shares
              title={t("bySector")}
              unnamed={t("noSector")}
              shares={holdings.data.by_sector}
              currency={holdings.data.currency}
            />
            <Shares
              title={t("byGeography")}
              unnamed={t("noGeography")}
              shares={holdings.data.by_geography}
              currency={holdings.data.currency}
            />
          </div>
        )}
        {performance.data ? (
          <Performance report={performance.data} />
        ) : (
          !error && <Loading label={t("loadingPerformance")} />
        )}
        {trades.data ? (
          <Trades
            trades={trades.data}
            accounts={accounts.data ?? []}
            disabled={addTrade.isPending || removeTrade.isPending || method.isPending || payment.isPending}
            onSave={(trade, saved) => addTrade.mutate(trade, { onSuccess: saved })}
            onDelete={confirmTradeDelete}
            onMethod={(symbol, chosen) => method.mutate({ symbol, method: chosen })}
            onPayment={(trade, entry_id, same) => payment.mutate({ trade, entry_id, same })}
          />
        ) : (
          !error && <Loading label={t("loadingTrades")} />
        )}
        {dividends.data ? (
          <Dividends
            items={dividends.data}
            securities={[
              ...new Set([
                ...(holdings.data?.holdings.map((of) => of.symbol || of.name) ?? []),
                ...(trades.data?.items.map((of) => of.symbol) ?? []),
              ]),
            ]
              .filter((of) => of !== null)
              .sort()}
            accounts={accounts.data ?? []}
            disabled={save.isPending || remove.isPending || record.isPending}
            onRecord={(dividend, saved) => record.mutate(dividend, { onSuccess: saved })}
            onSave={(withheld) => save.mutate(withheld)}
            onDelete={confirmWithheldRemoval}
          />
        ) : (
          !error && <Loading label={t("loadingDividends")} />
        )}
      </div>
      {/* Outside `space-y`, whose margin would push the panel down from the top of the window. */}
      {target && <Behind target={target} onClose={() => setTarget(undefined)} />}
    </>
  );
}

export default function PortfolioPage() {
  return (
    <Suspense>
      <Portfolio />
    </Suspense>
  );
}
