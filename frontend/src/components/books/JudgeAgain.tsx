import type { Judging } from "@/lib/api/queries";

/** A payer is judged once. A person can have the model judge all that they did not name themselves once more. */
export function JudgeAgain({
  judging,
  asked,
  asking,
  onAsk,
}: {
  judging: Judging;
  asked: boolean; // on this page, so that the outcome is told to who asked for it
  asking: boolean;
  onAsk: () => void;
}) {
  return (
    <div className="card flex flex-wrap items-center gap-3 p-4">
      <button type="button" className="btn-secondary" disabled={asking || judging.running} onClick={onAsk}>
        Judge the payers again
      </button>
      {/* Under the button where there is no room for a readable line beside it. */}
      <p role="status" className="min-w-0 grow basis-60 text-sm text-content-muted">
        {judging.running
          ? "The model is judging the payers. This takes a few minutes."
          : asked && judging.judged === 0
            ? "The model gave no answer. Nothing changed."
            : asked && judging.judged !== null
              ? `Judged ${judging.judged} payers again.`
              : "Asks the model once more what each payer is. What you said stays."}
      </p>
    </div>
  );
}
