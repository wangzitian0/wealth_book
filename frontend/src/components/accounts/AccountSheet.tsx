import Link from "next/link";
import { useTranslations } from "next-intl";

import { Sheet } from "@/components/Sheet";
import { ErrorAlert, Loading } from "@/components/ui";
import { type Account, useAccountEntries } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, signed } from "@/lib/format";

import { FilingAnswer, OmittedAnswer } from "./BalanceAnswers";

/** A later statement of the number does not list this balance: what is carried, or what became of it. */
function LeftOut({ account, gone }: { account: Account; gone: NonNullable<Account["left_out"]> }) {
  const t = useTranslations("wealth.accountSheet");
  const dates = useDates();
  const said = {
    by: gone.by_total ? "total" : "person",
    day: dates.day(gone.statement_end),
    since: dates.day(gone.listed_until),
    amount: money(gone.balance, account.currency),
  };
  return (
    <section aria-label={t("leftOut")} className="card mt-4 space-y-2 p-3 text-sm">
      <p>{t(`gone.${gone.state}`, said)}</p>
      {!gone.by_total && <OmittedAnswer accountId={account.id} answered={gone.state !== "ask"} />}
    </section>
  );
}

/** What each statement called this balance, and why it was filed here; and the other balances of its number. */
function Filing({ account, siblings, onOpen }: { account: Account; siblings: Account[]; onOpen: (id: string) => void }) {
  const t = useTranslations("wealth.accountSheet");
  const dates = useDates();
  if (siblings.length === 0 && !account.statements.some((of) => of.name)) return null;
  return (
    <>
      <h3 className="mb-2 mt-6 border-b pb-1 text-sm font-semibold">{t("onStatements")}</h3>
      <ul aria-label={t("onStatements")} className="divide-y text-sm">
        {account.statements.map((of) => (
          <li key={`${of.file_id} ${of.name}`} className="space-y-1 py-2">
            <div className="flex justify-between gap-3">
              <span className="min-w-0 break-words font-medium">{of.name || t("unnamed")}</span>
              {of.end && <span className="shrink-0 text-xs text-content-muted">{dates.day(of.end)}</span>}
            </div>
            <p className="text-xs text-content-muted">{t("basis", { how: of.how })}</p>
            {["continues", "opens", "same", "apart"].includes(of.how) && (
              <FilingAnswer accountId={account.id} name={of.name} how={of.how} />
            )}
          </li>
        ))}
      </ul>
      {siblings.length > 0 && (
        <p className="mt-2 flex flex-wrap items-center gap-2 text-sm">
          <span className="text-content-muted">{t("siblings")}</span>
          {siblings.map((of) => (
            <button key={of.id} type="button" className="text-accent hover:underline" onClick={() => onOpen(of.id)}>
              {of.name}
              {of.currency !== account.currency && ` (${of.currency})`}
            </button>
          ))}
        </p>
      )}
    </>
  );
}

interface Props {
  account: Account;
  /** The other balances of its account number. */
  siblings: Account[];
  onOpen: (id: string) => void;
  onClose: () => void;
}

/** One account: what it holds, what the statements called it, and the latest entries on it. */
export function AccountSheet({ account, siblings, onOpen, onClose }: Props) {
  const t = useTranslations("wealth.accountSheet");
  const types = useTranslations("wealth.accounts.typeName");
  const dates = useDates();
  const entries = useAccountEntries(account.id);
  return (
    <Sheet title={account.name} onClose={onClose}>
      <dl className="grid grid-cols-2 gap-3 text-sm">
        <div>
          <dt className="text-xs text-content-muted">{t("type")}</dt>
          <dd>{types(account.type)}</dd>
        </div>
        <div>
          <dt className="text-xs text-content-muted">{t("currency")}</dt>
          <dd>{account.currency}</dd>
        </div>
        <div>
          <dt className="text-xs text-content-muted">{t("status")}</dt>
          <dd>{account.active ? t("active") : t("inactive")}</dd>
        </div>
        <div>
          <dt className="text-xs text-content-muted">{t("balance")}</dt>
          <dd className="font-semibold tabular-nums">
            {account.balance_unknown
              ? t("balanceUnknown")
              : account.balances.length === 0
              ? money("0", account.currency)
              : account.balances.map((of) => money(of.amount, of.currency)).join(", ")}
          </dd>
        </div>
        {account.code && (
          <div>
            <dt className="text-xs text-content-muted">{t("code")}</dt>
            <dd className="font-mono">{account.code}</dd>
          </div>
        )}
        {account.description && (
          <div className="col-span-2">
            <dt className="text-xs text-content-muted">{t("description")}</dt>
            <dd>{account.description}</dd>
          </div>
        )}
      </dl>
      {account.left_out && <LeftOut account={account} gone={account.left_out} />}
      <Filing account={account} siblings={siblings} onOpen={onOpen} />
      <h3 className="mb-2 mt-6 border-b pb-1 text-sm font-semibold">{t("recent")}</h3>
      {entries.error && <ErrorAlert message={entries.error.message} />}
      {entries.data ? (
        entries.data.length === 0 ? (
          <p className="text-sm text-content-muted">{t("none")}</p>
        ) : (
          <ul aria-label={t("recent")} className="divide-y text-sm">
            {entries.data.map((entry) =>
              entry.lines
                .filter((line) => line.account_id === account.id)
                .map((line, at) => (
                  <li key={`${entry.id} ${at}`} className="flex justify-between gap-3 py-2">
                    <span className="min-w-0 break-words">
                      <span className="font-medium">{entry.memo}</span>
                      <span className="block text-xs text-content-muted">
                        {dates.day(entry.day)} · {t(`side.${line.direction}`)}
                      </span>
                    </span>
                    <span className="shrink-0 tabular-nums">
                      {signed(line.direction === "debit" ? line.amount : `-${line.amount}`, line.currency)}
                    </span>
                  </li>
                )),
            )}
          </ul>
        )
      ) : (
        !entries.error && <Loading label={t("loading")} />
      )}
      <p className="mt-4 text-sm">
        <Link href="/transactions" className="text-accent hover:underline">
          {t("view")}
        </Link>
      </p>
    </Sheet>
  );
}
