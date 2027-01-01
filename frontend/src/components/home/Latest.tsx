// The latest movements of money of a period, each leading to its transaction.

import Link from "next/link";
import { useTranslations } from "next-intl";

import type { Account, TransactionSummary } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, signed } from "@/lib/format";
import { useMovement } from "@/lib/movement";
import { useMemoWords } from "@/lib/server-words";

interface Props {
  transactions: TransactionSummary[];
  accounts: Account[];
  period: string;
}

export function Latest({ transactions, accounts, period }: Props) {
  const words = useMemoWords();
  const t = useTranslations("home.latest");
  const dates = useDates();
  const movement = useMovement();
  const names = new Map(accounts.map((account) => [account.id, account]));
  return (
    <section aria-label={t("title")} className="card-list">
      <h2 className="flex justify-between gap-3 border-b bg-surface-sect px-3.5 py-2.5 text-sm font-bold">
        <span>{t("title")}</span>
        <span className="shrink-0 text-xs font-medium text-content-muted">{period}</span>
      </h2>
      {transactions.length === 0 ? (
        <p className="px-4 py-2.5 text-sm text-content-muted">{t("none")}</p>
      ) : (
        <ul className="divide-y">
          {transactions.map((of) => (
            <li key={of.id}>
              <Link href={`/transactions/${of.id}`} className="block px-4 py-2.5 text-sm hover:bg-surface-muted">
                <span className="flex items-baseline justify-between gap-3">
                  <span className="min-w-0 break-words font-medium">{words(of.memo)}</span>
                  <span className="shrink-0 tabular-nums">
                    {of.moved.map(({ currency, amount }) => (
                      <span key={currency} className="ml-2">
                        {of.transfer || movement(of, names).stated ? money(amount, currency) : signed(amount, currency)}
                      </span>
                    ))}
                  </span>
                </span>
                <span className="block text-xs text-content-muted">
                  {[of.month_only ? dates.month(of.day) : dates.day(of.day), movement(of, names).where]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
