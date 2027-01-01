// What the app did on its own with the money in the books: transfers that it matched, and money that two records say
// and that it counted once. A transaction that was marked as looked at leaves the list.

import Link from "next/link";
import { useTranslations } from "next-intl";

import { ErrorAlert } from "@/components/ui";
import { type TransactionSummary, useAccounts, useTransactions } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";
import { useMovement } from "@/lib/movement";

export function Notices() {
  const t = useTranslations("home.notices");
  const { day } = useDates();
  const transactions = useTransactions();
  const accounts = useAccounts();
  const movement = useMovement();
  const failed = transactions.error ?? accounts.error;
  if (failed) return <ErrorAlert message={failed.message} />;
  if (!transactions.data || !accounts.data) return null;

  const names = new Map(accounts.data.map((of) => [of.id, of]));
  const open = transactions.data.filter((of) => !of.reviewed);
  const latest = transactions.data[0]?.day.slice(0, 7) ?? "";
  const amount = (of: TransactionSummary) =>
    of.moved[0] ? money(of.moved[0].amount.replace("-", ""), of.moved[0].currency) : "";
  const notices = [
    ...open
      .filter((of) => of.listed_twice)
      .map((of) => ({
        of,
        title: t("twice", { memo: of.memo, amount: amount(of) }),
        says: t("twiceSays", { day: day(of.day) }),
      })),
    // Transfers of earlier months have had their time: those of the latest one are the news.
    ...open
      .filter((of) => !of.listed_twice && of.how === "transfer" && of.rows > 1 && of.day.startsWith(latest))
      .map((of) => ({
        of,
        title: t("paired", { memo: of.memo, amount: amount(of) }),
        says: t("pairedSays", { day: day(of.day), where: movement(of, names).where }),
      })),
  ];
  if (notices.length === 0) return null;

  return (
    <section aria-label={t("title")}>
    <details className="space-y-2">
      <summary className="tap cursor-pointer text-sm font-medium text-content-muted">
        {t("title")} ({notices.length})
      </summary>
      <ul className="card divide-y">
        {notices.map(({ of, title, says }) => (
          <li key={of.id}>
            <Link href={`/transactions/${of.id}`} className="block px-4 py-3 text-sm hover:bg-surface-muted">
              <span className="block break-words font-medium">{title}</span>
              <span className="mt-0.5 block text-xs text-content-muted">{says}</span>
            </Link>
          </li>
        ))}
      </ul>
      <p className="text-xs text-content-muted">{t("help")}</p>
    </details>
    </section>
  );
}
