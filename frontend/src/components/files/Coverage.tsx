// The statements that are missing. The overview says how many, with one button to add them, and has a row of twelve
// months for each account. The detail of an account has its months one by one (a missing one opens the upload, a held
// one its file), each run of missing months with what the balance did across it, how old its latest file is and the
// days that no file or two files show.

import { ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { useShortMonth } from "@/components/files/RecordRow";
import { PageHeader } from "@/components/ui";
import type { Gaps } from "@/lib/api/pages";
import type { Coverage as Report, FileHeader } from "@/lib/api/queries";
import { monthsBetween, useCoverageText } from "@/lib/coverage";
import { useDates } from "@/lib/dates";
import { money, signed } from "@/lib/format";
import { useNames } from "@/lib/names";
import { today } from "@/lib/period";
import { missingStatements } from "@/lib/todo";

type Held = Report["items"][number];
type Gap = Gaps["items"][number];

interface Years {
  year: number;
  from: number;
  to: number;
  onYear: (year: number) => void;
}

/** Of one year, what each month of an account is: held by a file, missing, or not expected. */
function monthsOf(of: Held, lacking: string[], year: number) {
  return monthsBetween(`${year}-01-01`, `${year}-12-01`).map((month) => ({
    month,
    state: of.months.includes(month) ? ("held" as const) : lacking.includes(month) ? ("missing" as const) : ("none" as const),
  }));
}

/** What is missing is what the to-do list and Home say is missing: up to the month before this one. */
const lackingBy = (items: Held[]) => new Map(missingStatements(items).map((of) => [of.account_id, of.months]));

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
  const lacking = lackingBy(items);
  const all = [...lacking.values()].flat();
  const ofYear = all.filter((month) => month.startsWith(`${years.year}-`)).length;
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
      <section aria-label={t("title")} className={all.length ? "card card-action space-y-3 p-4" : "card-note rounded-2xl bg-surface-muted p-3.5"}>
        {all.length ? (
          <>
            <p className="text-2xl font-bold tabular-nums">{t("headline", { count: all.length })}</p>
            {ofYear !== all.length && <p className="text-xs text-content-muted">{t("inYear", { count: ofYear, year: String(years.year) })}</p>}
            {upload}
          </>
        ) : (
          <p className="text-sm font-semibold text-status-success">{t("whole")}</p>
        )}
      </section>
      <YearStepper {...years} />
      <ul aria-label={page("accounts")} className="card card-list divide-y overflow-hidden">
        {items.map((of) => {
          const months = monthsOf(of, lacking.get(of.account_id) ?? [], years.year);
          const count = months.filter((each) => each.state === "missing").length;
          const name = names.account(of.name);
          return (
            <li key={of.account_id} aria-label={`${name} ${of.currency}`} className={`${row} space-y-2`}>
              <Link href={hrefOf(of.account_id)} className={whole}>
                <span className="min-w-0 break-words font-medium">
                  {name} <span className="text-xs font-normal text-content-muted">{of.currency}</span>
                </span>
                <span className="flex shrink-0 items-center gap-1">
                  {count > 0 ? (
                    <span className="badge-warning">{t("count", { count })}</span>
                  ) : months.some((each) => each.state === "held") ? (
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
  onUpload: (name: string, month: string) => void;
  onUploadAll: () => void;
  onOpen: (fileId: string) => void;
}

function GapCard({ of, currency, onUpload, onUploadAll }: { of: Gaps["items"][number]; currency: string } & Pick<DetailProps, "onUpload" | "onUploadAll">) {
  const t = useTranslations("files.coverage");
  const names = useNames();
  const shortly = useShortMonth();
  const text = useCoverageText();
  const account = names.account(of.name);
  // A name that already says its bank is not given the bank again.
  const name = of.institution && !account.startsWith(of.institution) ? `${of.institution} · ${account}` : account;
  const middle = of.months[Math.floor((of.months.length - 1) / 2)];
  const span = text.months(of.months, today().slice(0, 4));
  const unchanged = of.parts.length > 0 && of.parts.every((part) => part.native_amount !== null && Number(part.native_amount) === 0);
  return (
    <section aria-label={`${name} ${span}`} className="card space-y-1 px-3.5 py-3">
      <p className="flex items-baseline justify-between gap-3">
        <b className="min-w-0 break-words">
          {name} · {span}
        </b>
        <span className="shrink-0 text-xs text-content-muted">{t("lacks", { count: of.months.length })}</span>
      </p>
      {of.parts.map((part) => (
        <p key={`${part.account_id} ${part.source_currency}`} className="flex items-baseline justify-between gap-3">
          <span className="min-w-0 text-xs text-content-muted">
            {of.parts.length > 1 && `${names.account(part.name)} `}
            {t("balance")} {part.balance_before === null ? t("noStatement") : money(part.balance_before, part.source_currency)}
            {" → "}
            {part.balance_after === null ? t("noStatement") : money(part.balance_after, part.source_currency)}
          </span>
          <span className="shrink-0 text-xl font-bold tabular-nums">
            {part.native_amount === null ? "—" : t("difference", { amount: signed(part.native_amount, part.source_currency) })}
          </span>
        </p>
      ))}
      {of.parts.length > 1 && of.amount !== null && (
        <p className="text-right text-xs text-content-muted">{t("together", { amount: signed(of.amount, currency) })}</p>
      )}
      {unchanged && <p className="rounded-lg bg-status-warning-muted px-2.5 py-1.5 text-xs">{t("unchanged")}</p>}
      <div className="flex flex-wrap gap-2 pt-1">
        <button type="button" className="btn-secondary grow text-sm" onClick={() => onUpload(of.name, middle)}>
          {t(of.months.length > 1 ? "middle" : "one", { month: shortly(middle) })}
        </button>
        {of.months.length > 1 && (
          <button type="button" className="btn-secondary grow text-sm" onClick={onUploadAll}>
            {t("together_upload", { count: of.months.length })}
          </button>
        )}
      </div>
    </section>
  );
}

export function AccountCoverage({ id, items, gaps, headers, years, back, ...actions }: DetailProps) {
  const names = useNames();
  const t = useTranslations("files.coverage");
  const page = useTranslations("pages.coverage");
  const dates = useDates();
  const of = items.find((each) => each.account_id === id);
  const cards: Gap[] = (gaps?.items ?? []).filter((gap) => gap.parts.some((part) => part.account_id === id));
  const name = names.account(of?.name ?? cards[0]?.name ?? "");
  const months = of ? monthsOf(of, lackingBy(items).get(id) ?? [], years.year).filter((each) => each.state !== "none") : [];
  const span = ({ start, end }: { start: string; end: string }) =>
    start === end ? dates.day(start) : Object.values(dates.span(start, end)).join(" – ");
  const heading = "mx-1 text-[13px] font-semibold text-content-muted";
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
            {of.gaps.map((gap) => (
              <p key={gap.start} className="text-xs text-status-warning">
                {t("gap", { span: span(gap) })}
              </p>
            ))}
            {of.overlaps.map((overlap) => (
              <p key={overlap.start} className="text-xs text-content-muted">
                {t("overlap", { span: span(overlap) })}
              </p>
            ))}
          </div>
          <YearStepper {...years} />
          {months.length === 0 ? (
            <p className="card p-4 text-center text-sm text-content-muted">{t("noMonths")}</p>
          ) : (
            <ul aria-label={t("months")} className="card card-list divide-y">
              {months.map(({ month, state }) => {
                const file = state === "held" ? fileOf(headers, of.name, month) : undefined;
                return (
                  <li key={month} aria-label={dates.month(month)} className="flex min-h-[52px] items-center justify-between gap-3 px-3.5 py-2 text-sm">
                    <span className="font-medium">{dates.month(month)}</span>
                    <span className="flex items-center gap-2">
                      <span className={state === "held" ? "badge-success" : "badge-warning"}>{t(state === "held" ? "state.held" : "state.missing")}</span>
                      {file && (
                        <button type="button" className="chip" aria-label={page("held", { name: `${name} ${of.currency}`, month: dates.month(month) })} onClick={() => actions.onOpen(file)}>
                          {t("openFile")}
                        </button>
                      )}
                      {state === "missing" && (
                        <button type="button" className="chip" aria-label={t("uploadOf", { month: dates.month(month), name })} onClick={() => actions.onUpload(of.name, month)}>
                          {t("add")}
                        </button>
                      )}
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
          <p className="px-1 text-xs text-content-muted">{t("carried")}</p>
        </>
      )}
      {cards.length > 0 && (
        <>
          <h2 className={heading}>{t("gapsTitle", { count: cards.length })}</h2>
          {cards.map((card) => (
            <GapCard key={`${card.name} ${card.months[0]}`} of={card} currency={gaps!.currency} {...actions} />
          ))}
          <p className="text-xs text-content-muted">{t("gapsHelp")}</p>
        </>
      )}
    </div>
  );
}
