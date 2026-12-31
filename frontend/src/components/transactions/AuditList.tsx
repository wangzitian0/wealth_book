// The audit: every movement of money once, the latest first, and what wants a look. The page of a phone, and the left
// side of a wide screen. What is listed is in the address: the month and the filter.

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";

import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { type Account, type TransactionSummary, useAccounts, useTransactions } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, signed } from "@/lib/format";
import { useMovement } from "@/lib/movement";
import { useNames } from "@/lib/names";

const SHOWN = ["all", "look", "changed", "paired"] as const;

type Shown = (typeof SHOWN)[number];

function matches(of: TransactionSummary, shown: Shown): boolean {
  if (shown === "look") return of.needs_look;
  if (shown === "changed") return of.changed;
  // Two rows of one movement, or a transfer between own accounts.
  if (shown === "paired") return of.rows > 1 || of.transfer;
  return true;
}

/** What the address asks to list. `current` is the transaction that is open: with no month named, its own is shown. */
export function useListed(current?: string) {
  const transactions = useTransactions();
  const params = useSearchParams();

  const all = transactions.data ?? [];
  const months = [...new Set(all.map((of) => of.day.slice(0, 7)))].sort().reverse();
  const asked = params.get("month");
  const open = all.find((of) => of.id === current)?.day.slice(0, 7);
  // Else the latest month that has a movement, else every month.
  const month = asked === "all" ? "all" : (months.find((of) => of === asked) ?? open ?? months[0] ?? "all");
  const shown = SHOWN.find((key) => key === params.get("show")) ?? "all";

  const of_month = month === "all" ? all : all.filter((of) => of.day.startsWith(month));
  const listed = of_month.filter((of) => matches(of, shown));
  return { transactions, params, months, month, shown, of_month, listed };
}

function Row({ of, accounts, href, here }: { of: TransactionSummary; accounts: Map<string, Account>; href: string; here: boolean }) {
  const t = useTranslations("transactions");
  const { how } = useNames();
  const movement = useMovement();
  const shown = movement(of, accounts);
  return (
    <li>
      <Link
        href={href}
        // Beside the list, another one opens without the list moving.
        scroll={false}
        aria-current={here ? "true" : undefined}
        className={`block px-4 py-3 hover:bg-surface-muted ${here ? "bg-accent-muted" : ""}`}
      >
        <div className="flex items-baseline justify-between gap-3">
          <span className="min-w-0 break-words font-medium">{of.memo}</span>
          <span className="shrink-0 tabular-nums">
            {of.noted && <span className="text-content-muted">{signed(of.noted.amount, of.noted.currency)}</span>}
            {of.moved.map(({ currency, amount }) => (
              <span key={currency} className="ml-2">
                {of.transfer ? money(amount, currency) : signed(amount, currency)}
              </span>
            ))}
          </span>
        </div>
        <p className="mt-0.5 text-xs text-content-muted">{[shown.what, shown.where].filter(Boolean).join(" · ")}</p>
        <p className="mt-1.5 flex flex-wrap items-center gap-1.5">
          {of.waiting && <span className="badge-warning">{t("audit.notCounted")}</span>}
          {of.needs_look && <span className="badge-warning">{t("common.needsLook")}</span>}
          {of.reviewed && <span className="badge-success">{t("common.reviewed")}</span>}
          {of.changed && <span className="badge-muted">{t("audit.changed")}</span>}
          <span className="text-xs text-content-muted">{how(of.how)}</span>
          {of.rows > 1 && <span className="text-xs text-content-muted">{t("audit.rows", { count: of.rows })}</span>}
        </p>
      </Link>
    </li>
  );
}

/** `beside`: the list stands beside a transaction, the one of `current` or else the first listed. */
export function AuditList({ current, beside = false }: { current?: string; beside?: boolean }) {
  const t = useTranslations("transactions");
  const dates = useDates();
  const router = useRouter();
  const { transactions, params, months, month, shown, of_month, listed } = useListed(current);
  const accounts = useAccounts();
  const failed = transactions.error ?? accounts.error;

  const seen = of_month.filter((of) => of.reviewed).length;
  const names = new Map((accounts.data ?? []).map((account) => [account.id, account]));
  // What a person knows the month of alone stands under its month, not under a day of it.
  const when = (of: (typeof listed)[number]) => (of.month_only ? of.day.slice(0, 7) : of.day);
  const named = (key: string) =>
    key.length === 7 ? t("common.monthOnly", { month: dates.month(key) }) : dates.day(key);
  const days = [...new Set(listed.map(when))];
  const here = beside ? (current ?? listed[0]?.id) : undefined;
  const query = params.toString();

  function go(changes: Record<string, string>) {
    const next = new URLSearchParams(params.toString());
    for (const [key, value] of Object.entries(changes)) next.set(key, value);
    router.replace(`/transactions?${next}`, { scroll: false });
  }

  return (
    <div className="space-y-4">
      {/* The page has one first heading: that of the transaction, where one is open beside the list. */}
      {current ? <h2 className="text-lg font-semibold">{t("audit.title")}</h2> : <PageHeader title={t("audit.title")} />}
      {failed && <ErrorAlert message={failed.message} />}
      {!transactions.data || !accounts.data ? (
        !failed && <Loading label={t("common.loading")} />
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="text-sm">
              <span className="sr-only">{t("audit.month")}</span>
              <select className="input py-1 text-sm" value={month} onChange={(event) => go({ month: event.target.value })}>
                {months.map((of) => (
                  <option key={of} value={of}>
                    {dates.month(of)}
                  </option>
                ))}
                <option value="all">{t("audit.allTime")}</option>
              </select>
            </label>
            <span className="text-sm text-content-muted">
              {t("audit.reviewedCount", { seen, total: of_month.length })}
            </span>
          </div>
          <div role="group" aria-label={t("audit.filter")} className="flex flex-wrap gap-1.5">
            {SHOWN.map((key) => (
              <button
                key={key}
                type="button"
                aria-pressed={shown === key}
                className={`btn-secondary rounded-full px-3 py-1 text-sm ${shown === key ? "border-accent font-medium text-accent" : ""}`}
                onClick={() => go({ show: key })}
              >
                {t(`audit.shown.${key}`)} {of_month.filter((of) => matches(of, key)).length}
              </button>
            ))}
          </div>
          {listed.length === 0 && <p className="card p-6 text-center text-sm text-content-muted">{t("audit.empty")}</p>}
          {days.map((day) => (
            <section key={day} aria-label={named(day)}>
              <h2 className="mb-1.5 text-sm font-medium text-content-muted">{named(day)}</h2>
              <ul className="card divide-y">
                {listed
                  .filter((of) => when(of) === day)
                  .map((of) => (
                    <Row
                      key={of.id}
                      of={of}
                      accounts={names}
                      href={`/transactions/${of.id}${query ? `?${query}` : ""}`}
                      here={of.id === here}
                    />
                  ))}
              </ul>
            </section>
          ))}
        </>
      )}
    </div>
  );
}
