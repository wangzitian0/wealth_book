// The statements that are missing: how many, the grid of accounts by months, and each gap with what the balance did
// across it. A missing month opens the upload, one that is held opens its file. Below, how old each account's latest
// file is and the days that no file or two files show.

import { useLocale, useTranslations } from "next-intl";

import { useShortMonth } from "@/components/files/RecordRow";
import type { Gaps } from "@/lib/api/pages";
import type { Coverage as Report, FileHeader } from "@/lib/api/queries";
import { monthsBetween, useCoverageText } from "@/lib/coverage";
import { useDates } from "@/lib/dates";
import { money, signed } from "@/lib/format";
import { useNames } from "@/lib/names";
import { today } from "@/lib/period";
import { missingStatements } from "@/lib/todo";

type Held = Report["items"][number];

export interface CoverageActions {
  onUpload: (name: string, month: string) => void;
  onUploadAll: () => void;
  onOpen: (fileId: string) => void;
}

/** A file of the month: the header of a file says the account of the books by its name. */
function fileOf(headers: FileHeader[], account: string, month: string) {
  return headers.find(
    (of) => of.book_account === account && of.start && of.end && of.start.slice(0, 7) <= month && of.end.slice(0, 7) >= month,
  )?.file_id;
}

interface GridProps extends Pick<CoverageActions, "onUpload" | "onOpen"> {
  items: Held[];
  headers: FileHeader[];
}

function Grid({ items, headers, onUpload, onOpen }: GridProps) {
  const names = useNames();
  const t = useTranslations("files.coverage");
  const grid = useTranslations("pages.coverage");
  const dates = useDates();
  const locale = useLocale();
  // What is missing is what the to-do list and Home say is missing: up to the month before this one.
  const lacking = new Map(missingStatements(items).map((of) => [of.account_id, of.months]));
  const spoken = [...items.flatMap((of) => of.months), ...[...lacking.values()].flat()].sort();
  // The months of one year stand whole, each by its number; a longer span is scrolled.
  const year = spoken.at(-1)?.slice(0, 4);
  const oneYear = spoken.every((of) => of.startsWith(year ?? ""));
  const months = !spoken.length
    ? []
    : monthsBetween(oneYear ? `${year}-01-01` : `${spoken[0]}-01`, oneYear ? `${year}-12-01` : `${spoken.at(-1)}-01`);
  const short = (month: string) => (locale === "zh" && oneYear ? String(Number(month.slice(5))) : dates.month(month));
  const cell = "flex h-7 w-full min-w-5 items-center justify-center rounded-md text-xs";
  return (
    <div className="card overflow-x-auto p-2">
      <table aria-label={grid("grid")} className="w-full border-separate border-spacing-x-0.5 border-spacing-y-1 text-xs">
        <thead>
          <tr className="text-content-muted">
            <th scope="col" className="sticky left-0 bg-surface-card pr-1 text-left font-medium">
              <span className="sr-only">{grid("account")}</span>
            </th>
            {months.map((month) => (
              <th key={month} scope="col" className="whitespace-nowrap font-normal">
                {short(month)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((of) => {
            const name = `${names.account(of.name)} ${of.currency}`;
            return (
              <tr key={of.account_id}>
                <th scope="row" className="sticky left-0 w-24 max-w-24 bg-surface-card pr-1 text-left font-normal text-content-muted">
                  <span className="break-words">{names.account(of.name)}</span> {of.currency}
                </th>
                {months.map((month) => {
                  const held = of.months.includes(month);
                  const label = grid("held", { name, month: dates.month(month) });
                  const file = held ? fileOf(headers, of.name, month) : undefined;
                  return (
                    <td key={month} className="p-0 text-center">
                      {held && file ? (
                        <button type="button" aria-label={label} className="block w-full !min-w-0" onClick={() => onOpen(file)}>
                          <span aria-hidden="true" className={`${cell} bg-accent font-bold text-content-inverse`}>
                            ✓
                          </span>
                        </button>
                      ) : held ? (
                        <span role="img" aria-label={label} className={`${cell} bg-accent font-bold text-content-inverse`}>
                          ✓
                        </span>
                      ) : lacking.get(of.account_id)?.includes(month) ? (
                        <button
                          type="button"
                          aria-label={t("uploadOf", { month: dates.month(month), name: names.account(of.name) })}
                          className="block w-full !min-w-0"
                          onClick={() => onUpload(of.name, month)}
                        >
                          <span aria-hidden="true" className={`${cell} border border-dashed text-content-faint`}>
                            +
                          </span>
                        </button>
                      ) : (
                        // Before the first file of the account, or this month and after: nothing is expected.
                        <span aria-hidden="true" className="text-content-faint">
                          ·
                        </span>
                      )}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function GapCard({ of, currency, onUpload, onUploadAll }: { of: Gaps["items"][number]; currency: string } & Pick<CoverageActions, "onUpload" | "onUploadAll">) {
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

interface Props extends CoverageActions {
  report: Report;
  gaps?: Gaps;
  headers: FileHeader[];
}

export function Coverage({ report, gaps, headers, ...actions }: Props) {
  const names = useNames();
  const t = useTranslations("files.coverage");
  const grid = useTranslations("pages.coverage");
  const dates = useDates();
  if (report.items.length === 0) return <p className="card p-8 text-center text-sm text-content-muted">{grid("empty")}</p>;
  const span = ({ start, end }: { start: string; end: string }) =>
    start === end ? dates.day(start) : `${dates.day(start)} – ${dates.day(end)}`;
  const held = report.items.reduce((sum, of) => sum + of.months.length, 0);
  const missing = missingStatements(report.items).reduce((sum, of) => sum + of.months.length, 0);
  const cards = [...(gaps?.items ?? [])].sort((a, b) => Math.abs(Number(b.amount ?? 0)) - Math.abs(Number(a.amount ?? 0)));
  return (
    <div className="space-y-3">
      <section aria-label={t("title")} className="space-y-3">
        <div className="card px-3.5 py-3">
          <p className="flex justify-between gap-3 text-xs font-semibold text-content-muted">
            <span>{t("missingLabel")}</span>
            <span>{t("heldOf", { held, expected: held + missing })}</span>
          </p>
          <p className="text-3xl font-bold tabular-nums">{t("count", { count: missing })}</p>
          <div aria-hidden="true" className="my-1.5 h-2 overflow-hidden rounded bg-surface-muted">
            <div className="h-full bg-accent" style={{ width: `${(held / (held + missing)) * 100}%` }} />
          </div>
          <p className="text-xs text-content-muted">{t("carried")}</p>
        </div>
        {missing > 0 ? (
          <>
            <button type="button" className="btn-primary w-full py-2.5" onClick={actions.onUploadAll}>
              {t("uploadAll")}
            </button>
            <p className="text-center text-xs text-content-muted">{t("uploadAllHelp")}</p>
          </>
        ) : (
          <p className="rounded-lg bg-status-success-muted px-3 py-2 text-xs font-semibold text-status-success">{t("whole")}</p>
        )}
        <Grid items={report.items} headers={headers} onUpload={actions.onUpload} onOpen={actions.onOpen} />
      </section>
      {cards.length > 0 && (
        <>
          <h2 className="mx-1 text-[13px] font-semibold text-content-muted">{t("gapsTitle", { count: cards.length })}</h2>
          {cards.map((of) => (
            <GapCard key={`${of.name} ${of.months[0]}`} of={of} currency={gaps!.currency} {...actions} />
          ))}
          <p className="text-xs text-content-muted">{t("gapsHelp")}</p>
        </>
      )}
      <h2 className="mx-1 text-[13px] font-semibold text-content-muted">{grid("accounts")}</h2>
      <ul aria-label={grid("accounts")} className="card divide-y">
        {report.items.map((of) => (
          <li key={of.account_id} aria-label={names.account(of.name)} className="space-y-1.5 px-3.5 py-3 text-sm">
            <div className="flex items-start justify-between gap-3">
              <p className="min-w-0 break-words font-medium">
                {names.account(of.name)} <span className="text-xs font-normal text-content-muted">{of.currency}</span>
              </p>
              <span className={of.stale ? "badge-warning" : "badge-success"}>{of.stale ? t("old") : t("upToDate")}</span>
            </div>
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
          </li>
        ))}
      </ul>
    </div>
  );
}
