// What waits for the person, each thing once: the statements that are due or missing, what the books ask, and the
// prices that are old.

import { securityOf } from "@/components/assets/asset";
import type { Point } from "@/lib/api/queries";
import type { Held } from "@/lib/coverage";
import { today } from "@/lib/period";

/** The month that ended last, as `2026-03`. */
export function lastMonth(): string {
  const [year, month] = today().split("-").map(Number);
  return month === 1 ? `${year - 1}-12` : `${year}-${String(month - 1).padStart(2, "0")}`;
}

/** What there is to upload, the same wherever it is counted. A gap is a month that no file holds between two that files
 * hold. The months after the last statement of an account are no gaps: the account is behind, once. */
export function statementsToAdd(held: Held[]) {
  const due = lastMonth();
  const gaps = held
    .filter((of) => of.missing.length > 0)
    .map(({ account_id, name, currency, missing }) => ({ account_id, name, currency, months: missing }));
  const behind = held.flatMap(({ account_id, name, currency, months }) => {
    const since = months.at(-1);
    return since && since < due ? [{ account_id, name, currency, since }] : [];
  });
  const missing = gaps.reduce((sum, of) => sum + of.months.length, 0);
  return { gaps, behind, missing, any: missing > 0 || behind.length > 0 };
}

/** A payer that nobody could sort: all of them are one thing to do, done on the classification page. */
export const isUnsorted = (point: Point) =>
  point.kind === "payer" && point.category === "TO_CONFIRM" && !point.transfer && Boolean(point.row_id);

type Holding = { symbol: string | null; name: string | null; value: string | null; stale: boolean; price_date: string };

/** The securities whose price is old, each once. One without a value is among the open points. */
export function stalePrices<T extends Holding>(holdings: T[]): T[] {
  const old = holdings.filter((of) => of.stale && of.value !== null);
  return [...new Map(old.map((of) => [securityOf(of), of])).values()];
}

export function todoCount(points: Point[] | undefined, held: Held[] | undefined, holdings: Holding[] | undefined): number {
  const all = points ?? [];
  const unsorted = all.filter(isUnsorted).length;
  const statements = Number(statementsToAdd(held ?? []).any);
  return all.length - unsorted + Number(unsorted > 0) + statements + stalePrices(holdings ?? []).length;
}
