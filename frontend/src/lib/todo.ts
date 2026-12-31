// The things on the to-do list: what the books ask, and, as one thing, the statements that are missing.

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

export function todoCount(points: Point[] | undefined, held: Held[] | undefined): number {
  return (points?.length ?? 0) + (missingStatements(held ?? []).length > 0 ? 1 : 0);
}
