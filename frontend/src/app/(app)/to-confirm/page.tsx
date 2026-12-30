"use client";

import { PointList } from "@/components/books/ToConfirm";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  inProgress,
  useAnswerFile,
  useCategories,
  useFiles,
  useFileTargets,
  useSay,
  useToConfirm,
} from "@/lib/api/queries";
import { useAskAbout } from "@/lib/ask";

export default function ToConfirmPage() {
  const files = useFiles();
  const points = useToConfirm();
  const categories = useCategories();
  const say = useSay();
  const ask = useAskAbout();
  const accounts = useFileTargets();
  const answer = useAnswerFile();
  const error = points.error ?? categories.error ?? accounts.error ?? say.error ?? answer.error;

  function paidBy(fileId: string, account_id: string) {
    answer.mutate({ fileId, said: { account_id } });
  }
  return (
    <div className="space-y-4">
      <PageHeader title="To confirm" description="What your files do not say, the most money first." />
      {files.data?.some(inProgress) && (
        <p role="status" className="alert-warning">
          Some files are still being read. This list can still change.
        </p>
      )}
      {error && <ErrorAlert message={error.message} />}
      {points.data?.length === 0 && (
        <p className="card p-8 text-center text-sm text-content-muted">Nothing is open.</p>
      )}
      {points.data && categories.data ? (
        points.data.length > 0 && (
          <PointList
            label="To confirm"
            points={points.data}
            categories={categories.data}
            disabled={say.isPending}
            onSay={(words, saved) => say.mutate(words, { onSuccess: saved })}
            onAsk={ask}
            paidFrom={{ accounts: accounts.data ?? [], onPaid: paidBy }}
          />
        )
      ) : (
        !error && <Loading label="Loading the list" />
      )}
    </div>
  );
}
