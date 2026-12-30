"use client";

import { useState } from "react";

import { Behind } from "@/app/(app)/Behind";
import { Allocation } from "@/components/portfolio/Allocation";
import { Dividends } from "@/components/portfolio/Dividends";
import { Gains } from "@/components/portfolio/Gains";
import { Performance } from "@/components/portfolio/Performance";
import { Shares } from "@/components/portfolio/Shares";
import { Trades } from "@/components/portfolio/Trades";
import type { Target } from "@/components/reports/lines";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  useAccounts,
  useAllocation,
  useDeleteTrade,
  useDeleteWithheld,
  useDividends,
  useFetchPrices,
  useHoldings,
  usePerformance,
  useRecordDividend,
  useSavePrice,
  useSaveTrade,
  useSaveWithheld,
  useSetMethod,
  useTrades,
} from "@/lib/api/queries";
import { day } from "@/lib/format";
import { iso } from "@/lib/period";

export default function PortfolioPage() {
  const [include, setInclude] = useState(true);
  // The thing of the allocation whose entries are looked at.
  const [target, setTarget] = useState<Target>();
  // The day that the page is of; none is today.
  const [chosen, setChosen] = useState("");
  const [showDisposed, setShowDisposed] = useState(false);
  const asOf = chosen || iso(new Date());
  const allocation = useAllocation(asOf, include);
  const holdings = useHoldings(asOf, undefined, showDisposed);
  const performance = usePerformance(asOf);
  const price = useSavePrice();
  const fetching = useFetchPrices();
  const trades = useTrades(asOf);
  const accounts = useAccounts();
  const addTrade = useSaveTrade();
  const removeTrade = useDeleteTrade();
  const method = useSetMethod();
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
    save.error ??
    remove.error ??
    record.error;

  function confirmTradeDelete(trade: { id: string; symbol: string; day: string }) {
    const of = `${trade.symbol} of ${day(trade.day)}`;
    if (window.confirm(`Delete the trade of ${of}? The lots and the gains are worked out again without it.`))
      removeTrade.mutate(trade.id);
  }
  function confirmWithheldRemoval(id: string, of: string, recorded: boolean) {
    const asked = recorded ? `Delete the dividend of ${of}?` : `Remove what you said of ${of}?`;
    if (window.confirm(`${asked} Your books and reports are worked out again without it.`)) remove.mutate(id);
  }
  return (
    <>
      <div className="space-y-4">
        <PageHeader title="Portfolio" description="What you have is made of, what your investments have gained and returned, and what they pay." />
        {error && <ErrorAlert message={error.message} />}
        <div className="flex flex-wrap items-end gap-3 text-sm">
          <label className="grid gap-1">
            <span className="text-xs text-content-muted">As of</span>
            <input type="date" className="input py-1" value={asOf} onChange={(event) => setChosen(event.target.value)} />
          </label>
          {chosen && (
            <button type="button" className="btn-secondary py-1" onClick={() => setChosen("")}>
              Today
            </button>
          )}
          <label className="flex items-center gap-2 py-1">
            <input type="checkbox" checked={showDisposed} onChange={(event) => setShowDisposed(event.target.checked)} />
            Show disposed
          </label>
          {!!holdings.data?.holdings.length && (
            <button type="button" className="btn-secondary py-1" disabled={fetching.isPending} onClick={() => fetching.mutate()}>
              {fetching.isPending ? "Asking the market…" : "Refresh market prices"}
            </button>
          )}
        </div>
        {fetching.data && (
          <p role="status" className="text-sm text-content-muted">
            Prices fetched: {fetching.data.items.length}.
            {fetching.data.not_found.length > 0 &&
              ` The market gave none for ${fetching.data.not_found.join(", ")}: state one under Unrealized gain.`}
          </p>
        )}
        {allocation.data ? (
          <Allocation report={allocation.data} include={include} onInclude={setInclude} onOpen={setTarget} />
        ) : (
          !error && <Loading label="Loading the allocation" />
        )}
        {holdings.data ? (
          <Gains
            report={holdings.data}
            lots={trades.data?.lots ?? []}
            sold={trades.data?.sold ?? []}
            showDisposed={showDisposed}
            disabled={price.isPending}
            onPrice={(said, saved) => price.mutate(said, { onSuccess: saved })}
          />
        ) : (
          !error && <Loading label="Loading the holdings" />
        )}
        {holdings.data && (
          <div className="grid gap-4 md:grid-cols-2">
            <Shares
              title="Holdings by sector"
              unnamed="Unclassified sector"
              shares={holdings.data.by_sector}
              currency={holdings.data.currency}
            />
            <Shares
              title="Holdings by geography"
              unnamed="Unclassified geography"
              shares={holdings.data.by_geography}
              currency={holdings.data.currency}
            />
          </div>
        )}
        {performance.data ? (
          <Performance report={performance.data} />
        ) : (
          !error && <Loading label="Loading the performance" />
        )}
        {trades.data ? (
          <Trades
            trades={trades.data}
            accounts={accounts.data ?? []}
            disabled={addTrade.isPending || removeTrade.isPending || method.isPending}
            onSave={(trade, saved) => addTrade.mutate(trade, { onSuccess: saved })}
            onDelete={confirmTradeDelete}
            onMethod={(symbol, chosen) => method.mutate({ symbol, method: chosen })}
          />
        ) : (
          !error && <Loading label="Loading the trades" />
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
          !error && <Loading label="Loading the dividends" />
        )}
      </div>
      {/* Outside `space-y`, whose margin would push the panel down from the top of the window. */}
      {target && <Behind target={target} onClose={() => setTarget(undefined)} />}
    </>
  );
}
