// The statements to upload. The overview says how many are missing and which accounts are behind, with one button to
// add them, and has a row of twelve months for each account. The detail of an account has its twelve months as a grid (a
// held one opens its file), one button to add statements, what is lacking in plain words, how old its latest file is and
// the days that no file or two files show.

import { ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { PageHeader } from "@/components/ui";
import type { Gaps } from "@/lib/api/pages";
import type { Coverage as Report, FileHeader } from "@/lib/api/queries";
import { lastMonth, monthsBetween, useCoverageText, useToUpload } from "@/lib/coverage";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";
import { useNames } from "@/lib/names";
import { statementsToAdd } from "@/lib/todo";

type Held = Report["items"][number];
type Gap = Gaps["items"][number];

interface Years {
  year: number;
  from: number;
  to: number;
  onYear: (year: number) => void;
}

/** Of one year, what each month of an account is: held by a file, missing between two that are, after the latest one
 * and so not uploaded yet, or not expected. What there is to upload is what the to-do list and Home say. */
function monthsOf(of: Held, year: number) {
  const due = lastMonth();
  const latest = of.months.at(-1);
  return monthsBetween(`${year}-01-01`, `${year}-12-01`).map((month) => ({
    month,
    state: of.months.includes(month)
      ? ("held" as const)
      : of.missing.includes(month)
        ? ("missing" as const)
        : latest && month > latest && month <= due
          ? ("behind" as const)
          : ("none" as const),
  }));
}

function YearStepper({ year, from, to, onYear }: Years) {
  const t = useTranslations("files.coverage");
  const step = (by: number, label: string, Icon: typeof ChevronLeft) => (
    <button
      type="button"
      aria-label={label}
      disabled={year + by < from || year + by > to}
      onClick={() => onYear(year + by)}
      className="flex h-11 w-11 items-center justify-center rounded-full text-accent disabled:opacity-30"
    >
      <Icon aria-hidden="true" className="h-5 w-5" />
    </button>
  );
  return (
    <div className="flex items-center justify-center gap-2">
      {step(-1, t("yearBefore"), ChevronLeft)}
      <b aria-live="polite">{t("year", { year: String(year) })}</b>
      {step(1, t("yearAfter"), ChevronRight)}
    </div>
  );
}

const CELL = {
  held: "bg-accent font-bold text-content-inverse",
  missing: "border border-dashed border-status-warning bg-status-warning-muted font-bold text-status-warning",
  behind: "border border-dashed border-content-muted text-content-muted",
  none: "text-content-faint",
};

interface OverviewProps {
  items: Held[];
  gaps?: Gaps;
  years: Years;
  hrefOf: (accountId: string) => string;
}

export function Overview({ items, gaps, years, hrefOf }: OverviewProps) {
  const names = useNames();
  const t = useTranslations("files.coverage");
  const page = useTranslations("pages.coverage");
  const dates = useDates();
  const text = useCoverageText();
  const toUpload = useToUpload();
  const upload = (
    <Link href="/upload" className="btn-primary w-full">
      {t("upload")}
    </Link>
  );
  if (items.length === 0)
    return (
      <div className="card card-action space-y-3 p-4 text-center text-sm">
        <p>{page("empty")}</p>
        {upload}
      </div>
    );
  const statements = statementsToAdd(items);
  const inYear = new Map<number, number>(); // the missing months of all accounts, by year
  for (const month of statements.gaps.flatMap((of) => of.months).sort()) {
    inYear.set(Number(month.slice(0, 4)), (inYear.get(Number(month.slice(0, 4))) ?? 0) + 1);
  }
  const since = new Map(statements.behind.map((of) => [of.account_id, of.since]));
  // An account that the books find a gap in, and that no file is of: it has no months, and its detail has the gap.
  const known = new Set(items.map((of) => of.account_id));
  const others = new Map(
    (gaps?.items ?? [])
      .filter((gap) => !gap.parts.some((part) => known.has(part.account_id)))
      .map((gap) => [gap.parts[0].account_id, gap.name]),
  );
  const row = "relative px-3.5 py-3 hover:bg-surface-muted";
  // The whole row leads to the account, not the name alone.
  const whole = "flex items-center justify-between gap-3 text-sm after:absolute after:inset-0";
  return (
    <div className="space-y-3">
      <section aria-label={t("title")} className={statements.any ? "card card-action space-y-3 p-4" : "card-note rounded-2xl bg-surface-muted p-3.5"}>
        {statements.any ? (
          <>
            <p className="text-2xl font-bold tabular-nums">{toUpload(statements)}</p>
            {statements.missing > 0 && (inYear.size > 1 || !inYear.has(years.year)) && (
              <div role="group" aria-label={t("byYear")} className="flex flex-wrap gap-2">
                {[...inYear].map(([year, count]) => (
                  <button key={year} type="button" className="chip" aria-pressed={year === years.year} onClick={() => years.onYear(year)}>
                    {t("inYear", { count, year: String(year) })}
                  </button>
                ))}
              </div>
            )}
            {statements.behind.length > 0 && <p className="text-xs text-content-muted">{t("carried")}</p>}
            {upload}
          </>
        ) : (
          <p className="text-sm font-semibold text-status-success">{t("whole")}</p>
        )}
      </section>
      <YearStepper {...years} />
      <p className="flex flex-wrap justify-center gap-x-4 gap-y-1 text-xs text-content-muted">
        {(["held", "missing", "behind"] as const).map((state) => (
          <span key={state} className="flex items-center gap-1.5">
            <span aria-hidden="true" className={`h-3 w-3 rounded ${CELL[state]}`} />
            {t(`legend.${state}`)}
          </span>
        ))}
      </p>
      <ul aria-label={page("accounts")} className="card card-list divide-y overflow-hidden">
        {items.map((of) => {
          const months = monthsOf(of, years.year);
          const last = since.get(of.account_id);
          const count = months.filter((each) => each.state === "missing").length;
          const name = names.account(of.name);
          return (
            <li key={of.account_id} aria-label={`${name} ${of.currency}`} className={`${row} space-y-2`}>
              <Link href={hrefOf(of.account_id)} className={whole}>
                <span className="min-w-0 break-words font-medium">
                  {name} <span className="text-xs font-normal text-content-muted">{of.currency}</span>
                </span>
                <span className="flex shrink-0 items-center gap-1">
                  {count > 0 && <span className="badge-warning">{t("count", { count })}</span>}
                  {last ? (
                    <span className="badge-muted">{t("since", { month: text.months([last]) })}</span>
                  ) : count === 0 && months.some((each) => each.state === "held") ? (
                    <span className="badge-success">{t("complete")}</span>
                  ) : null}
                  <ChevronRight aria-hidden="true" className="h-4 w-4 text-content-faint" />
                </span>
              </Link>
              <ol className="grid grid-cols-12 gap-0.5 text-center text-xs">
                {months.map(({ month, state }) => (
                  <li key={month}>
                    <span role="img" aria-label={t(`cell.${state}`, { month: dates.month(month) })} className={`block rounded-md py-1 ${CELL[state]}`}>
                      {Number(month.slice(5))}
                    </span>
                  </li>
                ))}
              </ol>
            </li>
          );
        })}
        {[...others].map(([id, name]) => (
          <li key={id} aria-label={names.account(name)} className={row}>
            <Link href={hrefOf(id)} className={whole}>
              <span className="min-w-0 break-words font-medium">{names.account(name)}</span>
              <ChevronRight aria-hidden="true" className="h-4 w-4 shrink-0 text-content-faint" />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** A file of the month: the header of a file says the account of the books by its name. */
function fileOf(headers: FileHeader[], account: string, month: string) {
  return headers.find(
    (of) => of.book_account === account && of.start && of.end && of.start.slice(0, 7) <= month && of.end.slice(0, 7) >= month,
  )?.file_id;
}

interface DetailProps {
  id: string;
  items: Held[];
  gaps?: Gaps;
  headers: FileHeader[];
  years: Years;
  back: string;
  onUpload: (name: string) => void;
  onOpen: (fileId: string) => void;
}

/** What the books find lacking of one balance, in plain words: which months, and what the balance did meanwhile. */
function Lack({ months, part }: { months: string[]; part: Gap["parts"][number] }) {
  const t = useTranslations("files.coverage");
  const text = useCoverageText();
  const span = text.months(months);
  const { balance_before: before, balance_after: after, source_currency: currency } = part;
  if (before === null || after === null) return <p>{t("lacking", { span })}</p>;
  const said = { span, before: money(before, currency), after: money(after, currency) };
  const amount = part.native_amount;
  return (
    <p>
      {amount === null || Number(amount) === 0
        ? t("lackingSame", said)
        : t("lackingMoved", { ...said, amount: money(amount.replace("-", ""), currency) })}
    </p>
  );
}

export function AccountCoverage({ id, items, gaps, headers, years, back, onUpload, onOpen }: DetailProps) {
  const names = useNames();
  const t = useTranslations("files.coverage");
  const page = useTranslations("pages.coverage");
  const dates = useDates();
  const text = useCoverageText();
  const of = items.find((each) => each.account_id === id);
  const behind = statementsToAdd(items).behind.find((each) => each.account_id === id);
  // Which months are missing is what the coverage says, as the to-do list says it. A card of the books adds what the
  // balance did across them.
  const lacking = (gaps?.items ?? []).flatMap((gap) => {
    const months = of ? gap.months.filter((month) => of.missing.includes(month)) : gap.months;
    const parts = months.length ? gap.parts.filter((part) => part.account_id === id) : [];
    return parts.map((part) => ({ months, part, name: gap.name }));
  });
  const name = names.account(of?.name ?? lacking[0]?.name ?? "");
  const months = of ? monthsOf(of, years.year) : [];
  const span = ({ start, end }: { start: string; end: string }) =>
    start === end ? dates.day(start) : Object.values(dates.span(start, end)).join(" – ");
  return (
    <div className="space-y-3">
      <Link href={back} className="back max-lg:hidden">
        ‹ {t("title")}
      </Link>
      <PageHeader title={of ? `${name} ${of.currency}` : name} />
      {of && (
        <>
          <div className="card-note space-y-1 rounded-2xl bg-surface-muted p-3.5 text-sm">
            <span className={of.stale ? "badge-warning" : "badge-success"}>{of.stale ? t("old") : t("upToDate")}</span>
            <p className="text-xs text-content-muted">
              {t("latest", { day: dates.day(of.latest), days: Math.max(of.days_old, 0) })}
              {of.balance !== null && t("latestBalance", { amount: money(of.balance, of.currency) })}
            </p>
            {of.overlaps.map((overlap) => (
              <p key={overlap.start} className="text-xs text-content-muted">
                {t("overlap", { span: span(overlap) })}
              </p>
            ))}
          </div>
          <YearStepper {...years} />
          {months.every((each) => each.state === "none") ? (
            <p className="card p-4 text-center text-sm text-content-muted">{t("noMonths")}</p>
          ) : (
            <ol aria-label={t("months")} className="card grid grid-cols-4 gap-1.5 p-2.5 text-center text-xs sm:grid-cols-6">
              {months.map(({ month, state }) => {
                const file = state === "held" ? fileOf(headers, of.name, month) : undefined;
                const look = `block min-h-11 w-full rounded-md py-1 leading-9 ${CELL[state]}`;
                return (
                  <li key={month}>
                    {file ? (
                      <button type="button" className={look} aria-label={page("held", { name: `${name} ${of.currency}`, month: dates.month(month) })} onClick={() => onOpen(file)}>
                        {text.months([month], String(years.year))}
                      </button>
                    ) : (
                      <span role="img" aria-label={t(`cell.${state}`, { month: dates.month(month) })} className={look}>
                        {text.months([month], String(years.year))}
                      </span>
                    )}
                  </li>
                );
              })}
            </ol>
          )}
        </>
      )}
      {(behind || lacking.length > 0) && (
        <div className="card space-y-1.5 p-3.5 text-sm">
          {behind && (
            <p>
              {t("behindSince", { month: text.months([behind.since]) })}
              {of?.balance != null && ` ${t("carriedBalance", { amount: money(of.balance, of.currency) })}`}
            </p>
          )}
          {lacking.map(({ months, part }) => (
            <Lack key={`${months[0]} ${part.source_currency}`} months={months} part={part} />
          ))}
        </div>
      )}
      <button type="button" className="btn-primary w-full" onClick={() => onUpload(of?.name ?? name)}>
        {t("upload")}
      </button>
    </div>
  );
}
