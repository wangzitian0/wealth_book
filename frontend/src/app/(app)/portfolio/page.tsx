"use client";

import { Dividends } from "@/components/portfolio/Dividends";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useDeleteWithheld, useDividends, useSaveWithheld } from "@/lib/api/queries";

export default function PortfolioPage() {
  const dividends = useDividends();
  const save = useSaveWithheld();
  const remove = useDeleteWithheld();
  const error = dividends.error ?? save.error ?? remove.error;
  return (
    <div className="space-y-4">
      <PageHeader title="Portfolio" description="What your investments pay. What they are worth is in the reports." />
      {error && <ErrorAlert message={error.message} />}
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
