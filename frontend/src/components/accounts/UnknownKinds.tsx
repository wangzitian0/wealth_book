import { ErrorAlert } from "@/components/ui";
import type { Account, KindSuggestions } from "@/lib/api/queries";

const countOf = (count: number) => `${count} ${count === 1 ? "account" : "accounts"}`;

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
  const count = accounts.filter(unknownKind).length;
  if (count === 0 && !answer && !error) return null;
  return (
    <section aria-label="Unknown kinds" className="card space-y-2 p-4 text-sm">
      {answer && (
        <p role="status">
          {answer.suggested
            ? `The AI made ${answer.suggested === 1 ? "1 suggestion" : `${answer.suggested} suggestions`}. The reports use its answers, and you can change them at any time.`
            : "The AI could not tell what these accounts are."}
        </p>
      )}
      {error && <ErrorAlert message={error.message} />}
      {count > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <p className="min-w-0 flex-1">
            {countOf(count)} {count === 1 ? "is" : "are"} of no known kind. Say what each one is under Edit
            {ai ? ", or ask the AI. Asking sends their names to the AI provider." : "."}
          </p>
          {ai && (
            <button type="button" className="btn-secondary py-1 text-sm" disabled={asking} onClick={onAsk}>
              {asking ? "Asking the AI…" : "Suggest with AI"}
            </button>
          )}
        </div>
      )}
    </section>
  );
}
