import { useTranslations } from "next-intl";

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
  const t = useTranslations("home.judge");
  return (
    <div className="card flex flex-wrap items-center gap-3 p-4">
      <button type="button" className="btn-secondary" disabled={asking || judging.running} onClick={onAsk}>
        {t("again")}
      </button>
      {/* Under the button where there is no room for a readable line beside it. */}
      <p role="status" className="min-w-0 grow basis-60 text-sm text-content-muted">
        {judging.running
          ? t("running")
          : asked && judging.judged === 0
            ? t("nothing")
            : asked && judging.judged !== null
              ? t("judged", { count: judging.judged })
              : t("offer")}
      </p>
    </div>
  );
}
