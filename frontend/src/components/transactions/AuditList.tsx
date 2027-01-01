// The audit: every movement of money once, the latest first, and what wants a look. The page of a phone, and the left
// side of a wide screen. What is listed is in the address: the days, the status, what it is narrowed to and how it is
// grouped. The server says which movements that is and what they add up to.

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";

import { PeriodStepper } from "@/components/reports/PeriodStepper";
import { useNodeName, useSpan } from "@/components/statements/Frame";
import { AuditFilters, SHOWN, STATUS } from "@/components/transactions/AuditFilters";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  type Account,
  type TransactionSummary,
  useAccounts,
  useCategoryTree,
  useNarrowed,
  useTags,
  useTransactions,
} from "@/lib/api/queries";
import { missingIn, monthsBetween, useCoverageText } from "@/lib/coverage";
import { useDates } from "@/lib/dates";
import { money, signed } from "@/lib/format";
import { useMovement } from "@/lib/movement";
import { useNames } from "@/lib/names";
import { spanOf } from "@/lib/span";
import { useMemoWords } from "@/lib/server-words";

/** The days that the audit lists, and whether it lists all of the time. `current` is the transaction that is open. */
export function useAuditSpan(current?: string) {
  const transactions = useTransactions();
  const params = useSearchParams();
  const all = transactions.data ?? [];
  const opened = all.find((of) => of.id === current)?.day;
  const period = useSpan("/transactions", { opened, otherwise: all[0]?.day });
  const on = params.get("month") === "all";
  return { ...period, all: { on, choose: () => period.show({ month: "all", start: undefined, end: undefined }) } };
}

/** What the address asks to list. */
export function useListed(current?: string) {
  const transactions = useTransactions();
  const params = useSearchParams();
  const period = useAuditSpan(current);
  const shown = SHOWN.find((key) => key === params.get("show")) ?? "all";
  const node = params.get("node")?.split(",");
  const tag_id = params.get("tag")?.split(",");
  const by = params.get("by") ?? undefined;
  const days = period.all.on ? {} : { start: period.span.start, end: period.span.end };
  const status = shown === "all" ? undefined : STATUS[shown];
  // `by` in the address: the categories, or else the group of labels that divides the list.
  const grouping = by === "category" ? { group_by: "category" as const } : by ? { group_by: "label" as const, group_id: by } : {};
  const found = useNarrowed({ ...days, status, node, tag_id, ...grouping }, period.ready);
  const listed = found.data?.items ?? [];
  const all = transactions.data ?? [];
  const of_period = period.all.on ? all : all.filter((of) => of.day >= period.span.start && of.day <= period.span.end);
  const under = [...(node ?? []), ...(tag_id ?? [])];
  return { transactions, found, params, period, shown, under, by, all, of_period, listed };
}

function Row({ of, accounts, tags, href, here }: { of: TransactionSummary; accounts: Map<string, Account>; tags: Map<string, string>; href: string; here: boolean }) {
  const words = useMemoWords();
  const t = useTranslations("transactions");
  const { how } = useNames();
  const movement = useMovement();
  const shown = movement(of, accounts);
  const { category } = useNames();
  // A word is said once: a label of use is often named as the category is.
  const said = new Set(of.lines.flatMap((line) => (line.category ? [category(line.category)] : [])));
  const labels = [...new Set(of.tags.flatMap((filed) => filed.tag_ids))]
    .flatMap((id) => tags.get(id) ?? [])
    .filter((name) => !said.has(name));
  return (
    <li>
      <Link
        href={href}
        // Beside the list, another one opens without the list moving.
        scroll={false}
        aria-current={here ? "true" : undefined}
        className={`card block px-3 py-2 hover:bg-surface-sunk ${here ? "!border-accent" : ""}`}
      >
        {/* Two rows: what it was and how much, then what it is filed as and what to look at. */}
        <div className="flex items-baseline justify-between gap-3">
          <span className="min-w-0 break-words font-semibold">{words(of.memo)}</span>
          <span className="shrink-0 font-semibold tabular-nums">
            {of.noted && <span className="text-content-muted">{signed(of.noted.amount, of.noted.currency)}</span>}
            {of.moved.map(({ currency, amount }) => (
              <span key={currency} className={`ml-2 ${!of.transfer && !shown.stated && Number(amount) > 0 ? "text-status-success" : ""}`}>
                {of.transfer || shown.stated ? money(amount, currency) : signed(amount, currency)}
              </span>
            ))}
          </span>
        </div>
        <p className="mt-1 flex flex-wrap items-center gap-x-1.5 gap-y-1">
          {shown.what && <span className="badge-accent">{shown.what}</span>}
          {labels.map((name) => (
            <span key={name} className="badge-muted">
              {name}
            </span>
          ))}
          <span className="min-w-0 break-words text-xs text-content-muted">
            {[shown.where, how(of.how), of.rows > 1 && t("audit.rows", { count: of.rows })].filter(Boolean).join(" · ")}
          </span>
          <span className="ml-auto flex shrink-0 gap-1.5">
            {of.waiting && <span className="badge-warning">{t("audit.notCounted")}</span>}
            {of.needs_look && <span className="badge-warning">{t("common.needsLook")}</span>}
            {of.reviewed && <span className="badge-success">{t("common.reviewed")}</span>}
            {of.changed && <span className="badge-muted">{t("audit.changed")}</span>}
          </span>
        </p>
      </Link>
    </li>
  );
}


/** `beside`: the list stands beside a transaction, the one of `current` or else the first listed. */
export function AuditList({ current, beside = false }: { current?: string; beside?: boolean }) {
  const t = useTranslations("transactions");
  const words = useTranslations("statements");
  const dates = useDates();
  const { months } = useCoverageText();
  const { transactions, found, params, period, shown, under, by, all, of_period, listed } = useListed(current);
  const accounts = useAccounts();
  const tags = useTags().data ?? [];
  const nodes = useCategoryTree().data ?? [];
  const nodeName = useNodeName();
  const { category, label, account } = useNames();
  const failed = transactions.error ?? accounts.error ?? found.error ?? period.error;
  const byId = new Map(listed.map((of) => [of.id, of]));
  const inGroups = new Set(found.data?.groups.flatMap((group) => group.ids));
  const outside = listed.filter((of) => !inGroups.has(of.id));

  const seen = of_period.filter((of) => of.reviewed).length;
  const names = new Map((accounts.data ?? []).map((account) => [account.id, account]));
  const tagNames = new Map(tags.map((tag) => [tag.id, label(tag.name)]));
  // What a person knows the month of alone stands under its month, not under a day of it.
  const when = (of: TransactionSummary) => (of.month_only ? of.day.slice(0, 7) : of.day);
  const named = (key: string) =>
    key.length === 7 ? t("common.monthOnly", { month: dates.month(key) }) : dates.day(key);
  const here = beside ? (current ?? listed[0]?.id) : undefined;
  const query = params.toString();
  const narrowed = shown !== "all" || under.length > 0;
  const lacking = period.all.on ? [] : missingIn(period.held, monthsBetween(period.span.start, period.span.end));
  // The group of labels that takes one label of a movement: it can divide the list.
  const use = tags.find((tag) => tag.parent_id === null && tag.keeps_one);
  const groupings = [
    [undefined, t("audit.byTime")],
    ["category", t("tags.categories")],
    ...(use ? [[use.id, label(use.name)]] : []),
  ] as [string | undefined, string][];
  const groupName = (key: string | null | undefined) => {
    if (by !== "category") return (key && tagNames.get(key)) || t("audit.noLabel");
    const node = nodes.find((of) => of.ref === key);
    // Money whose use nobody has said has a category code and no node in the tree.
    return node ? nodeName(node) : key ? category(key) : t("audit.noCategory");
  };

  const rows = (of: TransactionSummary[]) => (
    <ul className="space-y-2">
      {of.map((each) => (
        <Row
          key={each.id}
          of={each}
          accounts={names}
          tags={tagNames}
          href={`/transactions/${each.id}${query ? `?${query}` : ""}`}
          here={each.id === here}
        />
      ))}
    </ul>
  );

  return (
    <div className="space-y-4">
      {/* The page has one first heading: that of the transaction, where one is open beside the list. */}
      {current ? <h2 className="text-lg font-semibold">{t("audit.title")}</h2> : <PageHeader title={t("audit.title")} />}
      {/* Beside an open transaction the frame shows no period: the list has its own. */}
      {current && <PeriodStepper span={period.span} onChange={period.go} held={period.held} all={period.all} />}
      {failed && <ErrorAlert message={failed.message} />}
      {!transactions.data || !accounts.data || !found.data ? (
        !failed && <Loading label={t("common.loading")} />
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-1.5">
            <AuditFilters
              shown={shown}
              under={under}
              onShow={(key) => period.show({ show: key === "all" ? undefined : key })}
              onUnder={(node, tags) => period.show({ node: node.join(",") || undefined, tag: tags.join(",") || undefined })}
            />
            <div role="group" aria-label={t("audit.grouping")} className="seg ml-auto">
              {groupings.map(([key, name]) => (
                <button
                  key={key ?? "time"}
                  type="button"
                  aria-pressed={by === key}
                  
                  onClick={() => period.show({ by: key })}
                >
                  {name}
                </button>
              ))}
            </div>
          </div>
          <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
            <p aria-label={t("audit.listed")} className="font-medium">
              {t("audit.count", { count: listed.length })}
              {narrowed && listed.length > 0 && ` · ${t("audit.total", { amount: signed(found.data.amount, found.data.currency) })}`}
            </p>
            <span className="text-content-muted">{t("audit.reviewedCount", { seen, total: of_period.length })}</span>
          </div>
          {lacking.length > 0 && (
            <p className="card border-warning/40 px-4 py-2 text-sm">
              {words("lacking", {
                list: lacking
                  .map((of) => words("lackingItem", { name: account(of.name), months: months(of.months, period.span.end.slice(0, 4)) }))
                  .join(words("separator")),
              })}
            </p>
          )}
          {/* What was entered last can be of another time than the one that is listed. */}
          {of_period.length === 0 && all.length > 0 && (
            <button type="button" className="card w-full p-3 text-left text-sm text-accent" onClick={() => period.go(spanOf("m", all[0].day))}>
              {t("audit.latest", { month: dates.month(all[0].day.slice(0, 7)) })}
            </button>
          )}
          {listed.length === 0 && <p className="card p-6 text-center text-sm text-content-muted">{t("audit.empty")}</p>}
          {by
            ? [
                ...found.data.groups.map((group) => (
                  <section key={group.key ?? "none"} aria-label={groupName(group.key)}>
                    <h2 className="mb-1.5 flex items-baseline justify-between gap-3 text-sm font-medium">
                      <span>
                        {groupName(group.key)}
                        <span className="ml-2 font-normal text-content-muted">{t("audit.count", { count: group.count })}</span>
                      </span>
                      <span className="tabular-nums">{signed(group.amount, found.data.currency)}</span>
                    </h2>
                    {rows(group.ids.flatMap((id) => byId.get(id) ?? []))}
                  </section>
                )),
                // What is neither income nor spending, as a transfer, is in no group.
                outside.length > 0 && (
                  <section key="outside" aria-label={t("audit.outside")}>
                    <h2 className="mb-1.5 text-sm font-medium text-content-muted">{t("audit.outside")}</h2>
                    {rows(outside)}
                  </section>
                ),
              ]
            : [...new Set(listed.map(when))].map((day) => (
                <section key={day} aria-label={named(day)}>
                  <h2 className="mb-1.5 text-sm font-medium text-content-muted">{named(day)}</h2>
                  {rows(listed.filter((of) => when(of) === day))}
                </section>
              ))}
        </>
      )}
    </div>
  );
}
