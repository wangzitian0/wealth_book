// A transaction as a person reads it. The server says what moved and between which accounts; these are its words.

import { useFormatter, useTranslations } from "next-intl";

import type { Account, TransactionSummary } from "@/lib/api/queries";

import { useNames } from "./names";

export interface Movement {
  /** What the money was for. */
  what: string;
  /** Which own accounts it was on. */
  where: string;
  /** A balance that a person stated, as of something they had already: no money moved, so it is no income. */
  stated: boolean;
}

/** The words of a movement, in the language of the page. */
export function useMovement() {
  const t = useTranslations("transactions");
  const format = useFormatter();
  const { category, account } = useNames();
  const listed = (items: string[]) => format.list(items, { type: "conjunction", style: "narrow" });

  return (
    of: Pick<TransactionSummary, "lines" | "paid_from" | "paid_to" | "transfer" | "waiting">,
    accounts: Map<string, Account>,
  ): Movement => {
    const own = new Set([...of.paid_from, ...of.paid_to]);
    const names = (ids: Iterable<string>) => listed([...new Set(ids)].map((id) => account(accounts.get(id)?.name ?? "")));
    const categories = [...new Set(of.lines.flatMap((line) => (line.category ? [category(line.category)] : [])))];
    const stated = !of.transfer && of.lines.some((line) => accounts.get(line.account_id)?.nature === "opening");
    return {
      stated,
      what: stated
        ? t(of.paid_to.length > 0 ? "movement.addedAsset" : "movement.statedBalance")
        :
        categories.length > 2
          ? t("movement.split", { count: categories.length })
          : listed(categories) ||
            // A record that waits for the person has no line either: nobody has struck it out.
            (of.waiting
              ? t("waiting.title")
              : of.transfer
                ? category("TRANSFER")
                : of.lines.length === 0
                  ? t("common.struck")
                  : ""),
      where: of.transfer ? `${names(of.paid_from)} → ${names(of.paid_to)}` : names(own),
    };
  };
}
