"use client";

// 要你处理: the statements that are missing, what the books ask of the person, most money first, and all the payers.

import Link from "next/link";

import { JudgeAgain } from "@/components/books/JudgeAgain";
import { PointList } from "@/components/books/ToConfirm";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  useAnswerFile,
  useCategories,
  useCoverage,
  useFiles,
  useFileTargets,
  useJudgeAgain,
  useJudging,
  usePayers,
  useSay,
  useSettings,
  useToConfirm,
} from "@/lib/api/queries";
import { useAskAbout } from "@/lib/ask";
import { monthsText } from "@/lib/coverage";
import { missingStatements } from "@/lib/todo";

export default function TodoPage() {
  const files = useFiles();
  const points = useToConfirm();
  const payers = usePayers();
  const categories = useCategories();
  const coverage = useCoverage();
  const settings = useSettings();
  const judging = useJudging();
  const again = useJudgeAgain();
  const say = useSay();
  const ask = useAskAbout();
  const accounts = useFileTargets();
  const answer = useAnswerFile();
  const error =
    points.error ?? payers.error ?? categories.error ?? coverage.error ?? accounts.error ?? say.error ?? answer.error ?? again.error;

  const onSay = (words: Parameters<typeof say.mutate>[0], saved: () => void) => say.mutate(words, { onSuccess: saved });
  const paidFrom = {
    accounts: accounts.data ?? [],
    onPaid: (fileId: string, account_id: string) => answer.mutate({ fileId, said: { account_id } }),
  };
  const missing = missingStatements(coverage.data?.items ?? []);
  const nothing = points.data?.length === 0 && missing.length === 0;
  return (
    <div className="space-y-4">
      <PageHeader title="要你处理" description="按涉及金额排。处理完的会自动消失，不处理也能看报表。" />
      {files.data?.some((of) => of.stage === "uploaded" || of.stage === "reading") && (
        <p role="status" className="alert-warning">
          还有文件在读，这个清单还会变。
        </p>
      )}
      {error && <ErrorAlert message={error.message} />}
      {(!points.data || !categories.data) && !error && <Loading label="正在读取" />}
      {nothing && <p className="card p-8 text-center text-sm text-content-muted">没有要你处理的事了。</p>}
      {missing.length > 0 && (
        <section aria-label="缺账单" className="card space-y-2 p-4 text-sm">
          <h2 className="font-semibold">缺 {missing.reduce((sum, of) => sum + of.months.length, 0)} 份账单</h2>
          <ul className="space-y-1">
            {missing.map((of) => (
              <li key={of.account_id} className="break-words">
                {of.name}：{monthsText(of.months)}
              </li>
            ))}
          </ul>
          <p className="text-xs text-content-muted">缺账单的月份里，对不上的钱记在“未说明”里。</p>
          <Link href="/files" className="btn-primary inline-block text-sm">
            补账单
          </Link>
        </section>
      )}
      {!!points.data?.length && categories.data && (
        <PointList
          label="要你处理"
          points={points.data}
          categories={categories.data}
          disabled={say.isPending}
          onSay={onSay}
          onAsk={ask}
          paidFrom={paidFrom}
        />
      )}
      {!!payers.data?.length && categories.data && (
        <details>
          <summary className="cursor-pointer text-sm font-medium text-accent">所有付款方 {payers.data.length} 个</summary>
          <div className="mt-2 space-y-2">
            {settings.data?.ai_classification && judging.data && (
              <JudgeAgain judging={judging.data} asked={again.isSuccess} asking={again.isPending} onAsk={() => again.mutate()} />
            )}
            <PointList
              label="所有付款方"
              points={payers.data}
              categories={categories.data}
              disabled={say.isPending}
              onSay={onSay}
              onAsk={ask}
            />
          </div>
        </details>
      )}
    </div>
  );
}
