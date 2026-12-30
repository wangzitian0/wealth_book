// A transaction as a person reads it. The server says what moved and between which accounts; these are its words.

import type { Account, TransactionSummary } from "@/lib/api/queries";

import { categoryName } from "./words";

export interface Movement {
  /** What the money was for. */
  what: string;
  /** Which own accounts it was on. */
  where: string;
}

export function movement(
  of: Pick<TransactionSummary, "lines" | "paid_from" | "paid_to" | "transfer">,
  accounts: Map<string, Account>,
): Movement {
  const own = new Set([...of.paid_from, ...of.paid_to]);
  const names = (ids: Iterable<string>) => [...new Set(ids)].map((id) => accounts.get(id)?.name ?? "").join("、");
  const categories = [
    ...new Set(
      of.lines.flatMap((line) => (!own.has(line.account_id) && line.category ? [categoryName(line.category)] : [])),
    ),
  ];
  return {
    what: of.transfer
      ? "账户间转账"
      : categories.length > 2
        ? `拆了 ${categories.length} 个科目`
        : categories.join("、") || (of.lines.length === 0 ? "已废弃" : ""),
    where: of.transfer ? `${names(of.paid_from)} → ${names(of.paid_to)}` : names(own),
  };
}
