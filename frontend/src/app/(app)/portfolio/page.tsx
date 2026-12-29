"use client";

import { useState } from "react";

import { Allocation } from "@/components/portfolio/Allocation";
import { Dividends } from "@/components/portfolio/Dividends";
import { Gains } from "@/components/portfolio/Gains";
import { Trades } from "@/components/portfolio/Trades";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  useAllocation,
  useDeleteTrade,
  useDeleteWithheld,
  useDividends,
  useHoldings,
  useSavePrice,
  useSaveTrade,
  useSaveWithheld,
  useTrades,
} from "@/lib/api/queries";
import { iso } from "@/lib/period";

export default function PortfolioPage() {
  const [include, setInclude] = useState(true);
  const today = iso(new Date());
  const allocation = useAllocation(today, include);
  const holdings = useHoldings(today);
  const price = useSavePrice();
  const trades = useTrades();
  const addTrade = useSaveTrade();
  const removeTrade = useDeleteTrade();
  const dividends = useDividends();
  const save = useSaveWithheld();
  const remove = useDeleteWithheld();
  const error =
    allocation.error ??
    holdings.error ??
    trades.error ??
    dividends.error ??
    price.error ??
    addTrade.error ??
    removeTrade.error ??
    save.error ??
    remove.error;
  return (
    <div className="space-y-4">
      <PageHeader title="Portfolio" description="What you have is made of, what your investments have gained and what they pay." />
      {error && <ErrorAlert message={error.message} />}
      {allocation.data ? (
        <Allocation report={allocation.data} include={include} onInclude={setInclude} />
      ) : (
        !error && <Loading label="Loading the allocation" />
      )}
      {holdings.data ? (
        <Gains
          report={holdings.data}
          disabled={price.isPending}
          onPrice={(said, saved) => price.mutate(said, { onSuccess: saved })}
        />
      ) : (
        !error && <Loading label="Loading the holdings" />
      )}
      {trades.data ? (
        <Trades
          trades={trades.data}
          disabled={addTrade.isPending || removeTrade.isPending}
          onSave={(trade, saved) => addTrade.mutate(trade, { onSuccess: saved })}
          onDelete={(id) => removeTrade.mutate(id)}
        />
      ) : (
        !error && <Loading label="Loading the trades" />
      )}
      {dividends.data ? (
        <Dividends
          items={dividends.data}
          disabled={save.isPending || remove.isPending}
          onSave={(withheld) => save.mutate(withheld)}
          onDelete={(id) => remove.mutate(id)}
        />
      ) : (
        !error && <Loading label="Loading the dividends" />
      )}
    </div>
  );
}
