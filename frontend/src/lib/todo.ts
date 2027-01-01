// What waits for the person, each thing once: the statements that are due or missing, what the books ask, and the
// prices that are old.

import { securityOf } from "@/components/assets/asset";
import type { Point } from "@/lib/api/queries";
import { type Held, monthsBetween, missingIn } from "@/lib/coverage";
import { today } from "@/lib/period";

/** The months that no file holds, from each account's first one to the month before this one. */
export function missingStatements(held: Held[]) {
  const thisMonth = today().slice(0, 7);
  const first = held.flatMap((of) => of.months.slice(0, 1)).sort()[0];
  const months = first ? monthsBetween(`${first}-01`, today()).filter((of) => of < thisMonth) : [];
  return missingIn(held, months);
}

/** The month that ended last, as `2026-03`. */
export function lastMonth(): string {
  const [year, month] = today().split("-").map(Number);
  return month === 1 ? `${year - 1}-12` : `${year}-${String(month - 1).padStart(2, "0")}`;
}

/** What is missing, in two: the accounts whose statement of the month that just ended is due, and the months before it
 * that no file holds. Each month of an account is in one of the two. */
export function statementsToAdd(held: Held[]) {
  const due = lastMonth();
  const missing = missingStatements(held);
  return {
    month: due,
    due: missing.filter((of) => of.months.includes(due)),
    gaps: missing
      .map((of) => ({ ...of, months: of.months.filter((month) => month !== due) }))
      .filter((of) => of.months.length > 0),
  };
}

type Holding = { symbol: string | null; name: string | null; value: string | null; stale: boolean; price_date: string };

/** The securities whose price is old, each once. One without a value is among the open points. */
export function stalePrices<T extends Holding>(holdings: T[]): T[] {
  const old = holdings.filter((of) => of.stale && of.value !== null);
  return [...new Map(old.map((of) => [securityOf(of), of])).values()];
}

export function todoCount(points: Point[] | undefined, held: Held[] | undefined, holdings: Holding[] | undefined): number {
  const { due, gaps } = statementsToAdd(held ?? []);
  return (points?.length ?? 0) + Number(due.length > 0) + Number(gaps.length > 0) + stalePrices(holdings ?? []).length;
}
