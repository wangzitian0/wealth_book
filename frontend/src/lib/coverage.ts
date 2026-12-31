// Which months the files cover, worked out from what each account's files hold. An account is expected from the first
// month that a file of it holds.

import type { Coverage } from "@/lib/api/queries";

export type Held = Coverage["items"][number];
export type State = "full" | "partial" | "none";

export const MARKS: Record<State, string> = { full: "● 齐", partial: "◐ 不全", none: "○ 没有" };

/** The months from the day `start` to the day `end`, as `2026-01`. */
export function monthsBetween(start: string, end: string): string[] {
  const [first, last] = [start, end].map((day) => Number(day.slice(0, 4)) * 12 + Number(day.slice(5, 7)) - 1);
  return Array.from({ length: Math.max(last - first + 1, 0) }, (_, at) => {
    const of = first + at;
    return `${Math.floor(of / 12)}-${String((of % 12) + 1).padStart(2, "0")}`;
  });
}

/** The months of these that no file of an account holds, by account. */
export function missingIn(held: Held[], months: string[]): { account_id: string; name: string; months: string[] }[] {
  return held
    .map(({ account_id, name, months: has }) => ({
      account_id,
      name,
      months: months.filter((of) => has.length > 0 && of >= has[0] && !has.includes(of)),
    }))
    .filter((of) => of.months.length > 0);
}

export function stateOf(held: Held[], months: string[]): State {
  const expected = held.flatMap((of) => months.filter((month) => of.months.length > 0 && month >= of.months[0]));
  if (expected.length === 0) return "none";
  const missing = missingIn(held, months).reduce((sum, of) => sum + of.months.length, 0);
  return missing === 0 ? "full" : missing === expected.length ? "none" : "partial";
}

/** The month that the balance of an account is carried from at the end of `end`; null where a file holds that month. */
export function carriedFrom(held: Held[], accountId: string, currency: string, end: string): string | null {
  const of = held.find((each) => each.account_id === accountId && each.currency === currency);
  if (!of || of.months.includes(end.slice(0, 7))) return null;
  return of.months.filter((month) => month < end.slice(0, 7)).at(-1) ?? null;
}

/** `2026-02` to `2026-04` and `2026-07`, as `2026年2–4月、7月`. */
export function monthsText(months: string[], year?: string): string {
  const runs: string[][] = [];
  for (const month of [...months].sort()) {
    const run = runs.at(-1);
    if (run && monthsBetween(`${run.at(-1)}-01`, `${month}-01`).length === 2) run.push(month);
    else runs.push([month]);
  }
  let said = year;
  return runs
    .map((run) => {
      const [first, last] = [run[0], run.at(-1) as string];
      const before = first.slice(0, 4) === said ? "" : `${first.slice(0, 4)}年`;
      said = last.slice(0, 4);
      if (first === last) return `${before}${Number(first.slice(5))}月`;
      const after = last.slice(0, 4) === first.slice(0, 4) ? "" : `${last.slice(0, 4)}年`;
      return `${before}${Number(first.slice(5))}–${after}${Number(last.slice(5))}月`;
    })
    .join("、");
}
