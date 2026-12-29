"use client";

import { Dividends } from "@/components/portfolio/Dividends";
import { Gains } from "@/components/portfolio/Gains";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useDeleteWithheld, useDividends, useHoldings, useSavePrice, useSaveWithheld } from "@/lib/api/queries";
import { iso } from "@/lib/period";

export default function PortfolioPage() {
  const holdings = useHoldings(iso(new Date()));
  const price = useSavePrice();
  const dividends = useDividends();
  const save = useSaveWithheld();
  const remove = useDeleteWithheld();
  const error = holdings.error ?? dividends.error ?? price.error ?? save.error ?? remove.error;
  return (
    <div className="space-y-4">
      <PageHeader title="Portfolio" description="What your investments have gained and what they pay." />
      {error && <ErrorAlert message={error.message} />}
      {holdings.data ? (
        <Gains
          report={holdings.data}
          disabled={price.isPending}
          onPrice={(said, saved) => price.mutate(said, { onSuccess: saved })}
        />
      ) : (
        !error && <Loading label="Loading the holdings" />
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
