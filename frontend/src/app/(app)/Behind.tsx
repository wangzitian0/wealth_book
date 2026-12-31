"use client";

// The entries behind a figure that was chosen, in a panel over the page that shows it, or in a column beside it.

import { useTranslations } from "next-intl";

import { LineDrawer } from "@/components/reports/LineDrawer";
import type { Target } from "@/components/reports/lines";
import { useBehind } from "@/lib/api/queries";
import { useAskAbout } from "@/lib/ask";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";

/** The question to the chat about one figure: its name and amount, and the days of the report that shows it. */
function useQuestionOfFigure() {
  const t = useTranslations("home.figure");
  const { day } = useDates();
  return ({ name, query }: Target, amount: string) =>
    "as_of_date" in query
      ? t("onDay", { name, amount, day: day(query.as_of_date) })
      : t("between", { name, amount, start: day(query.start_date), end: day(query.end_date) });
}

export function Behind({ target, beside, onClose }: { target: Target; beside?: boolean; onClose: () => void }) {
  const { data, error } = useBehind(target);
  const ask = useAskAbout();
  const questionOfFigure = useQuestionOfFigure();
  const onAsk = () => ask(questionOfFigure(target, money(data!.total, data!.currency)));
  return <LineDrawer name={target.name} data={data} error={error} beside={beside} onClose={onClose} onAsk={onAsk} />;
}
