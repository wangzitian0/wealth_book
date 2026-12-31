"use client";

// To do: the statements that are missing and what the books ask of the person, most money first, each with one button.
// Then what the app did on its own, and all the payers.

import { useNames } from "@/lib/names";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { JudgeAgain } from "@/components/books/JudgeAgain";
import { Notices } from "@/components/books/Notices";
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
import { useCoverageText } from "@/lib/coverage";
import { missingStatements } from "@/lib/todo";

export default function TodoPage() {
  const names = useNames();
  const app = useTranslations("app");
  const t = useTranslations("home.todo");
  const covered = useCoverageText();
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
      <PageHeader title={app("nav.todo")} description={t("description")} />
      {files.data?.some((of) => of.stage === "uploaded" || of.stage === "reading") && (
        <p role="status" className="alert-warning">
          {t("reading")}
        </p>
      )}
      {error && <ErrorAlert message={error.message} />}
      {(!points.data || !categories.data) && !error && <Loading label={app("loading")} />}
      {nothing && <p className="card p-8 text-center text-sm text-content-muted">{t("nothing")}</p>}
      {missing.length > 0 && (
        <section aria-label={t("missing")} className="card space-y-1.5 px-3.5 py-3 text-sm">
          <h2 className="text-base font-bold">
            {t("missingCount", { count: missing.reduce((sum, of) => sum + of.months.length, 0) })}
          </h2>
          <ul className="space-y-0.5 text-xs text-content-muted">
            {missing.map((of) => (
              <li key={of.account_id} className="break-words">
                {t("missingLine", { name: names.account(of.name), months: covered.months(of.months) })}
              </li>
            ))}
          </ul>
          <div className="flex items-end justify-between gap-3">
            <p className="text-xs text-content-muted">{t("missingHelp")}</p>
            <Link href="/coverage" className="btn-secondary shrink-0 text-sm">
              {t("addStatements")}
            </Link>
          </div>
        </section>
      )}
      {!!points.data?.length && categories.data && (
        <PointList
          id="to-do"
          label={app("nav.todo")}
          points={points.data}
          categories={categories.data}
          disabled={say.isPending}
          onSay={onSay}
          onAsk={ask}
          paidFrom={paidFrom}
          folded
        />
      )}
      <Notices />
      {!!payers.data?.length && categories.data && (
        <details>
          <summary className="cursor-pointer text-sm font-medium text-accent">
            {t("allPayers", { count: payers.data.length })}
          </summary>
          <div className="mt-2 space-y-2">
            {settings.data?.ai_classification && judging.data && (
              <JudgeAgain judging={judging.data} asked={again.isSuccess} asking={again.isPending} onAsk={() => again.mutate()} />
            )}
            <PointList
              id="payers"
              label={t("payers")}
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
