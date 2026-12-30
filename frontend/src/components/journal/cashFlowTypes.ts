// What a person can say the cash against a typed line was. It decides where the cash flow statement puts it.

import type { NewEntry } from "@/lib/api/queries";

export type CashFlowType = NonNullable<NewEntry["lines"][number]["cash_flow_type"]>;

const SETTLEMENT = "SETTLEMENT";

/** The ones that can be said of a line, by the type of its account. */
export const CASH_FLOW_TYPES: Record<string, [CashFlowType, string][]> = {
  asset: [
    ["INVESTMENT_TRADE", "Investment bought or sold"],
    [SETTLEMENT, "Money owed to you, collected or paid out"],
  ],
  liability: [
    ["LOAN_PRINCIPAL", "Loan principal"],
    ["CARD_REPAYMENT", "Card repayment"],
    [SETTLEMENT, "Bill you owed, paid"],
  ],
};

/** The words for the one of a line, by the type of its account. */
export function cashFlowTypeName(of: string | undefined, said: CashFlowType) {
  return CASH_FLOW_TYPES[of ?? ""]?.find(([value]) => value === said)?.[1];
}
