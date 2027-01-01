"use client";

// All payers, where an answer is changed or taken back and the model is asked to judge them again.

import { useTranslations } from "next-intl";

import { JudgeAgain } from "@/components/books/JudgeAgain";
import { PointList } from "@/components/books/ToConfirm";
import { ErrorAlert } from "@/components/ui";
import { useCategories, useJudgeAgain, useJudging, usePayers, useSay, useSettings } from "@/lib/api/queries";
import { useAskAbout } from "@/lib/ask";

export function AllPayers() {
  const t = useTranslations("home.todo");
  const payers = usePayers();
  const categories = useCategories();
  const settings = useSettings();
  const judging = useJudging();
  const again = useJudgeAgain();
  const say = useSay();
  const ask = useAskAbout();
  const error = payers.error ?? categories.error ?? say.error ?? again.error;
  if (error) return <ErrorAlert message={error.message} />;
  if (!payers.data?.length || !categories.data) return null;
  return (
    <details>
      <summary className="cursor-pointer text-sm font-medium text-accent">
        {t("allPayers", { count: payers.data.length })}
      </summary>
      <div className="mt-2 space-y-2">
        {settings.data?.ai_classification && judging.data && (
          <JudgeAgain judging={judging.data} asked={again.isSuccess} asking={again.isPending} onAsk={() => again.mutate()} />
        )}
        <PointList
          id="payers"
          label={t("payers")}
          points={payers.data}
          categories={categories.data}
          disabled={say.isPending}
          onSay={(words, saved) => say.mutate(words, { onSuccess: saved })}
          onAsk={ask}
        />
      </div>
    </details>
  );
}
