"use client";

// To do: only what needs the person, one card each. A card leaves when what it asks is done.

import Link from "next/link";
import { useTranslations } from "next-intl";

import { securityOf, securityPage } from "@/components/assets/asset";
import { PointList } from "@/components/books/ToConfirm";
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
import { useCoverageText, useToUpload } from "@/lib/coverage";
import { useDates } from "@/lib/dates";
import { useNames } from "@/lib/names";
import { today } from "@/lib/period";
import { money } from "@/lib/format";
import { isUnsorted, stalePrices, statementsToAdd } from "@/lib/todo";

/** How many accounts and how many payers a card names. The rest are on the page that the card leads to. */
const ACCOUNTS_SHOWN = 3;
const PAYERS_SHOWN = 5;

export default function TodoPage() {
  const names = useNames();
  const app = useTranslations("app");
  const t = useTranslations("home.todo");
  const covered = useCoverageText();
  const dates = useDates();
  const toUpload = useToUpload();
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
  // Each account once, with what it lacks: the months that are missing, and since when nothing was uploaded.
  const lacking = new Map<string, { name: string; months?: string[]; since?: string }>();
  for (const of of [...statements.gaps, ...statements.behind]) {
    const key = `${of.account_id} ${of.currency}`;
    lacking.set(key, { ...lacking.get(key), ...of, name: `${names.account(of.name)} ${of.currency}` });
  }
  const old = stalePrices(holdings.data?.holdings ?? []);
  const nothing =
    points.data?.length === 0 &&
    coverage.data !== undefined &&
    holdings.data !== undefined &&
    !statements.any &&
    old.length === 0;
  const unsorted = (points.data ?? []).filter(isUnsorted);
  const others = (points.data ?? []).filter((point) => !isUnsorted(point));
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
      {statements.any && (
        <section aria-label={t("statements")} className="card card-action space-y-1.5 px-3.5 py-3 text-sm">
          <h2 className="text-base font-bold">{toUpload(statements)}</h2>
          <ul className="space-y-0.5 text-xs text-content-muted">
            {[...lacking].slice(0, ACCOUNTS_SHOWN).map(([key, { name, months, since }]) => {
              const month = since && covered.months([since]);
              return (
                <li key={key} className="break-words">
                  {!months
                    ? t("behindLine", { name, month: month! })
                    : month
                      ? t("bothLine", { name, months: covered.months(months), month })
                      : t("missingLine", { name, months: covered.months(months) })}
                </li>
              );
            })}
            {lacking.size > ACCOUNTS_SHOWN && (
              <li>
                <Link href="/coverage" className="inline-flex min-h-8 items-center text-accent">
                  {t("moreAccounts", { count: lacking.size - ACCOUNTS_SHOWN })} ›
                </Link>
              </li>
            )}
          </ul>
          <p className="text-xs text-content-muted">{t("statementsHelp")}</p>
          <div className="flex flex-wrap items-center gap-3">
            <Link href="/upload" className="btn-primary inline-flex text-sm">
              {t("upload")}
            </Link>
            <Link href="/coverage" className="text-xs text-accent">
              {t("seeMonths")}
            </Link>
          </div>
        </section>
      )}
      {!!others.length && categories.data && (
        <PointList
          id="to-do"
          label={app("nav.todo")}
          points={others}
          categories={categories.data}
          disabled={say.isPending}
          onSay={onSay}
          onAsk={ask}
          paidFrom={paidFrom}
          folded
        />
      )}
      {unsorted.length > 0 && (
        <section aria-label={t("toSort")} className="card card-action space-y-1.5 px-3.5 py-3 text-sm">
          <h2 className="text-base font-bold">{t("toSortTitle", { count: unsorted.length })}</h2>
          <ul className="divide-y">
            {unsorted.slice(0, PAYERS_SHOWN).map((point) => (
              <li key={`${point.row_id} ${point.money_in} ${point.currency} ${point.account}`} className="flex justify-between gap-3 py-1">
                <span className="min-w-0 break-words">{point.name}</span>
                <span className="shrink-0 tabular-nums">{money(point.amount!, point.currency!)}</span>
              </li>
            ))}
          </ul>
          {unsorted.length > PAYERS_SHOWN && (
            <Link href="/classification" className="flex min-h-8 items-center text-xs text-accent">
              {t("morePayers", { count: unsorted.length - PAYERS_SHOWN })} ›
            </Link>
          )}
          <Link href="/classification" className="btn-primary inline-flex text-sm">
            {t("sort")}
          </Link>
        </section>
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
