"use client";

// The entries behind a figure that was chosen, in a panel beside the page that shows it.

import { LineDrawer } from "@/components/reports/LineDrawer";
import type { Target } from "@/components/reports/lines";
import { useBehind } from "@/lib/api/queries";
import { useAskAbout } from "@/lib/ask";
import { day, money } from "@/lib/format";

/** The question to the chat about one figure: its name and amount, and the days of the report that shows it. */
function questionOfFigure({ name, query }: Target, amount: string) {
  const days =
    "as_of_date" in query ? `on ${day(query.as_of_date)}` : `from ${day(query.start_date)} to ${day(query.end_date)}`;
  return `What makes up "${name}", ${amount} ${days}?`;
}

export function Behind({ target, onClose }: { target: Target; onClose: () => void }) {
  const { data, error } = useBehind(target);
  const ask = useAskAbout();
  const onAsk = () => ask(questionOfFigure(target, money(data!.total, data!.currency)));
  return <LineDrawer name={target.name} data={data} error={error} onClose={onClose} onAsk={onAsk} />;
}
