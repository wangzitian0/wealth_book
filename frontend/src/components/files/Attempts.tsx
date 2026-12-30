// The attempts to read one file, the newest first, with what each was told and what it found.

import type { components } from "@/lib/api/schema";
import { money, moment } from "@/lib/format";

type Attempt = components["schemas"]["AttemptOut"];

const count = (many: number, of: string) => `${many} ${of}${many === 1 ? "" : "s"}`;

function found(account: Attempt["accounts"][number]) {
  const name = [account.institution, account.account].filter(Boolean).join(" ") || "An account without a name";
  const parts = [name];
  if (account.holdings) parts.push(count(account.holdings, "holding"));
  if (account.difference !== null) {
    parts.push(
      Number(account.difference) === 0
        ? "adds up"
        : `differs from its printed balances by ${money(account.difference, account.currency ?? "")}`,
    );
  }
  return parts.join(" · ");
}

export function Attempts({ attempts }: { attempts: Attempt[] }) {
  return (
    <section aria-labelledby="attempts" className="card space-y-2 p-4 text-sm">
      <h2 id="attempts" className="font-semibold">
        Reading attempts
      </h2>
      <ol className="divide-y">
        {attempts.map((attempt, index) => (
          <li key={attempt.started_at} className="space-y-1 py-2 text-xs">
            <p>
              <span className="font-medium">Attempt {attempts.length - index}</span> · {moment(attempt.started_at)} ·{" "}
              {attempt.reason ? <span className="text-status-error">Failed</span> : count(attempt.rows, "row")}
            </p>
            {attempt.reason && <p className="break-words">{attempt.reason}</p>}
            {attempt.accounts.map((account, place) => (
              <p key={place} className="break-words">
                {found(account)}
              </p>
            ))}
            {attempt.keywords.length > 0 && (
              <p className="break-words text-content-muted">Keywords: {attempt.keywords.join(", ")}</p>
            )}
            {attempt.pages.length > 0 && <p className="text-content-muted">Target pages: {attempt.pages.join(", ")}</p>}
            {attempt.note && <p className="break-words text-content-muted">Note: {attempt.note}</p>}
          </li>
        ))}
      </ol>
    </section>
  );
}
