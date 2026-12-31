import { useTranslations } from "next-intl";

import { ErrorAlert } from "@/components/ui";
import type { Account, KindSuggestions } from "@/lib/api/queries";

/** What the server asks the model about: what a person has or owes of which nobody knows the kind. */
export const unknownKind = (account: Account) =>
  (account.type === "asset" || account.type === "liability") && !account.nature;

interface Props {
  accounts: Account[];
  ai: boolean; // False: the person has the classification of the AI off
  asking: boolean;
  answer?: KindSuggestions;
  error: Error | null;
  onAsk: () => void;
}

/** How many accounts are of an unknown kind, and the question to the AI about them. */
export function UnknownKinds({ accounts, ai, asking, answer, error, onAsk }: Props) {
  const t = useTranslations("wealth.unknownKinds");
  const count = accounts.filter(unknownKind).length;
  if (count === 0 && !answer && !error) return null;
  return (
    <section aria-label={t("label")} className="card space-y-2 p-4 text-sm">
      {answer && (
        <p role="status">
          {answer.suggested ? t("made", { count: answer.suggested }) : t("couldNot")}
        </p>
      )}
      {error && <ErrorAlert message={error.message} />}
      {count > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <p className="min-w-0 flex-1">{t("unknown", { count, ai: ai ? "yes" : "no" })}</p>
          {ai && (
            <button type="button" className="btn-secondary py-1 text-sm" disabled={asking} onClick={onAsk}>
              {asking ? t("asking") : t("suggest")}
            </button>
          )}
        </div>
      )}
    </section>
  );
}
