// What a file says, account by account: whose it is, the days that it shows, what it prints and its lines, each with
// what the books say of it.

import { useTranslations } from "next-intl";

import { BookRows, type RowActions } from "@/components/files/BookRows";
import type { BookRow, FileHeader, FileState, SourceRow } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, plain } from "@/lib/format";

/** Whether the rows lead from the printed opening balance to the printed closing one, in words. */
function Reaches({ header, base }: { header: FileHeader; base: string }) {
  const t = useTranslations("files.reading");
  if (header.checks.length === 0) {
    // A list of holdings alone has no rows to check.
    return header.listed && header.balances.length === 0 ? null : <p className="text-content-muted">{t("unchecked")}</p>;
  }
  return header.checks.map((check) => {
    const currency = check.currency ?? base;
    return Number(check.difference) === 0 ? (
      <p key={currency}>{t("reaches", { currency })}</p>
    ) : (
      <div key={currency} className="text-status-warning">
        <p>{t("differs", { amount: money(check.difference.replace("-", ""), currency) })}</p>
        <p className="text-xs">{t("putRight")}</p>
      </div>
    );
  });
}

interface ListedProps {
  listed: NonNullable<FileHeader["listed"]>;
  checks: FileHeader["holding_checks"];
  base: string;
}

function Listed({ listed, checks, base }: ListedProps) {
  const t = useTranslations("files.reading");
  const dates = useDates();
  return (
    <div>
      <h3 className="font-medium">
        {listed.on ? t("holdingsOn", { day: dates.day(listed.on) }) : t("holdings")}
      </h3>
      {listed.holdings.length === 0 && <p className="text-content-muted">{t("nothingHeld")}</p>}
      {checks.map((check) => (
        <p key={check.says} className="break-words text-status-warning">
          {check.says}
        </p>
      ))}
      <ul aria-label={t("holdingsListed")} className="divide-y">
        {listed.holdings.map((of) => (
          <li key={of.position} className="flex items-start justify-between gap-3 py-2">
            <span className="min-w-0 break-words">
              {[of.symbol, of.name, of.units && t("units", { units: plain(of.units) })].filter(Boolean).join(" · ")}
            </span>
            <span className="shrink-0 tabular-nums">
              {of.value ? money(of.value, of.currency ?? base) : t("noValue")}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

interface Props extends RowActions {
  headers: FileHeader[];
  rows: SourceRow[];
  books: BookRow[];
  base: string;
  stage: FileState["stage"];
}

export function Reading({ headers, rows, books, base, stage, ...actions }: Props) {
  const t = useTranslations("files.reading");
  const dates = useDates();
  if (headers.length === 0) {
    return stage === "failed" ? null : <p className="card p-4 text-sm text-content-muted">{t("nothing")}</p>;
  }
  function period({ start, end }: FileHeader) {
    if (!start || !end) return t("noDay");
    return start === end ? dates.day(start) : Object.values(dates.span(start, end)).join(" – ");
  }
  return headers.map((header) => {
    const name = [header.institution ?? t("noInstitution"), header.account].filter(Boolean).join(" · ");
    return (
      <section key={header.account_id} aria-label={name} className="card space-y-3 p-4 text-sm">
        <h2 className="font-semibold">
          {name}
          {header.card && <span className="badge-muted ml-2">{t("card")}</span>}
        </h2>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          <dt className="text-content-muted">{t("period")}</dt>
          <dd>{period(header)}</dd>
          <dt className="text-content-muted">{t("bookAccount")}</dt>
          <dd className="break-words">{header.book_account ?? t("notBooked")}</dd>
          {header.balances.map((balance, at) => (
            <div key={at} className="contents">
              <dt className="text-content-muted">{t(`balance.${balance.kind}`)}</dt>
              <dd className="tabular-nums">
                {money(balance.amount, balance.currency ?? base)}
                {balance.on && <span className="text-content-muted"> {t("onDay", { day: dates.day(balance.on) })}</span>}
              </dd>
            </div>
          ))}
        </dl>
        <Reaches header={header} base={base} />
        {header.listed && <Listed listed={header.listed} checks={header.holding_checks} base={base} />}
        <BookRows
          rows={rows.filter((row) => row.account_id === header.account_id)}
          books={books}
          base={base}
          {...actions}
        />
      </section>
    );
  });
}
