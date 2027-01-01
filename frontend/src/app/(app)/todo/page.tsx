"use client";

// To do: only what needs the person, one card each. A card leaves when what it asks is done.

import Link from "next/link";
import { useTranslations } from "next-intl";

import { securityOf, securityPage } from "@/components/assets/asset";
import { PointList } from "@/components/books/ToConfirm";
import { useShortMonth } from "@/components/files/RecordRow";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  useAnswerFile,
  useCategories,
  useCoverage,
  useFiles,
  useFileTargets,
  useHoldings,
  useSay,
  useToConfirm,
} from "@/lib/api/queries";
import { useAskAbout } from "@/lib/ask";
import { useCoverageText } from "@/lib/coverage";
import { useDates } from "@/lib/dates";
import { useNames } from "@/lib/names";
import { today } from "@/lib/period";
import { stalePrices, statementsToAdd } from "@/lib/todo";

export default function TodoPage() {
  const names = useNames();
  const app = useTranslations("app");
  const t = useTranslations("home.todo");
  const covered = useCoverageText();
  const dates = useDates();
  const month = useShortMonth();
  const files = useFiles();
  const points = useToConfirm();
  const categories = useCategories();
  const coverage = useCoverage();
  const holdings = useHoldings(today());
  const say = useSay();
  const ask = useAskAbout();
  const accounts = useFileTargets();
  const answer = useAnswerFile();
  const error =
    points.error ?? categories.error ?? coverage.error ?? holdings.error ?? accounts.error ?? say.error ?? answer.error;

  const onSay = (words: Parameters<typeof say.mutate>[0], saved: () => void) => say.mutate(words, { onSuccess: saved });
  const paidFrom = {
    accounts: accounts.data ?? [],
    onPaid: (fileId: string, account_id: string) => answer.mutate({ fileId, said: { account_id } }),
  };
  const statements = statementsToAdd(coverage.data?.items ?? []);
  const old = stalePrices(holdings.data?.holdings ?? []);
  const nothing =
    points.data?.length === 0 &&
    coverage.data !== undefined &&
    holdings.data !== undefined &&
    statements.due.length === 0 &&
    statements.gaps.length === 0 &&
    old.length === 0;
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
      {statements.due.length > 0 && (
        <section aria-label={t("due")} className="card card-action space-y-1.5 px-3.5 py-3 text-sm">
          <h2 className="text-base font-bold">{t("dueTitle", { month: month(`${statements.month}-01`) })}</h2>
          <p className="break-words text-xs text-content-muted">
            {statements.due.map((of) => names.account(of.name)).join(t("separator"))}
          </p>
          <Link href="/upload" className="btn-primary inline-flex text-sm">
            {t("upload")}
          </Link>
        </section>
      )}
      {statements.gaps.length > 0 && (
        <section aria-label={t("missing")} className="card card-action space-y-1.5 px-3.5 py-3 text-sm">
          <h2 className="text-base font-bold">
            {t("missingCount", { count: statements.gaps.reduce((sum, of) => sum + of.months.length, 0) })}
          </h2>
          <ul className="space-y-0.5 text-xs text-content-muted">
            {statements.gaps.map((of) => (
              <li key={of.account_id} className="break-words">
                {t("missingLine", { name: names.account(of.name), months: covered.months(of.months) })}
              </li>
            ))}
          </ul>
          <p className="text-xs text-content-muted">{t("missingHelp")}</p>
          <Link href="/coverage" className="btn-primary inline-flex text-sm">
            {t("addStatements")}
          </Link>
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
      {old.length > 0 && (
        <section aria-label={t("oldPrices")}>
          <ul className="space-y-2">
            {old.map((of) => (
              <li key={securityOf(of)} className="card card-action space-y-1.5 px-3.5 py-3 text-sm">
                <h2 className="break-words text-base font-bold">{of.name ?? securityOf(of)}</h2>
                <p className="text-xs text-content-muted">{t("oldPrice", { day: dates.day(of.price_date) })}</p>
                <Link href={securityPage(securityOf(of))} className="btn-primary inline-flex text-sm">
                  {t("enterPrice")}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
