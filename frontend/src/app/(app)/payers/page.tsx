"use client";

import { JudgeAgain } from "@/components/books/JudgeAgain";
import { PointList } from "@/components/books/ToConfirm";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useCategories, useJudgeAgain, useJudging, usePayers, useSay, useSettings } from "@/lib/api/queries";
import { useAskAbout } from "@/lib/ask";

export default function PayersPage() {
  const payers = usePayers();
  const categories = useCategories();
  const say = useSay();
  const ask = useAskAbout();
  const settings = useSettings();
  const judging = useJudging();
  const again = useJudgeAgain();
  const error = payers.error ?? categories.error ?? say.error ?? again.error;
  return (
    <div className="space-y-4">
      <PageHeader title="Payers" description="Who your money came from and went to, and what each one is." />
      {error && <ErrorAlert message={error.message} />}
      {!!payers.data?.length && settings.data?.ai_classification && judging.data && (
        <JudgeAgain judging={judging.data} asked={again.isSuccess} asking={again.isPending} onAsk={() => again.mutate()} />
      )}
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
