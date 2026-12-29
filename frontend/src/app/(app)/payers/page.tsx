"use client";

import { PointList } from "@/components/books/ToConfirm";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useCategories, usePayers, useSay } from "@/lib/api/queries";
import { useAskAbout } from "@/lib/ask";

export default function PayersPage() {
  const payers = usePayers();
  const categories = useCategories();
  const say = useSay();
  const ask = useAskAbout();
  const error = payers.error ?? categories.error ?? say.error;
  return (
    <div className="space-y-4">
      <PageHeader title="Payers" description="Who your money came from and went to, and what each one is." />
      {error && <ErrorAlert message={error.message} />}
      {payers.data?.length === 0 && <p className="card p-8 text-center text-sm text-content-muted">No payers yet.</p>}
      {payers.data && categories.data ? (
        payers.data.length > 0 && (
          <PointList
            label="Payers"
            points={payers.data}
            categories={categories.data}
            disabled={say.isPending}
            onSay={(words, saved) => say.mutate(words, { onSuccess: saved })}
            onAsk={ask}
          />
        )
      ) : (
        !error && <Loading label="Loading the payers" />
      )}
    </div>
  );
}
