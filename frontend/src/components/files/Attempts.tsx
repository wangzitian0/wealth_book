// The attempts to read one file, the newest first, with what each was told and what it found.

import { useTranslations } from "next-intl";

import { useSaid } from "@/lib/said";
import type { components } from "@/lib/api/schema";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";

type Attempt = components["schemas"]["AttemptOut"];

export function Attempts({ attempts }: { attempts: Attempt[] }) {
  const t = useTranslations("files.attempts");
  const dates = useDates();
  const said = useSaid();

  function found(account: Attempt["accounts"][number]) {
    const name = [account.institution, account.account].filter(Boolean).join(" ") || t("unnamed");
    const parts = [name];
    if (account.holdings) parts.push(t("holdings", { count: account.holdings }));
    if (account.difference !== null) {
      parts.push(
        Number(account.difference) === 0
          ? t("addsUp")
          : t("differs", { amount: money(account.difference, account.currency ?? "") }),
      );
    }
    return parts.join(" · ");
  }
  return (
    <section aria-labelledby="attempts" className="card space-y-2 p-4 text-sm">
      <h2 id="attempts" className="font-semibold">
        {t("title")}
      </h2>
      <ol className="divide-y">
        {attempts.map((attempt, index) => (
          <li key={attempt.started_at} className="space-y-1 py-2 text-xs">
            <p>
              <span className="font-medium">{t("attempt", { number: attempts.length - index })}</span> ·{" "}
              {dates.moment(attempt.started_at)} ·{" "}
              {attempt.reason ? (
                <span className="text-status-error">{t("failed")}</span>
              ) : (
                t("rows", { count: attempt.rows })
              )}
            </p>
            {attempt.reason && <p className="break-words">{said(attempt.reason)}</p>}
            {attempt.accounts.map((account, place) => (
              <p key={place} className="break-words">
                {found(account)}
              </p>
            ))}
            {attempt.keywords.length > 0 && (
              <p className="break-words text-content-muted">
                {t("keywords", { words: attempt.keywords.join(t("listSeparator")) })}
              </p>
            )}
            {attempt.pages.length > 0 && (
              <p className="text-content-muted">{t("targetPages", { pages: attempt.pages.join(t("listSeparator")) })}</p>
            )}
            {attempt.note && <p className="break-words text-content-muted">{t("note", { note: attempt.note })}</p>}
          </li>
        ))}
      </ol>
    </section>
  );
}
