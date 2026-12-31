import { useTranslations } from "next-intl";

import { useAnswerFiling, useAnswerOmitted } from "@/lib/api/queries";

type Choice<Answer> = [label: string, answer: Answer];

function Answers<Answer>({
  choices,
  saving,
  error,
  onAnswer,
}: {
  choices: Choice<Answer>[];
  saving: boolean;
  error: Error | null;
  onAnswer: (answer: Answer) => void;
}) {
  return (
    <div className="space-y-1">
      <div className="flex flex-wrap items-center gap-2">
        {choices.map(([label, answer], at) => (
          <button
            key={label}
            type="button"
            disabled={saving}
            className={at === 0 ? "btn-primary py-1 text-xs" : "btn-secondary py-1 text-xs"}
            onClick={() => onAnswer(answer)}
          >
            {label}
          </button>
        ))}
      </div>
      {error && <p role="alert">{error.message}</p>}
    </div>
  );
}

/** Whether a balance that a later statement leaves out is still there, or closed; what was answered can be taken back. */
export function OmittedAnswer({ accountId, answered }: { accountId: string; answered: boolean }) {
  const t = useTranslations("wealth.balanceAnswer");
  const say = useAnswerOmitted();
  const choices: Choice<"still" | "closed" | null>[] = answered
    ? [[t("undo"), null]]
    : [
        [t("still"), "still"],
        [t("closed"), "closed"],
      ];
  return (
    <Answers
      choices={choices}
      saving={say.isPending}
      error={say.error}
      onAnswer={(answer) => say.mutate({ id: accountId, answer })}
    />
  );
}

/** Which balance a name is of, where the statements' figures and not the name filed it. */
export function FilingAnswer({ accountId, name, how }: { accountId: string; name: string; how: string }) {
  const t = useTranslations("wealth.balanceAnswer");
  const say = useAnswerFiling();
  const choices: Choice<"same" | "apart" | null>[] =
    how === "continues"
      ? [
          [t("same"), "same"],
          [t("another"), "apart"],
        ]
      : how === "opens"
        ? [[t("own"), "apart"]]
        : [[t("undo"), null]];
  return (
    <Answers
      choices={choices}
      saving={say.isPending}
      error={say.error}
      onAnswer={(answer) => say.mutate({ id: accountId, name, answer })}
    />
  );
}
