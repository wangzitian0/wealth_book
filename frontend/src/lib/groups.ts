// The groups that the card of the balance sheet on Home sorts what is held into.

import type { BalanceSheet } from "@/lib/api/queries";

/** In the order that the card has them. */
export const GROUPS = ["property", "investments", "cash", "other", "transit"] as const;

export function groupOf(line: BalanceSheet["assets"][number]): (typeof GROUPS)[number] {
  if (line.nature === "property" || line.nature === "investment_property" || line.kind === "property_value") return "property";
  if (line.holdings || ["investment", "fund", "restricted_compensation"].includes(line.nature ?? "")) return "investments";
  if (["esop", "rsu", "stock_options"].includes(line.kind ?? "")) return "investments";
  if (line.nature === "bank") return "cash";
  if (line.nature === "in_transit") return "transit";
  return "other";
}
