import Link from "next/link";
import { useTranslations } from "next-intl";

import { Sheet } from "@/components/Sheet";
import { ErrorAlert, Loading } from "@/components/ui";
import { type Account, useAccountEntries } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";

/** One account: what it holds, and the latest entries on it. */
export function AccountSheet({ account, onClose }: { account: Account; onClose: () => void }) {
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
            {account.balances.length === 0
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
                      {line.direction === "debit" ? "+" : "−"}
                      {money(line.amount, line.currency)}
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
